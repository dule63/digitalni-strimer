"""Digitalni strimer: Twitch chat -> LUMI (Claude) -> glas -> avatar.

Svaki sloj je opcion i ukljucuje se kad je njegov kljuc u .env:
bez ANTHROPIC_API_KEY bot samo loguje chat, bez ELEVENLABS_* samo pise
odgovore, bez SIMLI_* glas ide kroz lokalne zvucnike umesto kroz avatar.

Pokretanje:  python src/main.py
"""

import asyncio
import json
import logging
from datetime import datetime, timezone

import httpx

from avatar import Avatar
from brain import Brain
from config import LOG_DIR, load_config
from eventsub import EventSubClient
from idle import IdleChatter
from selector import MessageSelector
from speech import deliver
from tts import Voice
from twitch_api import TwitchApiError, create_subscription, get_user_id
from twitch_auth import TokenManager

log = logging.getLogger("strimer")

REQUIRED_SCOPES = {"user:read:chat", "user:bot"}

# Dok avatar nije na ekranu, ovoliko cesto se proverava da li se pojavio.
IDLE_RECHECK_SECONDS = 2.0


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(message)s",
        datefmt="%H:%M:%S",
    )


def chat_log_path() -> "str":
    """Jedan JSONL fajl po danu - koristice se kasnije za analizu i personu."""
    LOG_DIR.mkdir(exist_ok=True)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return str(LOG_DIR / f"chat-{today}.jsonl")


