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
# Avatar se obnavlja (nova Simli sesija): ovoliko se ceka lice pre zvucnika.
AVATAR_RETRY_SECONDS = 8.0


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
        sent = await avatar.send_audio(pcm)
        # Ceka se samo dok se sesija obnavlja; ugasen Simli (los kljuc) ide odmah na zvucnike (zavrsni pregled).
        if not sent and getattr(avatar, "renewing", False):
            # Strim 3.12.: oprostaj je stigao bas dok se Simli sesija obnavljala - lice se vrati za par sekundi.
            if await avatar.wait_until_ready(AVATAR_RETRY_SECONDS):
                sent = await avatar.send_audio(pcm)
        if sent:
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
