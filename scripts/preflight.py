"""Provera pre strima - jedna komanda koja kaze da li je sve spremno.

    .venv\\Scripts\\python.exe scripts\\preflight.py              # za strim od 3 h
    .venv\\Scripts\\python.exe scripts\\preflight.py --hours 5

Proverava kljuceve i servise (Claude, ElevenLabs, Twitch, Simli), igru, mod i
da li kredita ima za zadato trajanje. Nista ne menja i nikad ne ispisuje
kljuceve. Svaki servis zove po jednom - trosak je zanemarljiv.

Izlaz: 0 kad je sve spremno (upozorenja su dozvoljena), 1 kad ima gresaka.
"""

import argparse
import asyncio
import os
import socket
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "sims_mod"))

import anthropic  # noqa: E402
import httpx  # noqa: E402

import brain as chat_brain  # noqa: E402
from config import REPO_ROOT as _ROOT  # noqa: E402,F401  (ucitava i .env)
from persona import PERSONA_PATH, Persona  # noqa: E402
from simsbot import DEFAULT_PORT  # noqa: E402
from simsbot import lumi as sims_lumi  # noqa: E402
from simsbot.strings import GameStrings  # noqa: E402

OK, WARN, FAIL = "OK", "PAZI", "GRESKA"

# Procene za trajanje strima. Glas: ~200 recenica na sat po ~60 znakova.
VOICE_CHARS_PER_HOUR = 12_000
VOICE_PRICE_PER_1000 = 0.0484      # ElevenLabs Flash v2.5
CLAUDE_PER_HOUR = 0.05             # Haiku 5.5: LUMI u igri ~$0,02 + chat ~$0,02
REQUIRED_TWITCH_SCOPES = {"user:read:chat", "user:bot"}
ELEVENLABS = "https://api.elevenlabs.io/v1"


def env(name: str) -> str:
    return os.getenv(name, "").strip()


