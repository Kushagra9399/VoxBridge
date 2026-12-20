"""ElevenLabs text-to-speech provider.

Uses the synchronous convert endpoint for the first integration milestone.
Streaming playback and speaker-specific voice resolution are separate phases.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class GeneratedSpeech:
    audio: bytes
    content_type: str
    voice_id: str
    model_id: str
    generation_latency_ms: int


class ElevenLabsTTS:
    BASE_URL = "https://api.elevenlabs.io/v1"

    def __init__(
        self,
        api_key: str,
        voice_id: str,
        model_id: str = "eleven_flash_v2_5",
        output_format: str = "mp3_44100_128",
        timeout_seconds: float = 45.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not api_key.strip():
            raise ValueError("ELEVENLABS_API_KEY is required.")
        if not voice_id.strip():
            raise ValueError("ELEVENLABS_VOICE_ID is required.")
        self.voice_id = voice_id.strip()
        self.model_id = model_id.strip()
        self.output_format = output_format.strip()
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=self.BASE_URL,
            headers={
                "xi-api-key": api_key,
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

        payload: dict[str, object] = {
            "text": clean_text,
            "model_id": self.model_id,
        }
        if language_code and self.model_id != "eleven_multilingual_v2":
            payload["language_code"] = language_code

        started = time.perf_counter()
        response = await self._client.post(
            f"/text-to-speech/{self.voice_id}",
            params={"output_format": self.output_format},
            json=payload,
        )
        latency_ms = round((time.perf_counter() - started) * 1000)

        if response.is_error:
            detail = response.text[:1000]
            raise RuntimeError(
                f"ElevenLabs TTS HTTP {response.status_code}: {detail}"
            )
        if not response.content:
            raise RuntimeError("ElevenLabs returned an empty audio response.")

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
