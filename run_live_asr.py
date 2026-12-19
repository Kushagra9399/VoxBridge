"""Run live desktop audio transcription with Deepgram Nova-3 multilingual.

Set DEEPGRAM_API_KEY in .env, then:
    python run_live_asr.py --device-index 0 --duration 60

Audio is streamed continuously; local VAD is not used to gate ASR audio.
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
        # SoundCard's blocking read runs off the asyncio event loop.
        block = await asyncio.to_thread(source.read)
        yield block


async def run(args) -> int:
    load_dotenv()
    api_key = os.getenv("DEEPGRAM_API_KEY")
    if not api_key:
        print("Missing DEEPGRAM_API_KEY. Add it to your local .env file.")
        return 2

    devices = list_loopback_devices()
    if not devices:
        print("No desktop monitor sources found. Run: python main.py list-devices")
        return 1
    if not 0 <= args.device_index < len(devices):
        print(f"Invalid device index. Choose 0..{len(devices) - 1}")
        return 1

    device = devices[args.device_index]
    # 16 kHz mono PCM16 is compact and supported by WebRTC VAD and Deepgram.
    sample_rate = 16000
    source = LinuxMonitorSource(
        device_id=device["id"],
        sample_rate=sample_rate,
        channels=1,
        block_duration_ms=100,
    )
    provider = DeepgramStreamingASR(
        api_key=api_key,
        sample_rate=sample_rate,
        endpointing_ms=args.endpointing_ms,
        language_hints=args.language_hint,
    )
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    def request_stop():
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, request_stop)
        except NotImplementedError:
            pass

    source.start()
    print(f"Capturing: {device['name']}")
    print("Streaming to Deepgram Nova-3 multilingual. Press Ctrl+C to stop.")
    print("Interim text is provisional; FINAL UTTERANCE lines are finalized.")

    try:
        async for event in provider.stream(
            captured_audio(source, args.duration, stop_event)
        ):
            display_event(event, provider)
    except KeyboardInterrupt:
        stop_event.set()
    except Exception as exc:
        print(f"\nASR session failed: {exc}")
        return 1
    finally:
        source.stop()

    print("\nASR session ended.")
    return 0


def display_event(event: TranscriptEvent, provider: DeepgramStreamingASR) -> None:
    if not event.is_final:
        print(f"\rINTERIM: {event.text[:180]:<180}", end="", flush=True)
        return

    print(f"\nFINAL CHUNK: {event.text}")
    if event.languages:
        print(f"  Language(s): {', '.join(event.languages)}")
    if event.confidence is not None:
        print(f"  Confidence: {event.confidence:.3f}")
    print(
        f"  Audio offset: {event.start_seconds:.2f}s "
        f"(duration {event.duration_seconds:.2f}s)"
    )

    utterance = provider.consume_utterance(event)
    if utterance:
        print(f"\nFINAL UTTERANCE: {utterance}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="VoxBridge live Deepgram ASR test")
    parser.add_argument("--device-index", type=int, default=0)
    parser.add_argument("--duration", type=float, default=60.0)
    parser.add_argument("--endpointing-ms", type=int, default=400)
    parser.add_argument(
        "--language-hint",
        action="append",
        default=[],
        help="Optional Nova-3 language hint; repeat for multiple languages (e.g. hi, en)",
    )
    args = parser.parse_args()
    if args.duration <= 0:
        parser.error("--duration must be positive")
    if args.endpointing_ms < 0:
        parser.error("--endpointing-ms cannot be negative")
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
