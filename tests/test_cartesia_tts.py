"""Deterministic tests for the Cartesia TTS provider."""

import unittest

import httpx

from providers.tts.cartesia import CartesiaTTS


class CartesiaTTSTests(unittest.IsolatedAsyncioTestCase):
    async def test_synthesize_sends_expected_request_and_returns_audio(self):
        captured = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["url"] = str(request.url)
            captured["headers"] = request.headers
            captured["json"] = __import__("json").loads(request.content)
            return httpx.Response(
                200,
                content=b"fake-mp3-audio",
                headers={"content-type": "audio/mpeg"},
            )

        client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            base_url=CartesiaTTS.BASE_URL,
            headers={
                "Authorization": "Bearer test-key",
                "Cartesia-Version": CartesiaTTS.API_VERSION,
                "Content-Type": "application/json",
            },
        )
        tts = CartesiaTTS(
            api_key="test-key",
            voice_id="voice-123",
            client=client,
        )

        result = await tts.synthesize("Hello Cartesia!", language_code="en")
        self.assertEqual(result.audio, b"fake-mp3-audio")
        self.assertEqual(result.content_type, "audio/mpeg")
        self.assertEqual(result.voice_id, "voice-123")
        self.assertEqual(result.model_id, "sonic-3.6")
        self.assertGreaterEqual(result.generation_latency_ms, 0)
        self.assertTrue(captured["url"].endswith("/tts/bytes"))
        self.assertEqual(captured["headers"]["authorization"], "Bearer test-key")
        self.assertEqual(
            captured["headers"]["cartesia-version"], CartesiaTTS.API_VERSION
        )
        self.assertEqual(captured["json"]["voice"], {"id": "voice-123"})
        self.assertEqual(captured["json"]["transcript"], "Hello Cartesia!")
        self.assertEqual(captured["json"]["language"], "en")
        self.assertEqual(captured["json"]["output_format"]["container"], "mp3")
        await client.aclose()

    async def test_provider_error_is_reported(self):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(401, json={"message": "Invalid API key"})

        client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            base_url=CartesiaTTS.BASE_URL,
        )
        tts = CartesiaTTS("test-key", "voice-123", client=client)
        with self.assertRaisesRegex(RuntimeError, "Cartesia TTS HTTP 401"):
            await tts.synthesize("Hello")
        await client.aclose()

    async def test_empty_text_is_rejected(self):
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200)),
            base_url=CartesiaTTS.BASE_URL,
        )
        tts = CartesiaTTS("test-key", "voice-123", client=client)
        with self.assertRaisesRegex(ValueError, "cannot be empty"):
            await tts.synthesize("   ")
        await client.aclose()

    def test_missing_credentials_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "CARTESIA_API_KEY"):
            CartesiaTTS("", "voice-123")
        with self.assertRaisesRegex(ValueError, "CARTESIA_VOICE_ID"):
            CartesiaTTS("test-key", "")


if __name__ == "__main__":
    unittest.main()
