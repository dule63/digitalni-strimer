"""Simli sesija preko LiveKit transporta.

Python drzi sesiju i salje zvuk. Video i zvuk avatara Simli objavljuje u
LiveKit sobu, a web stranica (web/avatar.html) samo ulazi u tu sobu i
prikazuje ih - vidi avatar.py.

Protokol (Simli AsyncAPI spec + zvanicni simli-client-py):
    POST https://api.simli.ai/compose/token   header x-simli-api-key -> session_token
    wss://api.simli.ai/compose/webrtc/livekit?session_token=...
      <- JSON {"livekit_url", "livekit_token"}   neko mora uci u sobu za 30 s
      <- JSON {"video_metadata": {fps, width, height}}
      <- START / ACK / SPEAK / SILENT / STOP / "ERROR ..." / "RATE ..." / "CLOSING ..."
      -> binarni PCM16 16 kHz mono, paketi po 6000 bajtova
      -> "SKIP" prekida govor, b"DONE" zatvara sesiju posle poslednjeg zvuka
"""

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Awaitable, Callable
from urllib.parse import urlencode

import httpx
import websockets
from websockets.asyncio.client import ClientConnection, connect

log = logging.getLogger(__name__)

API_URL = "https://api.simli.ai"
WS_URL = "wss://api.simli.ai/compose/webrtc/livekit"

SAMPLE_RATE = 16000
BYTES_PER_SECOND = SAMPLE_RATE * 2
CHUNK_BYTES = 6000
# Zvanicni klijent salje kratku tisinu da pokrene video tok pre prve replike.
BOOTSTRAP_SILENCE = bytes(CHUNK_BYTES)

# Koliko sesija ostaje otvorena kad se avatar stranica zatvori (npr. OBS osvezi izvor).
VIEWER_GRACE_SECONDS = 20
# Sesija kraca od ovoga ne resetuje backoff - inace bi se neuspesne sesije
# otvarale svakih ~30 s i trosile minute.
HEALTHY_SESSION_SECONDS = 60
# Strim 3.12.: Simli gasi sesiju posle maxSessionLength (3600 s) - lice je nestalo usred govora, a oprostaj je
# isao kroz zvucnike. Sesija se zato obnavlja sama, malo pre isteka, kad LUMI cuti.
RENEW_BEFORE_SECONDS = 240
RENEW_QUIET_SECONDS = 2.0


def should_renew(age: float, max_length: int, quiet_for: float) -> bool:
    """Sesija je blizu isteka (RENEW_BEFORE_SECONDS) i LUMI cuti bar RENEW_QUIET_SECONDS."""
    return age >= max_length - RENEW_BEFORE_SECONDS and quiet_for >= RENEW_QUIET_SECONDS


class SimliError(Exception):
    def __init__(self, message: str, fatal: bool = False) -> None:
        super().__init__(message)
        # Fatalna greska (los kljuc, los face ID) - ponovni pokusaj nema smisla.
        self.fatal = fatal


@dataclass(frozen=True)
class JoinInfo:
    url: str
    token: str


OnJoinInfo = Callable[[JoinInfo | None], Awaitable[None]]


def _detail(resp: httpx.Response) -> str:
    try:
        return str(resp.json().get("detail", resp.text))[:200]
    except ValueError:
        return resp.text[:200]


async def create_token(
    http: httpx.AsyncClient,
    api_key: str,
    face_id: str,
    max_session_length: int,
    max_idle_time: int,
) -> str:
    """Trazi session token za jednu Simli sesiju."""
    try:
        resp = await http.post(
            f"{API_URL}/compose/token",
            headers={"x-simli-api-key": api_key},
            json={
                "faceId": face_id,
                "handleSilence": True,
                "maxSessionLength": max_session_length,
                "maxIdleTime": max_idle_time,
                "audioInputFormat": "pcm16",
            },
        )
    except httpx.HTTPError as exc:
        raise SimliError(f"Nema veze sa Simli API-jem ({exc}).")

    if resp.status_code in (401, 403):
        raise SimliError("SIMLI_API_KEY nije ispravan.", fatal=True)
    if resp.status_code == 429:
        raise SimliError("Simli rate limit - pokusavam kasnije.")
    if 400 <= resp.status_code < 500:
        raise SimliError(
            f"Simli je odbio zahtev ({resp.status_code}): {_detail(resp)}. "
            "Proveri SIMLI_FACE_ID.",
            fatal=True,
        )
    if resp.status_code != 200:
        raise SimliError(f"Simli greska {resp.status_code}: {_detail(resp)}")

    token = resp.json().get("session_token")
    if not token:
        raise SimliError("Simli nije vratio session_token.")
    return token


