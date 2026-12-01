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


def update_env(values: dict[str, str]) -> None:
    """Upisuje vrednosti u .env, cuvajuci komentare i redosled.

    Koristi se kad Twitch vrati nov token - stari mora da se zameni, inace
    sledece pokretanje opet trazi rucno generisanje.
    """
    path = REPO_ROOT / ".env"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    remaining = dict(values)
    result = []

    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in remaining:
                result.append(f"{key}={remaining.pop(key)}")
                continue
        result.append(line)

    for key, value in remaining.items():
        result.append(f"{key}={value}")

    path.write_text("\n".join(result) + "\n", encoding="utf-8")
    os.environ.update(values)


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


def _int(name: str, default: int) -> int:
    value = os.getenv(name, "").strip()
    if not value:
        return default
    try:
        return int(value)
    except ValueError:
        raise ConfigError(f"{name} mora biti ceo broj, a ne '{value}'.")


SPEED_RANGE = (0.7, 1.2)   # ElevenLabs ne prima brzinu van ovoga


def _float_in(name: str, default: float, low: float, high: float) -> float:
    value = os.getenv(name, "").strip()
    if not value:
        return default
    try:
        number = float(value)
    except ValueError:
        raise ConfigError(f"{name} mora biti broj (npr. {default}), a ne '{value}'.")
    return min(high, max(low, number))


def voice_speed() -> float:
    """VOICE_SPEED iz .env (prazno = 0.8, proba 24.11.), secena na opseg koji ElevenLabs prima."""
    return _float_in("VOICE_SPEED", 0.8, *SPEED_RANGE)


def voice_model() -> str:
    """VOICE_MODEL iz .env: ElevenLabs model (prazno = eleven_flash_v2_5, najbrzi)."""
    return os.getenv("VOICE_MODEL", "").strip() or "eleven_flash_v2_5"


def voice_stability() -> float:
    """VOICE_STABILITY iz .env, 0-1 (prazno = 0.5): manje = zivlji glas, vise = ujednaceniji."""
    return _float_in("VOICE_STABILITY", 0.5, 0.0, 1.0)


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

        # Bez ovoga token ne moze sam da se osvezi i istice za par sati.
        self.client_secret = os.getenv("TWITCH_CLIENT_SECRET", "").strip()
        self.refresh_token = os.getenv("TWITCH_REFRESH_TOKEN", "").strip()

        # Faza 2. Prazan kljuc znaci da bot samo slusa i loguje, bez odgovaranja.
        self.anthropic_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
        self.reply_cooldown = float(os.getenv("REPLY_COOLDOWN_SECONDS", "3"))
        # Caskanje kad je chat tih. 0 = iskljuceno.
        self.idle_chatter_seconds = _int("IDLE_CHATTER_SECONDS", 15)
        self.idle_chatter_max_seconds = _int("IDLE_CHATTER_MAX_SECONDS", 60)

        # Ime po kome ga chat zove - ne mora da bude isto kao ime kanala.
        # Koristi se da bot prepozna kad mu se neko direktno obraca.
        self.streamer_name = os.getenv("STREAMER_NAME", "").strip() or self.channel

        # Nedelja 3. Prazno = bot i dalje samo ispisuje odgovor, bez glasa.
        self.elevenlabs_key = os.getenv("ELEVENLABS_API_KEY", "").strip()
        self.elevenlabs_voice_id = os.getenv("ELEVENLABS_VOICE_ID", "").strip()
        self.voice_speed = voice_speed()
        self.voice_model = voice_model()
        self.voice_stability = voice_stability()

        # Avatar (Simli). Prazno = glas ide kroz lokalne zvucnike, bez lica.
        self.simli_api_key = os.getenv("SIMLI_API_KEY", "").strip()
        self.simli_face_id = os.getenv("SIMLI_FACE_ID", "").strip()
        self.simli_max_session_length = _int("SIMLI_MAX_SESSION_LENGTH", 3600)
        self.simli_max_idle_time = _int("SIMLI_MAX_IDLE_TIME", 300)
        self.avatar_server_port = _int("AVATAR_SERVER_PORT", 8765)

    @property
    def can_reply(self) -> bool:
        return bool(self.anthropic_key)

    @property
    def can_speak(self) -> bool:
        return bool(self.elevenlabs_key and self.elevenlabs_voice_id)

    @property
    def can_animate(self) -> bool:
        return self.can_speak and bool(self.simli_api_key and self.simli_face_id)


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
