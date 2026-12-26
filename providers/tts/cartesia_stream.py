"""Low-latency Cartesia WebSocket TTS streaming client.

Uses raw PCM chunks so the playback process can start before a full MP3 is
downloaded or decoded. One context is created per finalized translated phrase.
"""
from __future__ import annotations

import asyncio
import base64
import json
import time
import uuid
from collections.abc import AsyncIterator
from urllib.parse import urlencode

import websockets


class CartesiaStreamingTTS:
    BASE_URL = "wss://api.cartesia.ai/tts/websocket"
    API_VERSION = "2026-08-14"

    def __init__(
        self,
        api_key: str,
        voice_id: str,
        model_id: str = "sonic-3.6",
        language: str = "en",
        sample_rate: int = 24000,
    ) -> None:
        if not api_key.strip():
            raise ValueError("CARTESIA_API_KEY is required")
        if not voice_id.strip():
            raise ValueError("CARTESIA_VOICE_ID is required")
        self.api_key = api_key.strip()
        self.voice_id = voice_id.strip()
        self.model_id = model_id
        self.language = language
        self.sample_rate = sample_rate
        self._socket = None

    async def connect(self) -> None:
        if self._socket is not None:
            return
        url = self.BASE_URL + "?" + urlencode({"cartesia_version": self.API_VERSION})
        self._socket = await websockets.connect(
            url,
            extra_headers={"X-API-Key": self.api_key},
            ping_interval=20,
            ping_timeout=20,
            max_size=8 * 1024 * 1024,
        )

    async def stream(self, text: str, language: str | None = None) -> AsyncIterator[bytes]:
        clean = text.strip()
        if not clean:
            raise ValueError("TTS text cannot be empty")
        if len(clean) > 5000:
            raise ValueError("TTS text exceeds the 5000-character safety limit")
        await self.connect()
        context_id = str(uuid.uuid4())
        request = {
            "model_id": self.model_id,
            "transcript": clean,
            "voice": {"mode": "id", "id": self.voice_id},
            "language": language or self.language,
            "context_id": context_id,
            "output_format": {
                "container": "raw",
                "encoding": "pcm_s16le",
                "sample_rate": self.sample_rate,
            },
            "continue": False,
        }
        started = time.perf_counter()
        await self._socket.send(json.dumps(request))
        first_chunk_ms = None
        try:
            async for raw in self._socket:
                if isinstance(raw, bytes):
                    continue
                event = json.loads(raw)
                if event.get("context_id") not in (None, context_id):
                    continue
                if event.get("type") == "chunk" and event.get("data"):
                    if first_chunk_ms is None:
                        first_chunk_ms = round((time.perf_counter() - started) * 1000)
                    yield base64.b64decode(event["data"])
                elif event.get("type") == "error":
                    raise RuntimeError(f"Cartesia WebSocket TTS error: {event}")
                elif event.get("type") == "done" or event.get("done") is True:
                    break
        except Exception:
            await self.close()
            raise

    async def close(self) -> None:
        socket, self._socket = self._socket, None
        if socket is not None:
            await socket.close()
