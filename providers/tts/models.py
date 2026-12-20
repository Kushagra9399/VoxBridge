"""Shared result types for text-to-speech providers."""

from dataclasses import dataclass


@dataclass(frozen=True)
class GeneratedSpeech:
    audio: bytes
    content_type: str
    voice_id: str
    model_id: str
    generation_latency_ms: int
