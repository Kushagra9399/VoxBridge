"""Generate an MP3 from text using the configured Cartesia voice."""

from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv

from providers.tts.cartesia import CartesiaTTS


async def run(args: argparse.Namespace) -> int:
    load_dotenv()
    try:
        tts = CartesiaTTS(
            api_key=os.getenv("CARTESIA_API_KEY", ""),
            voice_id=os.getenv("CARTESIA_VOICE_ID", ""),
            model_id=os.getenv("CARTESIA_MODEL", "sonic-3.6"),
            language=os.getenv("CARTESIA_LANGUAGE", "en"),
            sample_rate=int(os.getenv("CARTESIA_SAMPLE_RATE", "44100")),
            bit_rate=int(os.getenv("CARTESIA_BIT_RATE", "128000")),
        )
    except (ValueError, TypeError) as exc:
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
        print(f"Content type: {result.content_type}")
        print(f"Generation latency: {result.generation_latency_ms} ms")
        return 0
    except Exception as exc:
        print(f"TTS generation failed: {exc}")
        return 1
    finally:
        await tts.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="VoxBridge Cartesia TTS smoke test")
    parser.add_argument("--text", required=True, help="Text to synthesize")
    parser.add_argument("--output", default="recordings/cartesia_tts_test.mp3")
    parser.add_argument("--language", default=None)
    return asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