def record_message(event: dict) -> None:
    """Ispisuje poruku u konzolu i dopisuje je u dnevni JSONL fajl."""
    author = event["chatter_user_name"]
    text = event["message"]["text"]
    print(f"  <{author}> {text}")

    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "message_id": event["message_id"],
        "user_id": event["chatter_user_id"],
        "user_login": event["chatter_user_login"],
        "user_name": author,
        "text": text,
        "message_type": event.get("message_type"),
        "badges": [b.get("set_id") for b in event.get("badges") or []],
        "is_reply": bool(event.get("reply")),
        "bits": (event.get("cheer") or {}).get("bits"),
    }
    with open(chat_log_path(), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def record_reply(target_user: str, target_text: str, reply: str) -> None:
    """Cuva par poruka-odgovor da bi se persona posle mogla oceniti."""
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "kind": "reply",
        "to_user": target_user,
        "to_text": target_text,
        "reply": reply,
    }
    with open(chat_log_path(), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def record_idle(move: str, line: str) -> None:
    """Cuva ono sto je LUMI rekla sama od sebe i na koju temu."""
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "kind": "idle",
        "move": move,
        "reply": line,
    }
    with open(chat_log_path(), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


class Pipeline:
    """Chat poruka -> log -> selekcija -> Claude -> (opciono) glas i avatar."""

    def __init__(self, config) -> None:
        self.brain = Brain(api_key=config.anthropic_key) if config.can_reply else None
        self.voice = (
            Voice(api_key=config.elevenlabs_key, voice_id=config.elevenlabs_voice_id)
            if config.can_speak
            else None
        )
        self.avatar = Avatar(config) if config.can_animate else None
        self.selector = MessageSelector(
            bot_name=config.streamer_name,
            cooldown_seconds=config.reply_cooldown,
        )
        self.idle = (
            IdleChatter(config.idle_chatter_seconds, config.idle_chatter_max_seconds)
            if config.idle_chatter_seconds > 0
            else None
        )
        self._wake = asyncio.Event()
        self._responder: asyncio.Task | None = None

    async def handle(self, event: dict) -> None:
        """Samo belezi poruku i budi odgovaraca - ne ceka da LUMI odgovori.

        Da ovde cekamo odgovor, citanje chata bi stajalo dok LUMI prica.
        """
        record_message(event)
        if self.brain is None:
            return

        self.selector.add(event["chatter_user_name"], event["message"]["text"])
        if self.idle:
            self.idle.chat_activity()
        self._wake.set()

    async def _respond_loop(self) -> None:
        """Jedan govor u isto vreme, pa pauza, pa sledeci.

        Poruka koja stigne dok LUMI prica ceka u selektoru i dobija odgovor
        cim pauza istekne - ne tek kad neko napise nesto novo. Kad nema
        poruka dovoljno dugo, LUMI sama zapocne nesto.
        """
        while True:
            self._wake.clear()
            target, context = self.selector.pick()
            if target is not None:
                await self._turn(self._reply(target, context))
                continue

            wait = self.selector.seconds_until_ready()
            if wait is None and self.idle is not None:
                if not self._on_screen():
                    wait = IDLE_RECHECK_SECONDS
                else:
                    wait = self.idle.seconds_until_due()
                    if wait == 0.0:
                        await self._turn(self._idle_line())
                        continue

            try:
                await asyncio.wait_for(self._wake.wait(), timeout=wait)
            except TimeoutError:
                pass

    async def _turn(self, speech) -> None:
        try:
            await speech
        except Exception:
            # Jedna losa poruka ne sme da ugasi LUMI za ostatak strima.
            log.exception("Greska pri odgovoru - nastavljam.")
        finally:
            self.selector.done()
            if self.idle:
                self.idle.spoke()

    def _on_screen(self) -> bool:
        """Bez OBS-a LUMI ne bi imala kome da prica, pa ne caska."""
        return self.avatar is None or self.avatar.room_joined.is_set()

    async def _reply(self, target, context) -> None:
        reply = await self.brain.respond(target.user, target.text, context)
        if not reply:
            return
        print(f"\n  >> {reply}\n")
        self.selector.add_own(reply)
        record_reply(target.user, target.text, reply)
        if self.voice:
            await deliver(self.voice, self.avatar, reply, since=target.received_at)

    async def _idle_line(self) -> None:
        move = self.idle.next_move()
        quiet = self.idle.quiet_for()
        log.info("Tisina %.0f s - LUMI sama pocinje: %s", quiet, move[:60])
        line = await self.brain.idle(move, list(self.selector.context), quiet)
        if not line:
            return
        print(f"\n  >> {line}\n")
        self.selector.add_own(line)
        record_idle(move, line)
        if self.voice:
            await deliver(self.voice, self.avatar, line)

    def start(self) -> None:
        """Javlja koji slojevi rade, pokrece avatar i odgovaraca."""
        if self.brain is not None:
            self._responder = asyncio.create_task(self._respond_loop(), name="responder")

        if self.brain is None:
            log.warning("ANTHROPIC_API_KEY nije postavljen - bot samo slusa i loguje.")
        elif self.voice is None:
            log.warning(
                "ELEVENLABS_API_KEY/ELEVENLABS_VOICE_ID nije postavljen - "
                "bot odgovara samo tekstom, bez glasa."
            )
        elif self.avatar is None:
            log.info("SIMLI_API_KEY/SIMLI_FACE_ID nije postavljen - glas ide kroz zvucnike.")
        else:
            self.avatar.start()
            log.info(
                "Avatar ukljucen - otvori %s u OBS-u ili browseru da se Simli sesija pokrene.",
                self.avatar.url,
            )

        if self.brain is not None:
            if self.idle is None:
                log.info("Caskanje kad je chat tih je iskljuceno (IDLE_CHATTER_SECONDS=0).")
            else:
                log.info(
                    "Kad je chat tih, LUMI sama prica posle %d s (razmak raste do %d s).",
                    self.idle.base,
                    self.idle.max,
                )

    async def aclose(self) -> None:
        if self._responder:
            self._responder.cancel()
            await asyncio.gather(self._responder, return_exceptions=True)
        if self.avatar:
            await self.avatar.stop()
        if self.voice:
            await self.voice.aclose()

    def summary(self) -> str | None:
        parts = []
        if self.brain:
            parts.append(f"Claude: {self.brain.usage_summary()}")
        if self.voice:
            parts.append(f"Glas: {self.voice.usage_summary()}")
        if self.avatar:
            parts.append(f"Avatar: {self.avatar.usage_summary()}")
        return " | ".join(parts) if parts else None


async def run_mock(config) -> None:
    """Mock rezim: lokalni EventSub server iz Twitch CLI-ja.

    Nema tokena, nema pretplate - dogadjaje ubacujes rucno komandom
    'twitch event trigger channel.chat.message --transport=websocket'.
    """
    log.info("MOCK rezim - lokalni server, bez Twitch kredencijala.")
    log.info("Server: %s", config.eventsub_url)

    pipeline = Pipeline(config)
    pipeline.start()

    async def on_welcome(session_id: str) -> None:
        log.info("Sesija %s otvorena.", session_id)
        log.info(
            "U drugom terminalu pokreni:\n"
            "  twitch event trigger channel.chat.message --transport=websocket\n"
        )

    async def on_notification(sub_type: str, event: dict) -> None:
        if sub_type == "channel.chat.message":
            await pipeline.handle(event)

    client = EventSubClient(on_welcome=on_welcome, on_notification=on_notification)
    try:
        await client.run(config.eventsub_url)
    finally:
        summary = pipeline.summary()
        if summary:
            log.info("Potroseno: %s", summary)
        await pipeline.aclose()


async def main() -> None:
    setup_logging()
    config = load_config()

    if config.mock:
        await run_mock(config)
        return

    async with httpx.AsyncClient(timeout=10) as http:
        tokens = TokenManager(
            client_id=config.client_id,
            client_secret=config.client_secret,
            access_token=config.bot_token,
            refresh_token=config.refresh_token,
        )
        token_info = await tokens.prime(http)
        log.info("Bot nalog: %s (id %s)", token_info.login, token_info.user_id)

        missing = REQUIRED_SCOPES - set(token_info.scopes)
        if missing:
            log.error(
                "Tokenu nedostaju scope-ovi: %s\n"
                'Generisi novi sa:  twitch token -u -s "user:read:chat user:bot"',
                " ".join(sorted(missing)),
            )
            raise SystemExit(1)

        broadcaster_id = await get_user_id(
            http, config.client_id, tokens.access_token, config.channel
        )
        log.info("Kanal: %s (id %s)", config.channel, broadcaster_id)

        async def on_welcome(session_id: str) -> None:
            # Token se cita u trenutku pretplate - posle osvezavanja je nov.
            await create_subscription(
                http,
                client_id=config.client_id,
                token=tokens.access_token,
                session_id=session_id,
                sub_type="channel.chat.message",
                version="1",
                condition={
                    "broadcaster_user_id": broadcaster_id,
                    "user_id": token_info.user_id,
                },
            )
            log.info("Pretplata aktivna. Slusam chat - Ctrl+C za prekid.\n")

        pipeline = Pipeline(config)
        pipeline.start()

        async def on_notification(sub_type: str, event: dict) -> None:
            if sub_type == "channel.chat.message":
                await pipeline.handle(event)

        client = EventSubClient(on_welcome=on_welcome, on_notification=on_notification)
        refresher = asyncio.create_task(tokens.run(http), name="token-refresh")
        try:
            await client.run(config.eventsub_url)
        finally:
            refresher.cancel()
            await asyncio.gather(refresher, return_exceptions=True)
            summary = pipeline.summary()
            if summary:
                log.info("Potroseno: %s", summary)
            await pipeline.aclose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nZaustavljeno.")
    except TwitchApiError as exc:
        print(f"\nGreska: {exc}")
        raise SystemExit(1)