def number(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def check_claude() -> list[tuple[str, str]]:
    key = env("ANTHROPIC_API_KEY")
    if not key:
        return [(FAIL, "Claude: nema ANTHROPIC_API_KEY u .env - LUMI ne moze ni da prica ni da igra.")]
    results = []
    for label, model in {"chat": chat_brain.MODEL, "igra": sims_lumi.MODEL}.items():
        if any(model in text for _, text in results):
            continue
        try:
            anthropic.Anthropic(api_key=key, timeout=20.0, max_retries=0).messages.create(
                model=model, max_tokens=1, thinking={"type": "disabled"}, messages=[{"role": "user", "content": "ok"}])
        except anthropic.AuthenticationError:
            return [(FAIL, "Claude: kljuc nije ispravan (napravi nov na console.anthropic.com i upisi ga u .env).")]
        except anthropic.NotFoundError:
            results.append((FAIL, f"Claude: model {model} ({label}) ne postoji za ovaj kljuc."))
            continue
        except anthropic.APIStatusError as exc:
            message = str(getattr(exc, "message", exc))
            hint = " Dopuni kredit na console.anthropic.com." if "credit" in message.lower() else ""
            return [(FAIL, f"Claude: {message[:140]}{hint}")]
        except anthropic.APIConnectionError:
            return [(FAIL, "Claude: nema veze sa api.anthropic.com - proveri internet.")]
        results.append((OK, f"Claude: kljuc i model rade ({model})."))
    return results


def _detail(response: httpx.Response) -> dict:
    """Opis greske iz ElevenLabs odgovora ({'status': 'missing_permissions', ...}), ili prazno."""
    try:
        detail = response.json().get("detail")
    except ValueError:
        return {}
    return detail if isinstance(detail, dict) else {}


def check_voice(hours: float) -> list[tuple[str, str]]:
    key, voice_id = env("ELEVENLABS_API_KEY"), env("ELEVENLABS_VOICE_ID")
    if not key or not voice_id:
        return [(WARN, "ElevenLabs: nema kljuca ili glasa u .env - LUMI ce samo pisati, bez glasa.")]
    import tts

    results = []
    headers = {"xi-api-key": key}
    try:
        with httpx.Client(timeout=20) as http:
            # Isti poziv kojim LUMI govori, sa tri znaka - jedina provera koja radi i sa
            # kljucem koji ima samo dozvolu za govor.
            speech = http.post(tts.API_URL.format(voice_id=voice_id), params={"output_format": tts.OUTPUT_FORMAT},
                               headers=headers, json={"text": "Hi.", "model_id": tts.MODEL_ID})
            plan = http.get(f"{ELEVENLABS}/user/subscription", headers=headers)
    except httpx.HTTPError:
        return [(FAIL, "ElevenLabs: nema veze sa api.elevenlabs.io - proveri internet.")]
    if speech.status_code == 200 and speech.content:
        results.append((OK, "ElevenLabs: kljuc i glas rade (izgovorena probna rec)."))
    else:
        status = _detail(speech).get("status", "")
        if speech.status_code == 404 or "voice" in status:
            results.append((FAIL, "ElevenLabs: glas iz ELEVENLABS_VOICE_ID ne postoji."))
        elif "quota" in status or speech.status_code == 402:
            results.append((FAIL, "ElevenLabs: kredit je potrosen - dopuni ga pre strima."))
        elif speech.status_code == 401:
            results.append((FAIL, "ElevenLabs: kljuc nije ispravan ili nema dozvolu za govor (Text to Speech)."))
        else:
            results.append((FAIL, f"ElevenLabs: govor ne radi (odgovor {speech.status_code})."))
        return results
    needed = int(hours * VOICE_CHARS_PER_HOUR)
    if plan.status_code != 200:
        why = ("kljuc nema dozvolu 'User: Read'" if _detail(plan).get("status") == "missing_permissions"
               else f"odgovor {plan.status_code}")
        results.append((WARN, f"ElevenLabs: kredit ne moze da se procita ({why}) - proveri na elevenlabs.io "
                              f"da ima bar {number(needed)} znakova za {hours:g} h."))
        return results
    data = plan.json()
    left = int(data.get("character_limit", 0)) - int(data.get("character_count", 0))
    text = f"ElevenLabs: ostalo {number(left)} znakova, za {hours:g} h treba oko {number(needed)}."
    results.append((OK if left >= needed else FAIL, text if left >= needed else text + " Dopuni kredit ili skrati strim."))
    return results


def check_avatar() -> list[tuple[str, str]]:
    if env("SIMLI_API_KEY") and env("SIMLI_FACE_ID"):
        return [(OK, "Simli: kljuc i lice su u .env (sesija se ovde ne otvara, da ne trosi minute).")]
    return [(WARN, "Simli: nema kljuca ili lica u .env - glas ide kroz zvucnike, bez avatara.")]


async def _validate_twitch(token: str):
    from twitch_api import validate_token

    async with httpx.AsyncClient(timeout=15) as http:
        return await validate_token(http, token)


def check_twitch(hours: float) -> list[tuple[str, str]]:
    from twitch_api import TwitchApiError

    if env("TWITCH_MOCK").lower() in ("1", "true", "da", "yes"):
        return [(WARN, "Twitch: ukljucen je TWITCH_MOCK - bot ne cita pravi chat. Za strim ga iskljuci u .env.")]
    token = env("TWITCH_BOT_TOKEN")
    missing = [name for name in ("TWITCH_CLIENT_ID", "TWITCH_BOT_TOKEN", "TWITCH_CHANNEL") if not env(name)]
    if missing:
        return [(FAIL, f"Twitch: u .env nedostaje {', '.join(missing)}.")]
    can_refresh = bool(env("TWITCH_CLIENT_SECRET") and env("TWITCH_REFRESH_TOKEN"))
    try:
        info = asyncio.run(_validate_twitch(token))
    except TwitchApiError:
        if can_refresh:
            return [(WARN, "Twitch: token je istekao - bot ce ga sam osveziti pri pokretanju.")]
        return [(FAIL, "Twitch: token je istekao, a nema TWITCH_REFRESH_TOKEN - generisi nov token.")]
    except httpx.HTTPError:
        return [(FAIL, "Twitch: nema veze sa id.twitch.tv - proveri internet.")]
    lacking = REQUIRED_TWITCH_SCOPES - set(info.scopes)
    if lacking:
        return [(FAIL, f"Twitch: tokenu fale dozvole {', '.join(sorted(lacking))} - generisi nov token.")]
    if info.expires_in < hours * 3600 and not can_refresh:
        return [(FAIL, f"Twitch: token istice za {info.expires_in // 60} min, a nema TWITCH_REFRESH_TOKEN.")]
    return [(OK, f"Twitch: nalog {info.login}, kanal {env('TWITCH_CHANNEL')}; token vazi"
                 + (" i sam se osvezava." if can_refresh else f" jos {info.expires_in // 3600} h."))]


def check_game() -> list[tuple[str, str]]:
    results = []
    try:
        count = len(GameStrings(REPO_ROOT / "cache").strings)
    except Exception as exc:  # igra nije instalirana, fajl nije citljiv...
        count = 0
        results.append((FAIL, f"Sims 4: tekstovi igre nisu procitani ({exc})."))
    if count:
        results.append((OK, f"Sims 4: igra je nadjena, {number(count)} tekstova procitano."))
    elif not results:
        results.append((FAIL, "Sims 4: igra nije nadjena (tekstovi igre su prazni)."))

    import build as mod_build

    sims = mod_build.documents_folder() / "Electronic Arts" / "The Sims 4"
    installed = [sims / "Mods" / "LumiSims.ts4script", *(sims / "mod_data" / "lumi_sims_dev").rglob("*.pyc")]   # razvojna kopija je u lumi_sims/
    installed = [path for path in installed if path.exists()]
    if not installed:
        results.append((FAIL, "Mod: nije instaliran u igru - pokreni  .venv\\Scripts\\python.exe sims_mod\\build.py --install"))
        return results
    newest_installed = max(path.stat().st_mtime for path in installed)
    newest_source = max(path.stat().st_mtime for path in (REPO_ROOT / "sims_mod" / "lumi_sims").glob("*.py"))
    if newest_source > newest_installed + 1:
        results.append((FAIL, "Mod: u igri je starija verzija nego u kodu - pokreni  "
                              ".venv\\Scripts\\python.exe sims_mod\\build.py --install  (pa u igri lumi.reload)."))
    else:
        results.append((OK, "Mod: u igri je ista verzija kao u kodu."))
    return results


def check_obs() -> list[tuple[str, str]]:
    """OBS preko obs-websocket: bot na kraju (--minutes) sam gasi strim."""
    import obs

    live, error = asyncio.run(obs.stream_status())
    if error is not None:
        return [(WARN, f"OBS: {error}. Bot na kraju nece moci sam da ugasi strim - ugasi ga rucno.")]
    return [(OK, "OBS: veza radi, bot na kraju sam gasi strim" + (" (strim vec ide)." if live else "."))]


def check_local() -> list[tuple[str, str]]:
    results = []
    for label, path in (("strim", PERSONA_PATH), ("igra", sims_lumi.PERSONA_PATH)):
        try:
            length = len(Persona(path).text())
            results.append((OK, f"Licnost ({label}): {path.name}, {number(length)} znakova."))
        except Exception as exc:
            results.append((FAIL, f"Licnost ({label}): {exc}"))
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind(("127.0.0.1", DEFAULT_PORT))
            results.append((OK, f"Port {DEFAULT_PORT} je slobodan za Sims bota."))
        except OSError:
            results.append((WARN, f"Port {DEFAULT_PORT} je zauzet - Sims bot vec radi? (Ako radi, to je u redu.)"))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Provera pre strima")
    parser.add_argument("--hours", type=float, default=3.0, help="koliko sati traje strim (podrazumevano 3)")
    hours = parser.parse_args().hours
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    print(f"Provera pre strima ({hours:g} h)\n")
    if not (REPO_ROOT / ".env").exists():
        print(f"  [{FAIL}] Nema .env fajla - kopiraj .env.example u .env i popuni kljuceve.")
        print("\nNIJE SPREMNO")
        return 1

    results: list[tuple[str, str]] = []
    for check in (check_claude, lambda: check_voice(hours), check_avatar, lambda: check_twitch(hours),
                  check_game, check_obs, check_local):
        try:
            found = check()
        except Exception as exc:  # provera ne sme da padne zbog jednog servisa
            found = [(FAIL, f"Provera nije uspela: {type(exc).__name__}: {exc}")]
        for status, text in found:
            print(f"  [{status}]".ljust(11) + text)
        results += found

    voice_chars = int(hours * VOICE_CHARS_PER_HOUR)
    print(f"\nProcena za {hours:g} h: Claude oko ${hours * CLAUDE_PER_HOUR:.2f}, glas oko {number(voice_chars)} znakova "
          f"(~${voice_chars / 1000 * VOICE_PRICE_PER_1000:.2f}); Simli se naplacuje po minutu sesije.")

    failed = sum(1 for status, _ in results if status == FAIL)
    warned = sum(1 for status, _ in results if status == WARN)
    if failed:
        print(f"\nNIJE SPREMNO - ispravi {failed} {'gresku' if failed == 1 else 'greske'} iznad.")
        return 1
    print("\nSPREMNO" + (f" (uz {warned} upozorenja iznad)" if warned else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
