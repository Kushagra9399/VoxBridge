"""Text-to-speech provider integrations."""

from providers.tts.elevenlabs import ElevenLabsTTS, GeneratedSpeech

__all__ = ["ElevenLabsTTS", "GeneratedSpeech"]
