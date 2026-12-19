"""Deepgram Nova-3 multilingual live transcription over WebSockets.

Audio input is mono, signed 16-bit little-endian PCM at the configured rate.
The provider exposes finalized transcript chunks and complete utterances.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any, AsyncIterator
from urllib.parse import urlencode

import numpy as np
import websockets


@dataclass(frozen=True)
class TranscriptEvent:
    text: str
    is_final: bool
    speech_final: bool
    start_seconds: float
    duration_seconds: float
    confidence: float | None = None
    languages: tuple[str, ...] = field(default_factory=tuple)
    words: tuple[dict[str, Any], ...] = field(default_factory=tuple)


def float_audio_to_pcm16(audio: np.ndarray) -> bytes:
    """Convert SoundCard float audio to mono PCM16 little-endian bytes."""
    samples = np.asarray(audio)
    if samples.ndim == 2:
        samples = samples.astype(np.float32).mean(axis=1)
    elif samples.ndim != 1:
        raise ValueError("Audio must have shape (frames,) or (frames, channels)")

    if np.issubdtype(samples.dtype, np.floating):
        samples = np.nan_to_num(samples, nan=0.0, posinf=1.0, neginf=-1.0)
        samples = np.clip(samples, -1.0, 1.0)
        pcm = (samples * 32767.0).astype("<i2")
    else:
        pcm = np.clip(samples, -32768, 32767).astype("<i2")
    return pcm.tobytes()


def parse_result(message: dict[str, Any]) -> TranscriptEvent | None:
    """Normalize a Deepgram Results payload; ignore metadata/control events."""
    if message.get("type") not in (None, "Results"):
        return None

    channels = message.get("channel", {}).get("alternatives", [])
    if not channels:
        return None

    alternative = channels[0]
    text = str(alternative.get("transcript", "")).strip()
    if not text:
        return None

    languages = alternative.get("languages") or []
    if not languages:
        languages = sorted({
            word.get("language")
            for word in alternative.get("words", [])
            if word.get("language")
        })

    confidence = alternative.get("confidence")
    return TranscriptEvent(
        text=text,
        is_final=bool(message.get("is_final", False)),
        speech_final=bool(message.get("speech_final", False)),
        start_seconds=float(message.get("start", 0.0)),
        duration_seconds=float(message.get("duration", 0.0)),
        confidence=float(confidence) if confidence is not None else None,
        languages=tuple(languages),
        words=tuple(alternative.get("words", [])),
    )


class DeepgramStreamingASR:
    """One persistent Nova-3 multilingual WebSocket transcription session."""

    def __init__(
        self,
        api_key: str,
        sample_rate: int = 16000,
        endpointing_ms: int = 400,
        language_hints: list[str] | None = None,
    ):
        if not api_key:
            raise ValueError("Deepgram API key is required")
        if sample_rate not in (8000, 16000, 32000, 48000):
            raise ValueError("Unsupported linear16 sample rate")
        if endpointing_ms < 0:
            raise ValueError("endpointing_ms cannot be negative")

        self.api_key = api_key
        self.sample_rate = sample_rate
        self.endpointing_ms = endpointing_ms
        self.language_hints = language_hints or []
        self._utterance_parts: list[str] = []

    def _url(self) -> str:
        params: list[tuple[str, str]] = [
            ("model", "nova-3"),
            ("language", "multi"),
            ("encoding", "linear16"),
            ("sample_rate", str(self.sample_rate)),
            ("channels", "1"),
            ("interim_results", "true"),
            ("endpointing", str(self.endpointing_ms)),
            ("punctuate", "true"),
            ("smart_format", "true"),
            ("utterances", "true"),
        ]
        params.extend(("language_hint", hint) for hint in self.language_hints)
        return "wss://api.deepgram.com/v1/listen?" + urlencode(params)

    async def stream(
        self,
        audio_blocks: AsyncIterator[np.ndarray],
    ) -> AsyncIterator[TranscriptEvent]:
        """Send audio blocks and yield interim/final transcript events.

        The caller owns capture. Audio is sent as it arrives; no VAD gating is
        used here because dropping non-speech blocks can damage ASR context.
        """
        async with websockets.connect(
            self._url(),
            extra_headers={"Authorization": f"Token {self.api_key}"},
            ping_interval=20,
            ping_timeout=20,
            max_size=4 * 1024 * 1024,
        ) as socket:
            async def send_audio():
                async for block in audio_blocks:
                    payload = float_audio_to_pcm16(block)
                    if payload:
                        await socket.send(payload)
                await socket.send(json.dumps({"type": "Finalize"}))
                await socket.send(json.dumps({"type": "CloseStream"}))

            sender = asyncio.create_task(send_audio())
            try:
                async for raw_message in socket:
                    if isinstance(raw_message, bytes):
                        continue
                    message = json.loads(raw_message)
                    event = parse_result(message)
                    if event is not None:
                        yield event
                    if message.get("type") == "Metadata":
                        request_id = message.get("request_id")
                        if request_id:
                            print(f"Deepgram request ID: {request_id}")
                    if message.get("type") == "Error":
                        raise RuntimeError(f"Deepgram error: {message}")
                    if message.get("type") == "CloseStream":
                        break
                await sender
            finally:
                if not sender.done():
                    sender.cancel()
                    try:
                        await sender
                    except asyncio.CancelledError:
                        pass

    def consume_utterance(self, event: TranscriptEvent) -> str | None:
        """Accumulate finalized chunks until Deepgram marks speech_final."""
        if event.is_final and event.text:
            self._utterance_parts.append(event.text)

        if event.speech_final and self._utterance_parts:
            utterance = " ".join(self._utterance_parts).strip()
            self._utterance_parts.clear()
            return utterance
        return None
