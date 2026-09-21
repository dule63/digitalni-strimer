"""Helix API i validacija tokena."""

from dataclasses import dataclass

import httpx

VALIDATE_URL = "https://id.twitch.tv/oauth2/validate"
HELIX = "https://api.twitch.tv/helix"

# Prva dva scope-a su obavezna (chat), ostala su za follow i sub reakcije.
TOKEN_SCOPES = "user:read:chat user:bot moderator:read:followers channel:read:subscriptions"
TOKEN_COMMAND = f'twitch token -u -s "{TOKEN_SCOPES}"'


class TwitchApiError(Exception):
    pass


@dataclass
class TokenInfo:
    login: str
    user_id: str
    scopes: list[str]
    expires_in: int


async def validate_token(client: httpx.AsyncClient, token: str) -> TokenInfo:
    """Provera da li je token validan i kome pripada.

    Twitch trazi da se user access token validira bar jednom na sat vremena.
    """
    resp = await client.get(VALIDATE_URL, headers={"Authorization": f"OAuth {token}"})
    if resp.status_code == 401:
        raise TwitchApiError(
            "Token je istekao ili nije validan. Generisi novi sa:\n"
            f"  {TOKEN_COMMAND}"
        )
    resp.raise_for_status()
    data = resp.json()
    return TokenInfo(
        login=data["login"],
        user_id=data["user_id"],
        scopes=data.get("scopes") or [],
        expires_in=data.get("expires_in", 0),
    )


async def get_user_id(
    client: httpx.AsyncClient, client_id: str, token: str, login: str
) -> str:
    """Prevodi Twitch korisnicko ime u numericki user ID."""
    resp = await client.get(
        f"{HELIX}/users",
        params={"login": login},
        headers={"Client-Id": client_id, "Authorization": f"Bearer {token}"},
    )
    resp.raise_for_status()
    users = resp.json().get("data", [])
    if not users:
        raise TwitchApiError(f"Twitch nalog '{login}' ne postoji.")
    return users[0]["id"]


async def create_subscription(
    client: httpx.AsyncClient,
    client_id: str,
    token: str,
    session_id: str,
    sub_type: str,
    version: str,
    condition: dict[str, str],
) -> None:
    """Kreira EventSub pretplatu vezanu za otvorenu websocket sesiju."""
    resp = await client.post(
        f"{HELIX}/eventsub/subscriptions",
        headers={
            "Client-Id": client_id,
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        json={
            "type": sub_type,
            "version": version,
            "condition": condition,
            "transport": {"method": "websocket", "session_id": session_id},
        },
    )
    if resp.status_code == 403:
        raise TwitchApiError(
            f"Twitch je odbio pretplatu na '{sub_type}' (403).\n"
            "Najcesci uzrok: bot nalog nema dozvolu za taj kanal.\n"
            "Resenje: u chatu svog kanala ukucaj  /mod IME_BOT_NALOGA"
        )
    if resp.status_code not in (200, 202):
        raise TwitchApiError(
            f"Neuspesna pretplata na '{sub_type}': {resp.status_code} {resp.text}"
        )
