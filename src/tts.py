"""Text-to-speech preko ElevenLabs API-ja.

Koristi Flash v2.5 model (~75ms sintetizacija) i sirov PCM izlaz umesto
mp3 - izbegava potrebu za mp3 dekoderom, direktno se pusta ili salje avataru.
"""

import asyncio
import logging

import httpx
import numpy as np
import sounddevice as sd

log = logging.getLogger(__name__)

API_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream"
MODEL_ID = "eleven_flash_v2_5"   # podrazumevani model; VOICE_MODEL u .env ga menja
# Simli avatar trazi PCM16, 16 kHz, mono - isti zvuk ide i u zvucnike i u avatar.
SAMPLE_RATE = 16000
BYTES_PER_SECOND = SAMPLE_RATE * 2  # PCM16 mono: 2 bajta po uzorku
OUTPUT_FORMAT = f"pcm_{SAMPLE_RATE}"
# Brzina govora (ElevenLabs dozvoljava 0.7-1.2); na probi 24.11. 1.0 i 0.9 brzo, 0.7 sporo, 0.8 taman.
DEFAULT_SPEED = 0.8
DEFAULT_STABILITY = 0.5


class VoiceError(Exception):
    pass


class Voice:
    def __init__(self, api_key: str, voice_id: str, speed: float = DEFAULT_SPEED, model: str = MODEL_ID,
                 stability: float = DEFAULT_STABILITY) -> None:
        self.api_key = api_key
        self.voice_id = voice_id
        self.speed = speed
        self.model = model
        self.stability = stability
        self.client = httpx.AsyncClient(timeout=20)
        self.characters_sent = 0
        self.calls = 0

    async def synthesize(self, text: str) -> bytes:
        """Vraca sirove PCM16 mono bajtove na SAMPLE_RATE."""
        try:
            resp = await self.client.post(
                API_URL.format(voice_id=self.voice_id),
                params={"output_format": OUTPUT_FORMAT},
                headers={
                    "xi-api-key": self.api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "text": text,
                    "model_id": self.model,
                    "voice_settings": {
                        "stability": self.stability,
                        "similarity_boost": 0.75,
                        "speed": self.speed,
                    },
                },
            )
        except httpx.ConnectError:
            raise VoiceError("Nema veze sa ElevenLabs API-jem.")
        except httpx.TimeoutException:
            raise VoiceError("ElevenLabs ne odgovara (timeout).")

        if resp.status_code == 401:
            raise VoiceError("ELEVENLABS_API_KEY nije ispravan.")
        if resp.status_code == 404:
            raise VoiceError(
                f"Voice ID '{self.voice_id}' ne postoji. Proveri ELEVENLABS_VOICE_ID."
            )
        if resp.status_code == 402:
            raise VoiceError("ElevenLabs kredit je potrosen.")
        if resp.status_code != 200:
            raise VoiceError(f"ElevenLabs greska {resp.status_code}: {resp.text[:200]}")

        self.calls += 1
        self.characters_sent += len(text)
        return resp.content

    async def play_pcm(self, pcm_bytes: bytes) -> None:
        """Pusta sirove PCM bajtove kroz difoltni audio izlaz. Ceka da se zavrsi."""
        audio = np.frombuffer(pcm_bytes, dtype=np.int16)
        if audio.size == 0:
            log.warning("Prazan audio - preskacem reprodukciju.")
            return

        def _play() -> None:
            sd.play(audio, samplerate=SAMPLE_RATE)
            sd.wait()

        # sounddevice je blokirajuci - ne sme da blokira event loop.
        await asyncio.to_thread(_play)

    async def speak(self, text: str) -> None:
        """Sintetizuje i pusta kroz zvucnike, bez avatara."""
        await self.play_pcm(await self.synthesize(text))

    async def aclose(self) -> None:
        await self.client.aclose()

    def usage_summary(self) -> str:
        # ElevenLabs Flash v2.5: $0.0484 po 1000 karaktera (avgust 2026 cenovnik).
        cost = self.characters_sent / 1000 * 0.0484
        return f"{self.calls} poziva, {self.characters_sent} karaktera, ~${cost:.4f}"
