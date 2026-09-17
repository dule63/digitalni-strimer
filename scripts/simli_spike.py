"""Proba avatara bez Twitch-a i bez Claude-a.

Otvara lokalnu avatar stranicu, ceka da je otvoris, pa LUMI izgovori
test recenicu. Posle toga cuti zadati broj sekundi i proverava da li Simli
sesija prezivi tisinu, pa izgovori jos jednu recenicu.

Pokretanje (iz foldera projekta):
    .venv\\Scripts\\python.exe scripts\\simli_spike.py
    .venv\\Scripts\\python.exe scripts\\simli_spike.py --idle 90 --debug

Trosi malo ElevenLabs karaktera i par minuta Simli sesije.
"""

import argparse
import asyncio
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from avatar import Avatar  # noqa: E402
from config import load_config  # noqa: E402
from speech import deliver  # noqa: E402
from tts import Voice  # noqa: E402

FIRST_LINE = "Hi chat! Okay, can you see me? Tell me my mouth is moving, I need the validation."
SECOND_LINE = "Still here. Did I survive the silence, or did I just freeze for a minute?"


async def main() -> None:
    parser = argparse.ArgumentParser(description="Proba Simli avatara")
    parser.add_argument("--idle", type=int, default=60, help="sekunde tisine izmedju recenica")
    parser.add_argument("--wait", type=int, default=180, help="koliko cekati da se stranica otvori")
    parser.add_argument("--debug", action="store_true", help="prikazi sve Simli dogadjaje")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s  %(message)s",
        datefmt="%H:%M:%S",
    )
    for noisy in ("httpx", "httpcore", "websockets"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    config = load_config()
    if not config.can_animate:
        raise SystemExit(
            "Fale podesavanja u .env: ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID, "
            "SIMLI_API_KEY i SIMLI_FACE_ID."
        )

    voice = Voice(api_key=config.elevenlabs_key, voice_id=config.elevenlabs_voice_id)
    avatar = Avatar(config)
    avatar.start()

    print(f"\nOtvori u Chrome-u:  {avatar.url}?debug")
    print(f"Cekam da stranica udje u sobu (najvise {args.wait} s)...\n")

    try:
        if not await avatar.wait_until_ready(args.wait):
            print("\nStranica nije usla u sobu. Pogledaj poruke iznad - tu pise zasto.")
            return

        # Kratka pauza da video krene pre prve recenice.
        await asyncio.sleep(2)
        print("\n>> Prva recenica")
        await deliver(voice, avatar, FIRST_LINE)

        print(f"\n>> Tisina {args.idle} s - gledaj da li lice ostaje na stranici")
        started = time.monotonic()
        while time.monotonic() - started < args.idle:
            await asyncio.sleep(10)
            state = "otvorena" if avatar.session.connected else "ZATVORENA"
            print(f"   {time.monotonic() - started:4.0f} s - Simli sesija {state}")

        if not avatar.room_joined.is_set():
            print("   Stranica vise nije u sobi - cekam novu sesiju...")
            await avatar.wait_until_ready(60)

        print("\n>> Druga recenica")
        await deliver(voice, avatar, SECOND_LINE)
        await asyncio.sleep(2)
    finally:
        print("\n" + "=" * 60)
        print("Glas:  ", voice.usage_summary())
        print("Avatar:", avatar.usage_summary())
        print("\nUporedi 'min otvoreno' sa minutima skinutim u Simli dashboard-u.")
        await avatar.stop()
        await voice.aclose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nZaustavljeno.")
