"""Upravlja VSeeFace avatarom preko VMC protokola (OSC/UDP) dok LUMI prica.

VSeeFace ume da prima pokrete lica od spoljnog programa umesto (ili pored)
webcam trackinga - to se zove "VMC receiver" i ukljucuje se u njegovim
podesavanjima. Mi mu saljemo samo otvorenost usta, izracunatu iz jacine
audio signala u realnom vremenu dok se on pusta - isti princip kao
"Simple Lip Sync" u VTube Studio, samo drugaciji protokol.

Wire format (VMC Protocol spec, protocol.vmc.info):
    /VMC/Ext/Blend/Val   (string ime, float vrednost)
    /VMC/Ext/Blend/Apply (bez argumenata - primeni sve poslato od poslednjeg Apply-a)
"""

import asyncio
import logging

import numpy as np
import sounddevice as sd
from pythonosc.udp_client import SimpleUDPClient

from tts import SAMPLE_RATE

log = logging.getLogger(__name__)

BLOCK_SIZE = 1024  # ~43ms po bloku na 24kHz - dovoljno gusto za glatka usta
MOUTH_VISEME = "A"  # VRM0 viseme za otvorena usta; VRM1 ekvivalent je "aa"

# Kalibracija: RMS vrednost PCM16 uzorka koja odgovara potpuno otvorenim
# ustima. Nema univerzalnu "tacnu" vrednost - zavisi od glasnoce TTS glasa.
# Ako usta deluju premalo otvorena, smanji broj; ako trepere prejako, povecaj.
AMPLITUDE_SCALE = 4000.0


class AvatarLink:
    def __init__(self, host: str, port: int) -> None:
        self.client = SimpleUDPClient(host, port)

    def _send_mouth(self, value: float) -> None:
        self.client.send_message("/VMC/Ext/Blend/Val", [MOUTH_VISEME, float(value)])
        self.client.send_message("/VMC/Ext/Blend/Apply", [])

    async def play_with_lipsync(self, pcm_bytes: bytes) -> None:
        """Pusta audio i istovremeno salje otvorenost usta, sinhronizovano
        sa PortAudio taktom - ne sa asyncio.sleep aproksimacijom."""
        audio = np.frombuffer(pcm_bytes, dtype=np.int16)
        if audio.size == 0:
            log.warning("Prazan audio - preskacem lip-sync.")
            return

        position = 0

        def callback(outdata, frames, time_info, status):
            nonlocal position
            if status:
                log.debug("Audio status: %s", status)

            chunk = audio[position:position + frames]
            position += frames

            if chunk.size < frames:
                padded = np.zeros(frames, dtype=np.int16)
                padded[: chunk.size] = chunk
                chunk = padded

            outdata[:, 0] = chunk

            rms = float(np.sqrt(np.mean(chunk.astype(np.float64) ** 2)))
            self._send_mouth(min(rms / AMPLITUDE_SCALE, 1.0))

            if position >= audio.size:
                raise sd.CallbackStop

        def _run() -> None:
            with sd.OutputStream(
                samplerate=SAMPLE_RATE,
                channels=1,
                dtype="int16",
                blocksize=BLOCK_SIZE,
                callback=callback,
            ) as stream:
                while stream.active:
                    sd.sleep(20)

        try:
            await asyncio.to_thread(_run)
        finally:
            self._send_mouth(0.0)  # zatvori usta na kraju, ne ostavljaj otvorena
