"""Live desktop speech recognition followed by configurable text translation.

Default provider: Groq. Set TRANSLATION_PROVIDER=google to use Google Cloud
Translation instead. TTS and translated audio playback are a later phase.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import signal
import time
from collections.abc import AsyncIterator

import numpy as np
from dotenv import load_dotenv

from audio.linux_capture import LinuxMonitorSource, list_loopback_devices
from providers.asr.deepgram_stream import DeepgramStreamingASR, TranscriptEvent


async def captured_audio(
    source: LinuxMonitorSource,
    duration: float,
    stop_event: asyncio.Event,
) -> AsyncIterator[np.ndarray]:
    started = time.monotonic()
    while not stop_event.is_set() and time.monotonic() - started < duration:
        block = await asyncio.to_thread(source.read)
        yield block


def create_translator(target_language: str):
    """Create the selected translation backend from environment configuration."""
    provider = os.getenv("TRANSLATION_PROVIDER", "groq").strip().lower()

    if provider == "groq":
        from providers.translation.groq import GroqTranslator

        return GroqTranslator(
            api_key=os.getenv("GROQ_API_KEY", ""),
            model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
            target_language=target_language,
        )
    if provider in {"google", "google_cloud", "google-cloud"}:
        from providers.translation.google_cloud import GoogleCloudTranslator

        return GoogleCloudTranslator(
            api_key=os.getenv("GOOGLE_TRANSLATE_API_KEY", ""),
            target_language=target_language,
        )
    raise ValueError(
        f"Unsupported TRANSLATION_PROVIDER={provider!r}. Choose 'groq' or 'google'."
    )


async def run(args) -> int:
    load_dotenv()
    deepgram_key = os.getenv("DEEPGRAM_API_KEY")
    if not deepgram_key:
        print("Missing DEEPGRAM_API_KEY. Add it to your local .env file.")
        return 2

    try:
        translator = create_translator(args.target_language)
    except (ValueError, ImportError) as exc:
        print(f"Translation configuration error: {exc}")
        return 2

    provider_name = os.getenv("TRANSLATION_PROVIDER", "groq").strip().lower()
    model_name = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    devices = list_loopback_devices()
    if not devices:
        print("No desktop monitor sources found. Run: python main.py list-devices")
        await translator.close()
        return 1
    if not 0 <= args.device_index < len(devices):
        print(f"Invalid device index. Choose 0..{len(devices) - 1}")
        await translator.close()
        return 1

    device = devices[args.device_index]
    sample_rate = 16000
    source = LinuxMonitorSource(
        device_id=device["id"],
        sample_rate=sample_rate,
        channels=1,
        block_duration_ms=100,
    )
    asr = DeepgramStreamingASR(
        api_key=deepgram_key,
        sample_rate=sample_rate,
        endpointing_ms=args.endpointing_ms,
        language_hints=args.language_hint,
    )
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    def request_stop() -> None:
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, request_stop)
        except NotImplementedError:
            pass

    source_started = False
    print(f"Capturing: {device['name']}")
    print(f"Translation provider: {provider_name}")
    if provider_name == "groq":
        print(f"Groq model: {model_name}")
    print(f"Target language: {args.target_language}")
    print("Finalized speech is translated to text; no translated audio is generated yet.")
    try:
        source.start()
        source_started = True
        async for event in asr.stream(captured_audio(source, args.duration, stop_event)):
            display_interim(event)
            if not event.is_final:
                continue

            utterance = asr.consume_utterance(event)
            if not utterance:
                continue

            print(f"\nSOURCE ({', '.join(event.languages) or 'language auto-detected'}):")
            print(utterance)
            try:
                result = await translator.translate(
                    utterance,
                    source_language=args.source_language,
                )
            except Exception as exc:
                print(f"TRANSLATION ERROR: {exc}")
                continue

            detected = result.detected_source_language or args.source_language or "not reported"
            print(f"\nTRANSLATED ({args.target_language}; detected source: {detected}):")
            print(result.translated_text)
            print(f"Translation cache: {'hit' if result.cached else 'miss'}")
            print("-" * 72)
    except KeyboardInterrupt:
        stop_event.set()
    except Exception as exc:
        print(f"\nLive translation session failed: {exc}")
        return 1
    finally:
        if source_started:
            source.stop()
        await translator.close()

    print("\nLive translation session ended.")
    return 0


def display_interim(event: TranscriptEvent) -> None:
    if not event.is_final and event.text:
        print(f"\rINTERIM: {event.text[:160]:<160}", end="", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Live desktop speech recognition and configurable text translation"
    )
    parser.add_argument("--device-index", type=int, default=0)
    parser.add_argument("--duration", type=float, default=60.0)
    parser.add_argument("--endpointing-ms", type=int, default=400)
    parser.add_argument("--target-language", default=os.getenv("TARGET_LANGUAGE", "en"))
    parser.add_argument(
        "--source-language",
        default=None,
        help="Optional source language code (e.g. hi). Omit for provider detection.",
    )
    parser.add_argument(
        "--language-hint",
        action="append",
        default=[],
        help="Optional Deepgram language hint; repeat for multiple (e.g. hi, en)",
    )
    args = parser.parse_args()
    if args.duration <= 0:
        parser.error("--duration must be positive")
    if args.endpointing_ms < 0:
        parser.error("--endpointing-ms cannot be negative")
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
