"""Kako LUMI-in odgovor stize do gledalaca: kroz avatar ili kroz zvucnike."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

from tts import BYTES_PER_SECOND, VoiceError

if TYPE_CHECKING:
    from avatar import Avatar
    from tts import Voice

log = logging.getLogger(__name__)

# Simli kasni malo za zvukom - cekamo jos ovoliko posle kraja govora.
SPEECH_TAIL_SECONDS = 0.5


async def deliver(voice: Voice, avatar: Avatar | None, text: str) -> None:
    """Izgovara tekst i ceka da LUMI zavrsi, da sledeci odgovor ne krene preko."""
    try:
        pcm = await voice.synthesize(text)
    except VoiceError as exc:
        log.error("Glas: %s", exc)
        return

    if avatar is not None:
        if await avatar.send_audio(pcm):
            # Simli primi ceo zvuk odjednom, a izgovara ga u realnom vremenu.
            await asyncio.sleep(len(pcm) / BYTES_PER_SECOND + SPEECH_TAIL_SECONDS)
            return
        log.warning("Avatar nije spreman - glas ide kroz lokalne zvucnike.")

    await voice.play_pcm(pcm)
