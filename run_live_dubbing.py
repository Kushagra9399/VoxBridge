"""Live desktop phrase-level speech translation with streamed playback.

Pipeline: Linux loopback -> Deepgram streaming ASR -> finalized phrase assembly
-> Groq/Google translation -> Cartesia WebSocket TTS -> FFplay raw PCM.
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
from providers.asr.deepgram_stream import DeepgramStreamingASR
from providers.asr.phrase_assembler import FinalizedPhrase, PhraseAssembler
from providers.tts.cartesia_stream import CartesiaStreamingTTS


async def captured_audio(
    source, duration: float, stop: asyncio.Event
) -> AsyncIterator[np.ndarray]:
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
    source = LinuxMonitorSource(
        device["id"], sample_rate=16000, channels=1, block_duration_ms=100
    )
    asr = DeepgramStreamingASR(
        os.environ["DEEPGRAM_API_KEY"],
        sample_rate=16000,
        endpointing_ms=args.endpointing_ms,
        language_hints=args.language_hint,
    )
    player = FFplayStreamPlayer(sample_rate=args.output_sample_rate)
    assembler = PhraseAssembler(
        max_words=args.phrase_max_words,
        max_chars=args.phrase_max_chars,
    )
    queue: asyncio.Queue[tuple[FinalizedPhrase, float, float] | None] = (
        asyncio.Queue(maxsize=args.queue_size)
    )
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:
            pass

    async def enqueue_phrases(phrases: list[FinalizedPhrase], stream_started: float):
        for phrase in phrases:
            source_started_at = stream_started + phrase.start_seconds
            await queue.put((phrase, source_started_at, time.perf_counter()))

    async def process_queue():
        while True:
            item = await queue.get()
            if item is None:
                queue.task_done()
                return

            phrase, source_started_at, enqueued_at = item
            try:
                worker_started_at = time.perf_counter()
                queue_wait_ms = round((worker_started_at - enqueued_at) * 1000)
                asr_finalization_ms = round(
                    (phrase.finalized_at - source_started_at) * 1000
                )

                translation_started = time.perf_counter()
                source_language = phrase.source_language or args.source_language
                translated = await translator.translate(
                    phrase.text, source_language=source_language
                )
                translation_ms = round(
                    (time.perf_counter() - translation_started) * 1000
                )

                print(f"\nSOURCE ({source_language or 'auto'}): {phrase.text}")
                print(f"TRANSLATED: {translated.translated_text}")
                print(
                    f"ASR phrase finalization: {asr_finalization_ms} ms "
                    "from phrase audio start"
                )
                print(
                    f"Queue wait: {queue_wait_ms} ms | "
                    f"translation: {translation_ms} ms | "
                    f"cache: {'hit' if translated.cached else 'miss'}"
                )

                tts_started = time.perf_counter()
                first_chunk_ms: int | None = None
                first_submit_ms: int | None = None
                chunks_written = 0
                async for chunk in tts.stream(
                    translated.translated_text, args.target_language
                ):
                    if not chunk:
                        continue
                    if first_chunk_ms is None:
                        first_chunk_ms = round(
                            (time.perf_counter() - tts_started) * 1000
                        )
                    await player.write(chunk)
                    chunks_written += 1
                    if first_submit_ms is None:
                        first_submit_ms = round(
                            (time.perf_counter() - tts_started) * 1000
                        )

                tts_and_write_ms = round(
                    (time.perf_counter() - tts_started) * 1000
                )
                if first_chunk_ms is None:
                    print("Cartesia returned no audio chunks for this phrase.")
                else:
                    print(
                        f"Cartesia first chunk: {first_chunk_ms} ms | "
                        f"first chunk submitted to FFplay: {first_submit_ms} ms"
                    )
                    print(
                        f"First audio submitted: "
                        f"{round((time.perf_counter() - source_started_at) * 1000)} ms "
                        f"from phrase audio start "
                        f"({round((time.perf_counter() - phrase.finalized_at) * 1000)} ms "
                        "after ASR finalization)"
                    )
                print(
                    f"TTS stream + pipe writes: {tts_and_write_ms} ms | "
                    f"chunks: {chunks_written}"
                )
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
    stream_started = 0.0
    print(f"Capturing {device['name']} | target={args.target_language}")
    print(
        "Phrase mode: finalized ASR text is split at sentence punctuation or "
        f"{args.phrase_max_words} words/{args.phrase_max_chars} characters."
    )
    print(
        "Translated speech plays through the default output. Use headphones "
        "to avoid loopback feedback."
    )
    try:
        source.start()
        source_started = True
        stream_started = time.perf_counter()

        async for event in asr.stream(captured_audio(source, args.duration, stop)):
            if not event.is_final:
                if event.text:
                    print(f"\rINTERIM: {event.text[:140]:<140}", end="", flush=True)
                continue

            phrases = assembler.add(event, finalized_at=time.perf_counter())
            if phrases:
                await enqueue_phrases(phrases, stream_started)

        await enqueue_phrases(assembler.flush(), stream_started)
        await queue.join()
    except KeyboardInterrupt:
        stop.set()
        if stream_started:
            await enqueue_phrases(assembler.flush(), stream_started)
        await queue.join()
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
    parser = argparse.ArgumentParser(
        description="Live desktop phrase-level translated speech playback"
    )
    parser.add_argument("--device-index", type=int, default=0)
    parser.add_argument("--duration", type=float, default=120)
    parser.add_argument("--endpointing-ms", type=int, default=400)
    parser.add_argument("--target-language", default=os.getenv("TARGET_LANGUAGE", "en"))
    parser.add_argument("--source-language", default=None)
    parser.add_argument("--language-hint", action="append", default=[])
    parser.add_argument("--output-sample-rate", type=int, default=24000)
    parser.add_argument("--phrase-max-words", type=int, default=24)
    parser.add_argument("--phrase-max-chars", type=int, default=180)
    parser.add_argument("--queue-size", type=int, default=8)
    args = parser.parse_args()
    if (
        args.duration <= 0
        or args.endpointing_ms < 0
        or args.phrase_max_words < 1
        or args.phrase_max_chars < 1
        or args.queue_size < 1
    ):
        parser.error(
            "duration must be positive; endpointing non-negative; "
            "phrase limits and queue size must be positive"
        )
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
