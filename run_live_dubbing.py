"""Live desktop speech translation with streamed Cartesia audio playback.

Pipeline: desktop loopback -> Deepgram streaming ASR -> Groq/Google translation
-> Cartesia WebSocket TTS -> FFplay raw-PCM playback.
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
from audio.streaming_playback import FFplayStreamPlayer
from providers.asr.deepgram_stream import DeepgramStreamingASR, TranscriptEvent
from providers.tts.cartesia_stream import CartesiaStreamingTTS


async def captured_audio(source, duration: float, stop: asyncio.Event) -> AsyncIterator[np.ndarray]:
    started = time.monotonic()
    while not stop.is_set() and time.monotonic() - started < duration:
        yield await asyncio.to_thread(source.read)


def create_translator(target_language: str):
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
    raise ValueError(f"Unsupported TRANSLATION_PROVIDER={provider!r}")


async def run(args) -> int:
    load_dotenv()
    required = ("DEEPGRAM_API_KEY", "CARTESIA_API_KEY", "CARTESIA_VOICE_ID")
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        print("Missing .env values: " + ", ".join(missing))
        return 2

    try:
        translator = create_translator(args.target_language)
        tts = CartesiaStreamingTTS(
            os.environ["CARTESIA_API_KEY"],
            os.environ["CARTESIA_VOICE_ID"],
            model_id=os.getenv("CARTESIA_MODEL", "sonic-3.6"),
            language=args.target_language,
            sample_rate=args.output_sample_rate,
        )
    except (ValueError, ImportError) as exc:
        print(f"Configuration error: {exc}")
        return 2

    devices = list_loopback_devices()
    if not devices or not 0 <= args.device_index < len(devices):
        print("No matching loopback device. Run: python main.py list-devices")
        await translator.close()
        return 1

    device = devices[args.device_index]
    source = LinuxMonitorSource(device["id"], sample_rate=16000, channels=1, block_duration_ms=100)
    asr = DeepgramStreamingASR(
        os.environ["DEEPGRAM_API_KEY"], sample_rate=16000,
        endpointing_ms=args.endpointing_ms, language_hints=args.language_hint,
    )
    player = FFplayStreamPlayer(sample_rate=args.output_sample_rate)
    queue: asyncio.Queue[tuple[str, str | None, float] | None] = asyncio.Queue(maxsize=8)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:
            pass

    async def process_queue():
        while True:
            item = await queue.get()
            if item is None:
                queue.task_done()
                return
            text, source_lang, captured_at = item
            try:
                t0 = time.perf_counter()
                translated = await translator.translate(text, source_language=source_lang)
                translation_ms = round((time.perf_counter() - t0) * 1000)
                print(f"\nSOURCE ({source_lang or 'auto'}): {text}")
                print(f"TRANSLATED: {translated.translated_text}")
                print(f"Translation: {translation_ms} ms | cache: {'hit' if translated.cached else 'miss'}")
                tts_started = time.perf_counter()
                first_audio = True
                async for chunk in tts.stream(translated.translated_text, args.target_language):
                    if first_audio:
                        print(f"Cartesia first audio chunk: {round((time.perf_counter()-tts_started)*1000)} ms")
                        first_audio = False
                    await player.write(chunk)
                print(f"End-to-end after utterance finalized: {round((time.perf_counter()-captured_at)*1000)} ms")
                print("-" * 68)
            except Exception as exc:
                import traceback
                print(f"\nPIPELINE ERROR: {type(exc).__name__}: {exc!r}")
                traceback.print_exc()

                if player.process is not None:
                    print("FFplay return code:", player.process.returncode)
                    if player.process.stderr:
                        error_output = await player.process.stderr.read()
                        print("FFplay stderr:", error_output.decode(errors="replace"))
            finally:
                queue.task_done()

    worker = asyncio.create_task(process_queue())
    source_started = False
    print(f"Capturing {device['name']} | target={args.target_language}")
    print("Translated speech will play through the default output. Use headphones to avoid loopback feedback.")
    try:
        source.start()
        source_started = True
        async for event in asr.stream(captured_audio(source, args.duration, stop)):
            if not event.is_final:
                if event.text:
                    print(f"\rINTERIM: {event.text[:140]:<140}", end="", flush=True)
                continue
            utterance = asr.consume_utterance(event)
            if not utterance:
                continue
            lang = next(iter(event.languages), args.source_language)
            await queue.put((utterance, lang, time.perf_counter()))
        await queue.join()
    except KeyboardInterrupt:
        stop.set()
    except Exception as exc:
        print(f"Live dubbing failed: {exc}")
        return 1
    finally:
        if source_started:
            source.stop()
        if not worker.done():
            await queue.put(None)
            await worker
        await tts.close()
        await translator.close()
        await player.close()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Live desktop translated speech playback")
    parser.add_argument("--device-index", type=int, default=0)
    parser.add_argument("--duration", type=float, default=120)
    parser.add_argument("--endpointing-ms", type=int, default=400)
    parser.add_argument("--target-language", default=os.getenv("TARGET_LANGUAGE", "en"))
    parser.add_argument("--source-language", default=None)
    parser.add_argument("--language-hint", action="append", default=[])
    parser.add_argument("--output-sample-rate", type=int, default=24000)
    args = parser.parse_args()
    if args.duration <= 0 or args.endpointing_ms < 0:
        parser.error("duration must be positive and endpointing must be non-negative")
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
