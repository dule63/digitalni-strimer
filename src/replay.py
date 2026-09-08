"""Pusta snimljeni chat kroz ceo lanac, bez povezivanja na Twitch.

Ovako doradjujes personu: menjas persona/streamer.md, pokrenes ovo,
citas odgovore. Ne trosi Twitch token i ponovljivo je.

Pokretanje:
    python src/replay.py                  # poslednji log, 30 poruka
    python src/replay.py logs/chat-....jsonl 50
"""

import asyncio
import json
import logging
import sys
from pathlib import Path

from avatar import AvatarLink
from brain import Brain
from config import LOG_DIR, load_config
from selector import MessageSelector
from tts import Voice, VoiceError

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

    path = Path(sys.argv[1]) if len(sys.argv) > 1 else latest_log()
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 30

    entries = load_messages(path, limit)
    print(f"\nPustam {len(entries)} poruka iz {path.name}\n" + "=" * 60)

    if not config.anthropic_key:
        raise SystemExit(
            "ANTHROPIC_API_KEY nije postavljen u .env - replay bez njega nema sta da radi."
        )

    brain = Brain(api_key=config.anthropic_key)
    # Cooldown 0: u replay-u hocemo odgovor na svaku podobnu poruku.
    selector = MessageSelector(bot_name=config.streamer_name, cooldown_seconds=0.0)

    voice = None
    avatar = None
    if config.can_speak:
        voice = Voice(api_key=config.elevenlabs_key, voice_id=config.elevenlabs_voice_id)
        print("(glas ukljucen - ELEVENLABS_API_KEY je postavljen)")
    if config.can_animate:
        avatar = AvatarLink(host=config.vmc_host, port=config.vmc_port)
        print(f"(avatar ukljucen - VMC na {config.vmc_host}:{config.vmc_port})")
    print()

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
            if voice:
                try:
                    pcm = await voice.synthesize(reply)
                    if avatar:
                        await avatar.play_with_lipsync(pcm)
                    else:
                        await voice.play_pcm(pcm)
                except VoiceError as exc:
                    print(f"  [glas: {exc}]")

    print("=" * 60)
    print(brain.usage_summary())
    if voice:
        print(voice.usage_summary())
        await voice.aclose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nZaustavljeno.")
