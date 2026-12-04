"""LUMI-ino lice: Simli sesija + lokalna stranica koju prikazuje OBS.

Stranica web/avatar.html se u OBS-u otvara kao lokalni fajl (Browser Source
sa "Local file"), a za testiranje u browseru na http://127.0.0.1:<port>/.
Python joj preko lokalnog
websocket-a salje podatke za ulazak u LiveKit sobu, a ona javlja nazad sta se
desava (usla u sobu, stigao video, browser blokira zvuk...).

Simli sesija se otvara tek kad je bar jedna stranica otvorena: Simli gasi
sesiju ako niko ne udje u sobu za 30 s, a ovako se i ne trose minuti dok
OBS nije pokrenut.
"""

import asyncio
import json
import logging
from http import HTTPStatus

from websockets.asyncio.server import ServerConnection, serve
from websockets.datastructures import Headers
from websockets.exceptions import ConnectionClosed
from websockets.http11 import Request, Response

from config import REPO_ROOT
from simli import JoinInfo, SimliSession

log = logging.getLogger(__name__)

WEB_DIR = REPO_ROOT / "web"
STATIC_FILES = {
    "/": ("avatar.html", "text/html; charset=utf-8"),
    "/lumi.png": ("lumi.png", "image/png"),
}


def _log_crash(task: asyncio.Task) -> None:
    if not task.cancelled() and task.exception() is not None:
        log.error("Avatar zadatak '%s' je pao: %s", task.get_name(), task.exception())


class Avatar:
    def __init__(self, config) -> None:
        self.port = config.avatar_server_port
        self.viewer_present = asyncio.Event()
        # Stranica je javila da je usla u LiveKit sobu - tek tada ima smisla slati zvuk.
        self.room_joined = asyncio.Event()
        self._viewers: set[ServerConnection] = set()
        self._join_message = json.dumps({"type": "join", "info": None})
        self._tasks: list[asyncio.Task] = []
        self.session = SimliSession(
            api_key=config.simli_api_key,
            face_id=config.simli_face_id,
            max_session_length=config.simli_max_session_length,
            max_idle_time=config.simli_max_idle_time,
            on_join_info=self._publish,
            viewer_present=self.viewer_present,
        )

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def start(self) -> None:
        self._tasks = [
            asyncio.create_task(self._serve(), name="avatar-server"),
            asyncio.create_task(self.session.run(), name="simli-session"),
        ]
        for task in self._tasks:
            task.add_done_callback(_log_crash)

    async def stop(self) -> None:
        await self.session.aclose()
        # Sesija prva, da stigne da javi stranici da je gotova.
        for task in reversed(self._tasks):
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self._tasks = []

    @property
    def renewing(self) -> bool:
        """Simli sesija se upravo obnavlja (pre isteka od sat vremena): lice se vraca za par sekundi."""
        return self.session.renewing

    async def wait_until_ready(self, timeout: float) -> bool:
        try:
            await asyncio.wait_for(self.room_joined.wait(), timeout)
            return True
        except TimeoutError:
            return False

    async def send_audio(self, pcm: bytes) -> bool:
        """Vraca False ako avatar nije vidljiv - tada glas treba pustiti lokalno."""
        if not self.room_joined.is_set():
            return False
        return await self.session.send_audio(pcm)

    def usage_summary(self) -> str:
        return self.session.usage_summary()

    async def _publish(self, info: JoinInfo | None) -> None:
        self.room_joined.clear()
        payload = {"url": info.url, "token": info.token} if info else None
        self._join_message = json.dumps({"type": "join", "info": payload})
        for ws in list(self._viewers):
            try:
                await ws.send(self._join_message)
            except ConnectionClosed:
                pass

    async def _handle_viewer(self, ws: ServerConnection) -> None:
        self._viewers.add(ws)
        self.viewer_present.set()
        log.info("Avatar stranica otvorena (%d).", len(self._viewers))
        try:
            await ws.send(self._join_message)
            async for raw in ws:
                self._on_page_status(raw)
        except ConnectionClosed:
            pass
        finally:
            self._viewers.discard(ws)
            if not self._viewers:
                self.viewer_present.clear()
                self.room_joined.clear()
                log.info("Avatar stranica zatvorena.")

    def _on_page_status(self, raw: str | bytes) -> None:
        try:
            message = json.loads(raw)
        except (TypeError, ValueError):
            return
        state = message.get("state")
        if state == "joined":
            self.room_joined.set()
        elif state in ("left", "error"):
            self.room_joined.clear()
        level = logging.WARNING if state in ("error", "audio_blocked") else logging.INFO
        log.log(level, "Stranica: %s", message.get("text", state))

    def _process_request(self, connection: ServerConnection, request: Request) -> Response | None:
        path = request.path.split("?", 1)[0]
        if path == "/ws":
            return None  # nastavi websocket handshake

        entry = STATIC_FILES.get(path)
        if entry is None or not (WEB_DIR / entry[0]).is_file():
            return connection.respond(HTTPStatus.NOT_FOUND, "Not found\n")

        name, content_type = entry
        body = (WEB_DIR / name).read_bytes()
        headers = Headers(
            [
                ("Content-Type", content_type),
                ("Content-Length", str(len(body))),
                ("Cache-Control", "no-store"),
            ]
        )
        return Response(HTTPStatus.OK.value, HTTPStatus.OK.phrase, headers, body)

    async def _serve(self) -> None:
        async with serve(
            self._handle_viewer,
            "127.0.0.1",
            self.port,
            process_request=self._process_request,
        ) as server:
            log.info("Avatar stranica: %s", self.url)
            await server.serve_forever()
