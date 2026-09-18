"""EventSub websocket klijent.

Obradjuje pet tipova poruka koje Twitch salje: session_welcome,
session_keepalive, notification, session_reconnect i revocation.
"""

import asyncio
import json
import logging
from collections import deque
from typing import Awaitable, Callable

import websockets
from websockets.asyncio.client import connect

log = logging.getLogger(__name__)

DEFAULT_URL = "wss://eventsub.wss.twitch.tv/ws?keepalive_timeout_seconds=30"

# Twitch moze da isporuci istu poruku vise puta - pamtimo skorije ID-jeve.
_SEEN_LIMIT = 500

OnWelcome = Callable[[str], Awaitable[None]]
OnNotification = Callable[[str, dict], Awaitable[None]]


class EventSubClient:
    def __init__(self, on_welcome: OnWelcome, on_notification: OnNotification) -> None:
        self._on_welcome = on_welcome
        self._on_notification = on_notification
        self._seen: deque[str] = deque(maxlen=_SEEN_LIMIT)
        self._seen_set: set[str] = set()

    def _is_duplicate(self, message_id: str) -> bool:
        if message_id in self._seen_set:
            return True
        if len(self._seen) == self._seen.maxlen:
            self._seen_set.discard(self._seen[0])
        self._seen.append(message_id)
        self._seen_set.add(message_id)
        return False

    async def run(self, url: str = DEFAULT_URL) -> None:
        """Petlja koja se sama povezuje ponovo pri prekidu veze."""
        base_url = url
        current_url = url
        backoff = 1
        while True:
            try:
                next_url = await self._session(current_url)
                backoff = 1
                if next_url:
                    # session_reconnect: Twitch nam je dao novu adresu.
                    current_url = next_url
                    continue
                log.warning("Veza zatvorena, ponovno povezivanje...")
            except websockets.ConnectionClosed:
                log.warning("Veza prekinuta, ponovno povezivanje za %ss...", backoff)
            except OSError as exc:
                log.warning("Mrezna greska (%s), pokusaj za %ss...", exc, backoff)

            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60)
            current_url = base_url

    async def _session(self, url: str) -> str | None:
        """Jedna websocket sesija. Vraca novu adresu ako je trazen reconnect."""
        async with connect(url, max_size=None) as ws:
            log.info("Povezan na EventSub.")
            async for raw in ws:
                message = json.loads(raw)
                metadata = message["metadata"]
                msg_type = metadata["message_type"]

                if self._is_duplicate(metadata["message_id"]):
                    continue

                if msg_type == "session_welcome":
                    session_id = message["payload"]["session"]["id"]
                    # Pretplate se moraju kreirati u roku od 10 sekundi.
                    await self._on_welcome(session_id)

                elif msg_type == "notification":
                    sub_type = metadata["subscription_type"]
                    await self._on_notification(sub_type, message["payload"]["event"])

                elif msg_type == "session_reconnect":
                    return message["payload"]["session"]["reconnect_url"]

                elif msg_type == "revocation":
                    sub = message["payload"]["subscription"]
                    log.warning(
                        "Twitch je povukao pretplatu '%s' (%s) - pravim novu.",
                        sub.get("type"),
                        sub.get("status"),
                    )
                    # Npr. posle osvezavanja tokena. Nova veza znaci i novu
                    # pretplatu, sa tokenom koji trenutno vazi.
                    await ws.close()
                    return None

                elif msg_type == "session_keepalive":
                    log.debug("keepalive")

        return None
