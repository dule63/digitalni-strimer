"""Ucitavanje podesavanja iz .env fajla."""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = REPO_ROOT / "logs"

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


class Config:
    def __init__(self) -> None:
        self.client_id = _required("TWITCH_CLIENT_ID")
        self.bot_token = _required("TWITCH_BOT_TOKEN")
        self.channel = _required("TWITCH_CHANNEL").lstrip("#").lower()


def load_config() -> Config:
    try:
        return Config()
    except ConfigError as exc:
        print(f"Greska u podesavanjima: {exc}", file=sys.stderr)
        raise SystemExit(1)
