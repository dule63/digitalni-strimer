"""Nedelja 1: bot koji cita Twitch chat i loguje ga. Bez AI-a.

Pokretanje:  python src/main.py
"""

import asyncio
import json
import logging
from datetime import datetime, timezone

import httpx

from config import LOG_DIR, load_config
from eventsub import EventSubClient
from twitch_api import (
    TwitchApiError,
    create_subscription,
    get_user_id,
    validate_token,
)

log = logging.getLogger("strimer")

REQUIRED_SCOPES = {"user:read:chat", "user:bot"}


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


async def run_mock(config) -> None:
    """Mock rezim: lokalni EventSub server iz Twitch CLI-ja.

    Nema tokena, nema pretplate - dogadjaje ubacujes rucno komandom
    'twitch event trigger channel.chat.message --transport=websocket'.
    """
    log.info("MOCK rezim - lokalni server, bez Twitch kredencijala.")
    log.info("Server: %s", config.eventsub_url)

    async def on_welcome(session_id: str) -> None:
        log.info("Sesija %s otvorena.", session_id)
        log.info(
            "U drugom terminalu pokreni:\n"
            "  twitch event trigger channel.chat.message --transport=websocket\n"
        )

    async def on_notification(sub_type: str, event: dict) -> None:
        if sub_type == "channel.chat.message":
            record_message(event)

    client = EventSubClient(on_welcome=on_welcome, on_notification=on_notification)
    await client.run(config.eventsub_url)


async def main() -> None:
    setup_logging()
    config = load_config()

    if config.mock:
        await run_mock(config)
        return

    async with httpx.AsyncClient(timeout=10) as http:
        token_info = await validate_token(http, config.bot_token)
        log.info("Bot nalog: %s (id %s)", token_info.login, token_info.user_id)

        missing = REQUIRED_SCOPES - set(token_info.scopes)
        if missing:
            log.error(
                "Tokenu nedostaju scope-ovi: %s\n"
                'Generisi novi sa:  twitch token -u -s "user:read:chat user:bot"',
                " ".join(sorted(missing)),
            )
            raise SystemExit(1)

        if token_info.expires_in < 900:
            log.warning(
                "Token istice za %d minuta - uskoro ce trebati novi.",
                token_info.expires_in // 60,
            )

        broadcaster_id = await get_user_id(
            http, config.client_id, config.bot_token, config.channel
        )
        log.info("Kanal: %s (id %s)", config.channel, broadcaster_id)

        async def on_welcome(session_id: str) -> None:
            await create_subscription(
                http,
                client_id=config.client_id,
                token=config.bot_token,
                session_id=session_id,
                sub_type="channel.chat.message",
                version="1",
                condition={
                    "broadcaster_user_id": broadcaster_id,
                    "user_id": token_info.user_id,
                },
            )
            log.info("Pretplata aktivna. Slusam chat - Ctrl+C za prekid.\n")

        async def on_notification(sub_type: str, event: dict) -> None:
            if sub_type == "channel.chat.message":
                record_message(event)

        client = EventSubClient(on_welcome=on_welcome, on_notification=on_notification)
        await client.run(config.eventsub_url)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nZaustavljeno.")
    except TwitchApiError as exc:
        print(f"\nGreska: {exc}")
        raise SystemExit(1)
