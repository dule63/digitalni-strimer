"""Poredjenje ElevenLabs modela za LUMI-in glas: iste recenice, svaki model, WAV za preslusavanje.

Sa tvog naloga povuce spisak modela, pa svakim modelom koji ume tekst-u-govor izgovori iste
recenice (vesela, nervozna, tuzna, pitanje) sa glasom iz ELEVENLABS_VOICE_ID. Modeli koji
razumeju oznake ([laughs], [sighs]...) dobijaju i verziju sa oznakama. Za svaki snimak zapise
koliko je trebalo do prvog zvuka - na strimu to je kasnjenje pre nego sto LUMI progovori.

Pokretanje (iz foldera projekta):
    .venv\\Scripts\\python.exe scripts\\voice_compare.py
    .venv\\Scripts\\python.exe scripts\\voice_compare.py --models eleven_flash_v2_5 eleven_v3

Snimci idu u logs\\voice-compare\\DATUM-VREME\\ (ne ide u git), a spisak u spisak.txt.
Trosi ElevenLabs karaktere: oko 300 po modelu i stabilnosti.
"""

import argparse
import sys
import time
import wave
from datetime import datetime
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from config import LOG_DIR, load_config  # noqa: E402
from tts import BYTES_PER_SECOND, OUTPUT_FORMAT, SAMPLE_RATE  # noqa: E402

API = "https://api.elevenlabs.io/v1"
LINES = [
    ("nervozna", "Oh no, the toilet broke again. Andrew, why are you like this?"),
    ("vesela", "Wait, he actually caught a fish! I'm so proud of him!"),
    ("tuzna", "He's sitting alone again... nobody came to visit. That's kind of sad."),
    ("pitanje", "Okay chat, real question: should he cook pasta, or just eat cereal again?"),
]
TAGGED = [
    ("nervozna", "[sighs] Oh no, the toilet broke again. [frustrated] Andrew, why are you like this?"),
    ("vesela", "[gasps] Wait, he actually caught a fish! [laughs] I'm so proud of him!"),
    ("tuzna", "[sad] He's sitting alone again... nobody came to visit. That's kind of sad."),
    ("pitanje", "[curious] Okay chat, real question: should he cook pasta, or just eat cereal again?"),
]
# Oznake u zagradama razume v3 porodica (i noviji); stariji modeli bi ih procitali naglas.
def knows_tags(model_id: str) -> bool:
    return "v3" in model_id or "v4" in model_id


def stabilities(model_id: str) -> list[float]:
    # v3 prima samo 0.0 (Creative), 0.5 (Natural) i 1.0 (Robust).
    return [0.5, 0.0] if knows_tags(model_id) else [0.5, 0.35]


# Kad kljuc ne sme da cita spisak modela (ogranicen kljuc vraca 401), ide ovaj spisak.
KNOWN_MODELS = ["eleven_flash_v2_5", "eleven_turbo_v2_5", "eleven_multilingual_v2", "eleven_v3"]


def list_models(client: httpx.Client, key: str) -> list[str]:
    resp = client.get(f"{API}/models", headers={"xi-api-key": key})
    if resp.status_code == 401:
        print("Kljuc ne sme da cita spisak modela (401) - probam poznate:", ", ".join(KNOWN_MODELS))
        return list(KNOWN_MODELS)
    resp.raise_for_status()
    return [m["model_id"] for m in resp.json() if m.get("can_do_text_to_speech")]


def synthesize(client: httpx.Client, key: str, voice_id: str, model: str, text: str,
               stability: float, speed: float) -> tuple[bytes, float, str]:
    """(pcm, sekundi do prvog zvuka, napomena). Ako model ne prima brzinu, proba bez nje."""
    settings = {"stability": stability, "similarity_boost": 0.75, "speed": speed}
    note = ""
    for attempt in range(2):
        started = time.perf_counter()
        first = None
        chunks = []
        with client.stream("POST", f"{API}/text-to-speech/{voice_id}/stream",
                           params={"output_format": OUTPUT_FORMAT},
                           headers={"xi-api-key": key, "Content-Type": "application/json"},
                           json={"text": text, "model_id": model, "voice_settings": settings}) as resp:
            if resp.status_code != 200:
                body = resp.read().decode("utf-8", "replace")[:200]
                if attempt == 0 and "speed" in settings:
                    settings.pop("speed")
                    note = "bez brzine (model je ne prima)"
                    continue
                raise RuntimeError(f"{resp.status_code}: {body}")
            for chunk in resp.iter_bytes():
                if first is None and chunk:
                    first = time.perf_counter() - started
                chunks.append(chunk)
        return b"".join(chunks), first or 0.0, note
    raise RuntimeError("nije uspelo")


def save_wav(path: Path, pcm: bytes) -> None:
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", nargs="*", help="samo ovi modeli (podrazumevano: svi sa naloga)")
    args = parser.parse_args()
    config = load_config()
    if not config.can_speak:
        raise SystemExit("Nedostaje ELEVENLABS_API_KEY ili ELEVENLABS_VOICE_ID u .env.")
    out = LOG_DIR / "voice-compare" / datetime.now().strftime("%Y-%m-%d_%H-%M")
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    with httpx.Client(timeout=60) as client:
        models = args.models or list_models(client, config.elevenlabs_key)
        print("Modeli:", ", ".join(models))
        for model in models:
            for stability in stabilities(model):
                sets = [("", LINES)] + ([("-oznake", TAGGED)] if knows_tags(model) else [])
                for suffix, lines in sets:
                    for mood, text in lines:
                        name = f"{model}_stab{stability}{suffix}_{mood}.wav"
                        try:
                            pcm, first, note = synthesize(client, config.elevenlabs_key, config.elevenlabs_voice_id,
                                                          model, text, stability, config.voice_speed)
                        except Exception as exc:  # jedan los model ne sme da zaustavi ostale
                            rows.append(f"{name}: GRESKA {exc}")
                            print(f"  {name}: GRESKA {exc}")
                            break
                        save_wav(out / name, pcm)
                        line = f"{name}: prvi zvuk {first:.2f} s, trajanje {len(pcm) / BYTES_PER_SECOND:.1f} s {note}".rstrip()
                        rows.append(line)
                        print("  " + line)
    (out / "spisak.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"\nSnimci: {out}")


if __name__ == "__main__":
    main()
