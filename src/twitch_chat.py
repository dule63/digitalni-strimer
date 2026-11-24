"""Veza sa Twitch chatom (EventSub): pravi kanal ili lokalni mock server iz Twitch CLI-ja.

Koriste je src/main.py (chat bez igre) i src/sims_bot.py --stream (LUMI igra Sims i prica sa chatom).
`pipeline` je bilo sta sa `dispatch(sub_type, event)` (main.Pipeline ili stage.Stage).
"""

import asyncio
import logging

import httpx

import events
from eventsub import EventSubClient
from twitch_api import TOKEN_COMMAND, TwitchApiError, create_subscription, get_user_id
from twitch_auth import TokenManager

log = logging.getLogger("strimer")

REQUIRED_SCOPES = {"user:read:chat", "user:bot"}


async def run_chat(config, pipeline) -> None:
    """Prima chat (i follow/sub/raid) dok se ne otkaze; config.mock = lokalni server bez tokena."""
    if config.mock:
        await _run_mock(config, pipeline)
    else:
        await _run_twitch(config, pipeline)


async def _run_mock(config, pipeline) -> None:
    """Mock rezim: lokalni EventSub server iz Twitch CLI-ja.

    Nema tokena, nema pretplate - dogadjaje ubacujes rucno komandom
    'twitch event trigger channel.chat.message --transport=websocket'.
    """
    log.info("MOCK rezim - lokalni server, bez Twitch kredencijala.")
    log.info("Server: %s", config.eventsub_url)

    async def on_welcome(session_id: str) -> None:
        log.info("Sesija %s otvorena.", session_id)
        log.info(
            "U drugom terminalu pokreni npr:\n"
            "  twitch event trigger channel.follow --transport=websocket\n"
            "  twitch event trigger channel.raid --transport=websocket\n"
            "  twitch event trigger channel.subscribe --transport=websocket\n"
        )

    client = EventSubClient(on_welcome=on_welcome, on_notification=pipeline.dispatch)
    await client.run(config.eventsub_url)


async def _run_twitch(config, pipeline) -> None:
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
                "Generisi novi sa:  %s",
                " ".join(sorted(missing)),
                TOKEN_COMMAND,
            )
            raise SystemExit(1)

        # Follow i sub reakcije su opcione - bez scope-a samo se preskacu.
        scopes = set(token_info.scopes)
        missing_events = sorted(
            {scope for *_, scope in events.subscriptions("", "") if scope and scope not in scopes}
        )
        if missing_events:
            log.warning(
                "Reakcije na follow/sub su iskljucene - tokenu fale scope-ovi: %s\n"
                "  Generisi nov token:  %s\n"
                "  pa pokreni:  .venv\\Scripts\\python.exe scripts\\import_twitch_cli.py",
                " ".join(missing_events),
                TOKEN_COMMAND,
            )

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
            # Dogadjaji nisu obavezni: ako Twitch odbije neki, chat i dalje radi.
            active = []
            for sub_type, version, condition, scope in events.subscriptions(
                broadcaster_id, token_info.user_id
            ):
                if scope is not None and scope not in scopes:
                    continue
                try:
                    await create_subscription(
                        http,
                        client_id=config.client_id,
                        token=tokens.access_token,
                        session_id=session_id,
                        sub_type=sub_type,
                        version=version,
                        condition=condition,
                    )
                    active.append(sub_type.removeprefix("channel."))
                except TwitchApiError as exc:
                    # Samo prvi red - saveti o /mod vaze za chat, ne za dogadjaje.
                    log.warning("Bez reakcije na %s: %s", sub_type, str(exc).splitlines()[0])
            if active:
                log.info("Reakcije ukljucene: %s", ", ".join(active))
            log.info("Pretplata aktivna. Slusam chat - Ctrl+C za prekid.\n")

        client = EventSubClient(on_welcome=on_welcome, on_notification=pipeline.dispatch)
        refresher = asyncio.create_task(tokens.run(http), name="token-refresh")
        try:
            await client.run(config.eventsub_url)
        finally:
            refresher.cancel()
            await asyncio.gather(refresher, return_exceptions=True)
