"""Unit tests for Groq translation provider."""

import unittest

import httpx

from providers.translation.groq import GroqTranslator


class GroqTranslatorTests(unittest.IsolatedAsyncioTestCase):
    async def test_translates_and_caches_result(self):
        calls = []

        def handler(request):
            calls.append(request)
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "You open YouTube."}}]},
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        translator = GroqTranslator("test-key", client=client)
        try:
            first = await translator.translate("आप YouTube खोलते हो", source_language="hi")
            second = await translator.translate("आप YouTube खोलते हो", source_language="hi")
            self.assertEqual(first.translated_text, "You open YouTube.")
            self.assertEqual(first.detected_source_language, "hi")
            self.assertFalse(first.cached)
            self.assertTrue(second.cached)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0].headers["Authorization"], "Bearer test-key")
            payload = __import__("json").loads(calls[0].content)
            self.assertEqual(payload["model"], "openai/gpt-oss-120b")
            self.assertEqual(payload["messages"][1]["content"], "आप YouTube खोलते हो")
        finally:
            await translator.close()
            await client.aclose()

    async def test_empty_text_is_rejected(self):
        client = httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(500)
        ))
        translator = GroqTranslator("test-key", client=client)
        try:
            with self.assertRaises(ValueError):
                await translator.translate(" ")
        finally:
            await translator.close()
            await client.aclose()

    async def test_model_is_configurable(self):
        captured = {}

        def handler(request):
            import json
            captured.update(json.loads(request.content))
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "Hello."}}]},
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        translator = GroqTranslator("test-key", model="llama-3.3-70b-versatile", client=client)
        try:
            await translator.translate("नमस्ते")
            self.assertEqual(captured["model"], "llama-3.3-70b-versatile")
        finally:
            await translator.close()
            await client.aclose()


if __name__ == "__main__":
    unittest.main()