class SimliSession:
    _speech_ends_at = 0.0   # podrazumevano i za sesiju napravljenu bez __init__ (test)
    renewing = False        # sesija je zatvorena zbog obnavljanja, nova jos nije u sobi

    def __init__(
        self,
        api_key: str,
        face_id: str,
        max_session_length: int,
        max_idle_time: int,
        on_join_info: OnJoinInfo,
        viewer_present: asyncio.Event,
    ) -> None:
        self._api_key = api_key
        self._face_id = face_id
        self._max_session_length = max_session_length
        self._max_idle_time = max_idle_time
        self._on_join_info = on_join_info
        self._viewer_present = viewer_present
        self._ws: ClientConnection | None = None
        self._opened_at = 0.0
        self._stopping = False
        self._speech_ends_at = 0.0   # kad avatar zavrsava poslednji poslat zvuk (zvuk ide odjednom, govor traje)

        self.speaking = False
        self.sessions = 0
        self._closed_seconds = 0.0
        self.audio_seconds = 0.0

    @property
    def connected(self) -> bool:
        return self._ws is not None

    @property
    def session_seconds(self) -> float:
        """Ukupno vreme otvorenih sesija, ukljucujuci trenutnu."""
        current = time.monotonic() - self._opened_at if self._ws else 0.0
        return self._closed_seconds + current

    async def run(self) -> None:
        """Drzi sesiju otvorenom dok je avatar stranica otvorena."""
        backoff = 1
        async with httpx.AsyncClient(timeout=15) as http:
            while True:
                await self._viewer_present.wait()
                started = time.monotonic()
                try:
                    await self._session(http)
                except SimliError as exc:
                    if time.monotonic() - started < HEALTHY_SESSION_SECONDS:
                        self.renewing = False   # nova sesija nije uspela: glas ne ceka lice
                    if exc.fatal:
                        log.error("Simli: %s Avatar iskljucen - glas ide lokalno.", exc)
                        return
                    log.warning("Simli: %s", exc)
                except (websockets.WebSocketException, OSError) as exc:
                    if time.monotonic() - started < HEALTHY_SESSION_SECONDS:
                        self.renewing = False   # (stara sesija koja se obnavlja ne brise oznaku)
                    log.warning("Simli veza prekinuta (%s).", exc)

                if self._stopping:
                    return
                if not self._viewer_present.is_set():
                    backoff = 1
                    continue
                if time.monotonic() - started >= HEALTHY_SESSION_SECONDS:
                    backoff = 1
                log.info("Nova Simli sesija za %d s...", backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 60)

    async def send_audio(self, pcm: bytes) -> bool:
        """Salje zvuk avataru. Vraca False ako sesija nije otvorena."""
        ws = self._ws
        if ws is None or not pcm:
            return False
        # Simli izgovara samo pune komade: poslednji nepun se dopunjuje tisinom, inace kasni ili nestane.
        pcm = pcm + bytes(-len(pcm) % CHUNK_BYTES)
        try:
            for i in range(0, len(pcm), CHUNK_BYTES):
                await ws.send(pcm[i : i + CHUNK_BYTES])
        except websockets.WebSocketException:
            return False
        self.audio_seconds += len(pcm) / BYTES_PER_SECOND
        self._speech_ends_at = max(time.monotonic(), self._speech_ends_at) + len(pcm) / BYTES_PER_SECOND
        return True

    async def skip(self) -> None:
        """Prekida ono sto avatar trenutno govori."""
        ws = self._ws
        if ws is None:
            return
        try:
            await ws.send("SKIP")
        except websockets.WebSocketException:
            pass

    async def aclose(self) -> None:
        self._stopping = True
        if self._ws is not None:
            await self._close(self._ws)

    def usage_summary(self) -> str:
        return (
            f"{self.sessions} sesija, {self.session_seconds / 60:.1f} min otvoreno, "
            f"{self.audio_seconds / 60:.1f} min govora"
        )

    async def _session(self, http: httpx.AsyncClient) -> None:
        token = await create_token(
            http,
            self._api_key,
            self._face_id,
            self._max_session_length,
            self._max_idle_time,
        )
        url = f"{WS_URL}?{urlencode({'session_token': token})}"

        async with connect(url, max_size=None) as ws:
            self._ws = ws
            self._opened_at = time.monotonic()
            self.sessions += 1
            number = self.sessions
            log.info("Simli sesija #%d otvorena.", number)

            watcher = asyncio.create_task(self._close_when_viewer_leaves(ws))
            renewer = asyncio.create_task(self._renew_when_old(ws, number))
            try:
                async for raw in ws:
                    await self._on_message(ws, raw)
            finally:
                watcher.cancel()
                renewer.cancel()
                duration = time.monotonic() - self._opened_at
                self._closed_seconds += duration
                self._ws = None
                self.speaking = False
                log.info("Simli sesija #%d zatvorena posle %.0f s.", number, duration)
                await self._on_join_info(None)

    async def _on_message(self, ws: ClientConnection, raw: str | bytes) -> None:
        if isinstance(raw, bytes):
            try:
                raw = raw.decode()
            except UnicodeDecodeError:
                return
        text = raw.strip()
        if not text:
            return

        if text.startswith("{"):
            try:
                data = json.loads(text)
            except ValueError:
                log.debug("Simli: necitljiv JSON: %s", text[:200])
                return
            if "livekit_url" in data:
                log.info("Simli soba spremna - stranica ima 30 s da udje.")
                self.renewing = False
                await self._on_join_info(JoinInfo(data["livekit_url"], data["livekit_token"]))
                await ws.send("SKIP")
                await ws.send(BOOTSTRAP_SILENCE)
            elif "session_id" in data:
                # Korisno kad se prijavljuje problem Simli podrsci.
                log.info("Simli session_id: %s", data["session_id"])
            elif "video_metadata" in data:
                meta = data["video_metadata"]
                log.info(
                    "Simli video: %sx%s, %s fps",
                    meta.get("width"),
                    meta.get("height"),
                    meta.get("fps"),
                )
            else:
                log.debug("Simli JSON: %s", text[:200])
            return

        word = text.split()[0].rstrip(":").upper()
        if word == "SPEAK":
            self.speaking = True
            log.debug("Simli: avatar prica")
        elif word == "SILENT":
            self.speaking = False
            log.debug("Simli: avatar cuti")
        elif word in ("START", "ACK"):
            log.debug("Simli: %s", word)
        elif word in ("STOP", "CLOSING") or "ENDFRAME" in word:
            log.info("Simli zatvara sesiju: %s", text[:200])
        elif word in ("ERROR", "RATE"):
            log.error("Simli: %s", text[:200])
            if "API_KEY" in text.upper():
                raise SimliError("SIMLI_API_KEY nije ispravan.", fatal=True)
        else:
            log.debug("Simli: %s", text[:200])

    async def _close_when_viewer_leaves(self, ws: ClientConnection) -> None:
        absent_since: float | None = None
        while True:
            await asyncio.sleep(1)
            if self._viewer_present.is_set():
                absent_since = None
                continue
            if absent_since is None:
                absent_since = time.monotonic()
            elif time.monotonic() - absent_since >= VIEWER_GRACE_SECONDS:
                log.info(
                    "Avatar stranica zatvorena %d s - gasim Simli sesiju da ne trosi minute.",
                    VIEWER_GRACE_SECONDS,
                )
                await self._close(ws)
                return

    async def _renew_when_old(self, ws: ClientConnection, number: int) -> None:
        """Pre isteka sesije, u tisini, zatvara je - run() odmah otvara novu (oko 4 s bez lica, ali dok LUMI cuti)."""
        while True:
            await asyncio.sleep(1)
            now = time.monotonic()
            quiet_for = 0.0 if self.speaking else now - self._speech_ends_at
            if should_renew(now - self._opened_at, self._max_session_length, quiet_for):
                log.info("Simli sesija #%d se obnavlja u tisini (pre isteka od %d s).", number,
                         self._max_session_length)
                self.renewing = True
                self._ws = None   # zvuk u ovom trenutku ne ide u socket koji se zatvara
                await self._close(ws)
                return

    async def _close(self, ws: ClientConnection) -> None:
        try:
            await ws.send(b"DONE")
        except websockets.WebSocketException:
            pass
        await ws.close()
