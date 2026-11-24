"""Pusta snimljeni chat kroz ceo lanac, bez povezivanja na Twitch.

Ovako doradjujes personu: menjas persona/streamer.md, pokrenes ovo,
citas odgovore. Ne trosi Twitch token i ponovljivo je.

Pokretanje:
    python src/replay.py                  # poslednji log, 30 poruka
    python src/replay.py logs/chat-....jsonl 50
    python src/replay.py --model claude-haiku-4-5   # drugi model, za poredjenje

Ako je SIMLI_* podesen, odgovori idu kroz avatar - otvori adresu koju
ispise pre nego sto pocne.
"""

import argparse
import asyncio
import json
import logging
from pathlib import Path

from avatar import Avatar
from brain import MODEL, Brain
from config import LOG_DIR, load_config
from selector import MessageSelector
from speech import deliver
from tts import Voice

AVATAR_WAIT_SECONDS = 120

log = logging.getLogger("replay")


def latest_log() -> Path:
    logs = sorted(LOG_DIR.glob("chat-*.jsonl"))
    if not logs:
        raise SystemExit(
            "Nema logova u logs/. Pokreni prvo bota (src/main.py) da nakupi chat."
        )
    return logs[-1]


def load_messages(path: Path, limit: int) -> list[dict]:
    entries = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries[-limit:]


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    config = load_config()

    parser = argparse.ArgumentParser(description="Pusta snimljeni chat kroz ceo lanac")
    parser.add_argument("log", nargs="?", type=Path, help="log chata (podrazumevano poslednji)")
    parser.add_argument("limit", nargs="?", type=int, default=30, help="koliko poruka (podrazumevano 30)")
    parser.add_argument("--model", default=MODEL, help="Claude model (podrazumevano %(default)s)")
    args = parser.parse_args()
    path, limit = args.log or latest_log(), args.limit

    entries = load_messages(path, limit)
    print(f"\nPustam {len(entries)} poruka iz {path.name}\n" + "=" * 60)

    if not config.anthropic_key:
        raise SystemExit(
            "ANTHROPIC_API_KEY nije postavljen u .env - replay bez njega nema sta da radi."
        )

    brain = Brain(api_key=config.anthropic_key, model=args.model, log_dir=LOG_DIR)
    # Cooldown 0: u replay-u hocemo odgovor na svaku podobnu poruku.
    selector = MessageSelector(bot_name=config.streamer_name, cooldown_seconds=0.0)

    voice = None
    if config.can_speak:
        voice = Voice(api_key=config.elevenlabs_key, voice_id=config.elevenlabs_voice_id, speed=config.voice_speed,
                  model=config.voice_model, stability=config.voice_stability)
        print("(glas ukljucen - ELEVENLABS_API_KEY je postavljen)")

    avatar = None
    if config.can_animate:
        avatar = Avatar(config)
        avatar.start()
        print(f"(avatar ukljucen - otvori {avatar.url} u browseru ili OBS-u)")
        if not await avatar.wait_until_ready(AVATAR_WAIT_SECONDS):
            print(f"(avatar se nije pojavio za {AVATAR_WAIT_SECONDS} s - glas ide kroz zvucnike)")
    print()

    try:
        for entry in entries:
            user = entry.get("user_name") or entry.get("user_login", "?")
            text = entry.get("text", "")
            print(f"  <{user}> {text}")

            selector.add(user, text)
            target, context = selector.pick()
            if target is None:
                continue

            reply = await brain.respond(target.user, target.text, context)
            if reply:
                print(f"\n  >> {reply}\n")
                selector.add_own(reply)
                if voice:
                    await deliver(voice, avatar, reply, since=target.received_at)
            selector.done()
    finally:
        print("=" * 60)
        print(brain.usage_summary())
        if voice:
            print(voice.usage_summary())
        if avatar:
            print(avatar.usage_summary())
            await avatar.stop()
        if voice:
            await voice.aclose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nZaustavljeno.")
