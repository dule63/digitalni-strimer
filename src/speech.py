"""Kako LUMI-in odgovor stize do gledalaca: kroz avatar ili kroz zvucnike."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import TYPE_CHECKING

from tts import BYTES_PER_SECOND, VoiceError

if TYPE_CHECKING:
    from avatar import Avatar
    from tts import Voice

log = logging.getLogger(__name__)

# Simli kasni malo za zvukom - cekamo jos ovoliko posle kraja govora.
SPEECH_TAIL_SECONDS = 0.5


async def deliver(
    voice: Voice, avatar: Avatar | None, text: str, since: float | None = None
) -> None:
    """Izgovara tekst i ceka da LUMI zavrsi, da sledeci odgovor ne krene preko.

    since: time.monotonic() kad je stigla poruka - tada se loguje koliko je
    proslo do pocetka govora.
    """
    try:
        pcm = await voice.synthesize(text)
    except VoiceError as exc:
        log.error("Glas: %s", exc)
        return

    if avatar is not None:
        if await avatar.send_audio(pcm):
            _log_latency(since)
            # Simli primi ceo zvuk odjednom, a izgovara ga u realnom vremenu.
            await asyncio.sleep(len(pcm) / BYTES_PER_SECOND + SPEECH_TAIL_SECONDS)
            return
        log.warning("Avatar nije spreman - glas ide kroz lokalne zvucnike.")

    _log_latency(since)
    await voice.play_pcm(pcm)


def _log_latency(since: float | None) -> None:
    if since is not None:
        log.info("LUMI krece da prica %.1f s posle poruke.", time.monotonic() - since)
