"""Automatsko osvezavanje Twitch tokena.

User access token traje par sati. Bez ovoga bot usred strima prestane da
cita chat i mora rucno da se generise nov token.

Refresh token kod "Confidential" aplikacije ne istice, pa se novi access
token uzima programski:

    POST https://id.twitch.tv/oauth2/token
      grant_type=refresh_token & refresh_token & client_id & client_secret
    -> access_token, refresh_token, expires_in

Twitch moze da vrati NOV refresh token, pa se svaki put upisuje u .env -
inace sledece osvezavanje ne bi radilo.
"""

import asyncio
import logging
import time
from typing import Awaitable, Callable

import httpx

from config import update_env
from twitch_api import TokenInfo, TwitchApiError, validate_token

log = logging.getLogger(__name__)

REFRESH_URL = "https://id.twitch.tv/oauth2/token"
# Osvezavamo pre isteka, da ne ostanemo bez tokena usred strima.
REFRESH_MARGIN_SECONDS = 900
CHECK_INTERVAL_SECONDS = 60

OnRefresh = Callable[[], Awaitable[None]]


class TokenManager:
    """Drzi vazeci access token i sam ga osvezava pre isteka."""

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        access_token: str,
        refresh_token: str,
    ) -> None:
        self.client_id = client_id
        self._client_secret = client_secret
        self.access_token = access_token
        self._refresh_token = refresh_token
        self._expires_at = 0.0

    @property
    def can_refresh(self) -> bool:
        return bool(self._client_secret and self._refresh_token)

    @property
    def seconds_left(self) -> float:
        return max(0.0, self._expires_at - time.monotonic())

    async def prime(self, http: httpx.AsyncClient) -> TokenInfo:
        """Proverava token na startu i osvezava ga ako je istekao ili pri kraju."""
        try:
            info = await validate_token(http, self.access_token)
        except TwitchApiError:
            if not self.can_refresh:
                raise
            log.info("Token je istekao - osvezavam ga.")
            await self.refresh(http)
            info = await validate_token(http, self.access_token)
        else:
            self._expires_at = time.monotonic() + info.expires_in
            if info.expires_in < REFRESH_MARGIN_SECONDS and self.can_refresh:
                log.info("Token istice za %d min - osvezavam ga odmah.", info.expires_in // 60)
                await self.refresh(http)
                info = await validate_token(http, self.access_token)

        self._expires_at = time.monotonic() + info.expires_in
        if not self.can_refresh:
            log.warning(
                "Nema TWITCH_CLIENT_SECRET/TWITCH_REFRESH_TOKEN - token nece moci "
                "sam da se osvezi i istice za %d min.",
                info.expires_in // 60,
            )
        return info

    async def run(self, http: httpx.AsyncClient) -> None:
        """Pozadinska petlja koja osvezava token pre isteka."""
        if not self.can_refresh:
            return
        while True:
            await asyncio.sleep(CHECK_INTERVAL_SECONDS)
            if self.seconds_left > REFRESH_MARGIN_SECONDS:
                continue
            try:
                await self.refresh(http)
            except TwitchApiError as exc:
                log.error("Osvezavanje tokena nije uspelo: %s", exc)
                # Probaj ponovo kroz minut; token jos uvek moze da vazi.
                await asyncio.sleep(CHECK_INTERVAL_SECONDS)

    async def refresh(self, http: httpx.AsyncClient) -> None:
        if not self.can_refresh:
            raise TwitchApiError(
                "Token je istekao, a nema TWITCH_CLIENT_SECRET/TWITCH_REFRESH_TOKEN "
                "za osvezavanje. Pokreni:  scripts\\import_twitch_cli.py"
            )

        try:
            resp = await http.post(
                REFRESH_URL,
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": self._refresh_token,
                    "client_id": self.client_id,
                    "client_secret": self._client_secret,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        except httpx.HTTPError as exc:
            raise TwitchApiError(f"Nema veze sa Twitch-om pri osvezavanju ({exc}).")

        if resp.status_code in (400, 401):
            raise TwitchApiError(
                "Twitch je odbio refresh token. Najcesce znaci da je povucen "
                'ili da je Client Secret promenjen. Generisi nov token sa:\n'
                '  twitch token -u -s "user:read:chat user:bot"\n'
                "pa pokreni:  .venv\\Scripts\\python.exe scripts\\import_twitch_cli.py"
            )
        if resp.status_code != 200:
            raise TwitchApiError(f"Osvezavanje tokena: {resp.status_code} {resp.text[:200]}")

        data = resp.json()
        self.access_token = data["access_token"]
        # Twitch moze da vrati nov refresh token - stari tada vise ne radi.
        self._refresh_token = data.get("refresh_token", self._refresh_token)
        self._expires_at = time.monotonic() + data.get("expires_in", 0)

        update_env(
            {
                "TWITCH_BOT_TOKEN": self.access_token,
                "TWITCH_REFRESH_TOKEN": self._refresh_token,
            }
        )
        log.info(
            "Token osvezen, vazi jos %d min (upisan u .env).",
            int(self.seconds_left // 60),
        )
