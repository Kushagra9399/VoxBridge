"""Cartesia Sonic text-to-speech provider using the /tts/bytes REST API."""

from __future__ import annotations

import time

import httpx

from providers.tts.models import GeneratedSpeech


class CartesiaTTS:
    BASE_URL = "https://api.cartesia.ai"
    API_VERSION = "2026-08-14"

    def __init__(
        self,
        api_key: str,
        voice_id: str,
        model_id: str = "sonic-3.6",
        language: str = "en",
        sample_rate: int = 44100,
        bit_rate: int = 128000,
        timeout_seconds: float = 60.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not api_key.strip():
            raise ValueError("CARTESIA_API_KEY is required.")
        if not voice_id.strip():
            raise ValueError("CARTESIA_VOICE_ID is required.")
        if not model_id.strip():
            raise ValueError("CARTESIA_MODEL is required.")
        if not language.strip():
            raise ValueError("CARTESIA_LANGUAGE is required.")
        if sample_rate <= 0 or bit_rate <= 0:
            raise ValueError("Audio sample rate and bit rate must be positive.")

        self.voice_id = voice_id.strip()
        self.model_id = model_id.strip()
        self.language = language.strip()
        self.sample_rate = sample_rate
        self.bit_rate = bit_rate
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=self.BASE_URL,
            headers={
                "Authorization": f"Bearer {api_key.strip()}",
                "Cartesia-Version": self.API_VERSION,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg",
            },
            timeout=httpx.Timeout(timeout_seconds, connect=10.0),
        )

    async def synthesize(
        self,
        text: str,
        language_code: str | None = None,
    ) -> GeneratedSpeech:
        clean_text = text.strip()
        if not clean_text:
            raise ValueError("TTS text cannot be empty.")
        if len(clean_text) > 5000:
            raise ValueError("TTS text exceeds the 5000-character safety limit.")

        payload = {
            "model_id": self.model_id,
            "transcript": clean_text,
            "voice": {"id": self.voice_id},
            "output_format": {
                "container": "mp3",
                "sample_rate": self.sample_rate,
                "bit_rate": self.bit_rate,
            },
            "language": (language_code or self.language).strip(),
        }

        started = time.perf_counter()
        response = await self._client.post("/tts/bytes", json=payload)
        latency_ms = round((time.perf_counter() - started) * 1000)

        if response.is_error:
            detail = response.text[:1000]
            raise RuntimeError(
                f"Cartesia TTS HTTP {response.status_code}: {detail}"
            )
        if not response.content:
            raise RuntimeError("Cartesia returned an empty audio response.")

        return GeneratedSpeech(
            audio=response.content,
            content_type=response.headers.get("content-type", "audio/mpeg"),
            voice_id=self.voice_id,
            model_id=self.model_id,
            generation_latency_ms=latency_ms,
        )

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()
