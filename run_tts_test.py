"""Generate an MP3 from text using the configured ElevenLabs voice."""

from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv

from providers.tts.elevenlabs import ElevenLabsTTS


async def run(args: argparse.Namespace) -> int:
    load_dotenv()
    try:
        tts = ElevenLabsTTS(
            api_key=os.getenv("ELEVENLABS_API_KEY", ""),
            voice_id=os.getenv("ELEVENLABS_VOICE_ID", ""),
            model_id=os.getenv("ELEVENLABS_MODEL", "eleven_flash_v2_5"),
            output_format=os.getenv("ELEVENLABS_OUTPUT_FORMAT", "mp3_44100_128"),
        )
    except ValueError as exc:
        print(f"TTS configuration error: {exc}")
        return 2

    try:
        result = await tts.synthesize(args.text, language_code=args.language)
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(result.audio)
        print(f"Saved: {output.resolve()}")
        print(f"Voice ID: {result.voice_id}")
        print(f"Model: {result.model_id}")
        print(f"Audio bytes: {len(result.audio)}")
        print(f"Generation latency: {result.generation_latency_ms} ms")
        return 0
    except Exception as exc:
        print(f"TTS generation failed: {exc}")
        return 1
    finally:
        await tts.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="VoxBridge ElevenLabs TTS smoke test")
    parser.add_argument("--text", required=True, help="Text to synthesize")
    parser.add_argument("--output", default="recordings/tts_test.mp3")
    parser.add_argument("--language", default="en")
    return asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
