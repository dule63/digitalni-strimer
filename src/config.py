"""Ucitavanje podesavanja iz .env fajla."""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = REPO_ROOT / "logs"

PROD_EVENTSUB_URL = "wss://eventsub.wss.twitch.tv/ws?keepalive_timeout_seconds=30"
MOCK_EVENTSUB_URL = "ws://localhost:8080/ws"

load_dotenv(REPO_ROOT / ".env")


class ConfigError(Exception):
    pass


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ConfigError(
            f"Nedostaje {name} u .env fajlu. "
            f"Kopiraj .env.example u .env i popuni vrednosti."
        )
    return value


def _flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in ("1", "true", "da", "yes")


class Config:
    def __init__(self) -> None:
        # Mock rezim: lokalni EventSub server iz Twitch CLI-ja.
        # Ne trazi ni token ni Client ID - sve radi offline.
        self.mock = _flag("TWITCH_MOCK")

        default_url = MOCK_EVENTSUB_URL if self.mock else PROD_EVENTSUB_URL
        self.eventsub_url = os.getenv("TWITCH_EVENTSUB_URL", "").strip() or default_url

        if self.mock:
            self.client_id = ""
            self.bot_token = ""
            self.channel = os.getenv("TWITCH_CHANNEL", "mock").lstrip("#").lower()
        else:
            self.client_id = _required("TWITCH_CLIENT_ID")
            self.bot_token = _required("TWITCH_BOT_TOKEN")
            self.channel = _required("TWITCH_CHANNEL").lstrip("#").lower()

        # Faza 2. Prazan kljuc znaci da bot samo slusa i loguje, bez odgovaranja.
        self.anthropic_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
        self.reply_cooldown = float(os.getenv("REPLY_COOLDOWN_SECONDS", "10"))

        # Ime po kome ga chat zove - ne mora da bude isto kao ime kanala.
        # Koristi se da bot prepozna kad mu se neko direktno obraca.
        self.streamer_name = os.getenv("STREAMER_NAME", "").strip() or self.channel

        # Nedelja 3. Prazno = bot i dalje samo ispisuje odgovor, bez glasa.
        self.elevenlabs_key = os.getenv("ELEVENLABS_API_KEY", "").strip()
        self.elevenlabs_voice_id = os.getenv("ELEVENLABS_VOICE_ID", "").strip()

        # Avatar (VSeeFace preko VMC/OSC). Prazan port = bez avatara,
        # bot i dalje govori, samo bez pokreta usta.
        self.vmc_host = os.getenv("VMC_HOST", "127.0.0.1").strip()
        vmc_port_raw = os.getenv("VMC_PORT", "").strip()
        self.vmc_port = int(vmc_port_raw) if vmc_port_raw else None

    @property
    def can_reply(self) -> bool:
        return bool(self.anthropic_key)

    @property
    def can_speak(self) -> bool:
        return bool(self.elevenlabs_key and self.elevenlabs_voice_id)

    @property
    def can_animate(self) -> bool:
        return self.can_speak and self.vmc_port is not None


def load_config() -> Config:
    try:
        return Config()
    except ConfigError as exc:
        print(f"Greska u podesavanjima: {exc}", file=sys.stderr)
        print(
            "\nSavet: ako jos nemas Twitch kredencijale, stavi TWITCH_MOCK=1 u .env "
            "i radi protiv lokalnog servera. Vidi docs/nedelja-1.md.",
            file=sys.stderr,
        )
        raise SystemExit(1)
