import unittest

import httpx

from providers.tts.elevenlabs import ElevenLabsTTS


class ElevenLabsTTSTests(unittest.IsolatedAsyncioTestCase):
    async def test_synthesize_returns_audio_and_metadata(self):
        requests = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(
                200,
                content=b"fake-mp3-audio",
                headers={"content-type": "audio/mpeg"},
            )

        client = httpx.AsyncClient(
            base_url="https://api.elevenlabs.io/v1",
            transport=httpx.MockTransport(handler),
        )
        tts = ElevenLabsTTS(
            api_key="test-key",
            voice_id="test-voice",
            client=client,
        )
        try:
            result = await tts.synthesize("Hello from VoxBridge.", language_code="en")
            self.assertEqual(result.audio, b"fake-mp3-audio")
            self.assertEqual(result.voice_id, "test-voice")
            self.assertEqual(result.model_id, "eleven_flash_v2_5")
            self.assertEqual(requests[0].url.path, "/v1/text-to-speech/test-voice")
            self.assertEqual(requests[0].url.params["output_format"], "mp3_44100_128")
            self.assertEqual(requests[0].headers["xi-api-key"], "test-key")
        finally:
            await tts.close()
            await client.aclose()

    async def test_rejects_empty_text(self):
        tts = ElevenLabsTTS(api_key="test-key", voice_id="test-voice")
        try:
            with self.assertRaises(ValueError):
                await tts.synthesize("   ")
        finally:
            await tts.close()

    async def test_reports_provider_errors(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(429, text="quota exceeded")

        client = httpx.AsyncClient(
            base_url="https://api.elevenlabs.io/v1",
            transport=httpx.MockTransport(handler),
        )
        tts = ElevenLabsTTS(
            api_key="test-key",
            voice_id="test-voice",
            client=client,
        )
        try:
            with self.assertRaisesRegex(RuntimeError, "HTTP 429"):
                await tts.synthesize("Hello.")
        finally:
            await tts.close()
            await client.aclose()


if __name__ == "__main__":
    unittest.main()
