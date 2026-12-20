"""Live Hindi/English desktop transcription followed by text translation.

Set DEEPGRAM_API_KEY and GOOGLE_TRANSLATE_API_KEY in .env, then run:
    python run_live_translation.py --device-index 0 --duration 60

This prints translated text only. TTS and translated audio playback are a later phase.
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
from providers.translation.google_cloud import GoogleCloudTranslator


async def captured_audio(
    source: LinuxMonitorSource,
    duration: float,
    stop_event: asyncio.Event,
) -> AsyncIterator[np.ndarray]:
    started = time.monotonic()
    while not stop_event.is_set() and time.monotonic() - started < duration:
        block = await asyncio.to_thread(source.read)
        yield block


async def run(args) -> int:
    load_dotenv()
    deepgram_key = os.getenv("DEEPGRAM_API_KEY")
    google_key = os.getenv("GOOGLE_TRANSLATE_API_KEY")
    missing = [
        name for name, value in (
            ("DEEPGRAM_API_KEY", deepgram_key),
            ("GOOGLE_TRANSLATE_API_KEY", google_key),
        ) if not value
    ]
    if missing:
        print("Missing environment variable(s): " + ", ".join(missing))
        print("Add them to your local .env file. Never commit .env.")
        return 2

    devices = list_loopback_devices()
    if not devices:
        print("No desktop monitor sources found. Run: python main.py list-devices")
        return 1
    if not 0 <= args.device_index < len(devices):
        print(f"Invalid device index. Choose 0..{len(devices) - 1}")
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
    translator = GoogleCloudTranslator(
        api_key=google_key,
        target_language=args.target_language,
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
    print("Streaming speech to Deepgram; finalized utterances go to Google Translate.")
    print(f"Target language: {args.target_language}")
    print("This stage prints translated text; it does not generate or play translated audio.")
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

            print(f"\nHINDI / SOURCE ({', '.join(event.languages) or 'language auto-detected'}):")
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
            print(f"\nENGLISH / TRANSLATED (detected source: {detected}):")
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
        description="Live desktop speech recognition and text translation"
    )
    parser.add_argument("--device-index", type=int, default=0)
    parser.add_argument("--duration", type=float, default=60.0)
    parser.add_argument("--endpointing-ms", type=int, default=400)
    parser.add_argument("--target-language", default="en")
    parser.add_argument(
        "--source-language",
        default=None,
        help="Optional source language code (e.g. hi). Omit to let Google detect it.",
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
