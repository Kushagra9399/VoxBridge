"""Unit tests for the Google Cloud Translation provider."""

import unittest

import httpx

from providers.translation.google_cloud import GoogleCloudTranslator


class GoogleCloudTranslatorTests(unittest.IsolatedAsyncioTestCase):
    async def test_translates_and_caches_result(self):
        calls = []

        def handler(request):
            calls.append(request)
            return httpx.Response(
                200,
                json={
                    "data": {
                        "translations": [{
                            "translatedText": "You open YouTube.",
                            "detectedSourceLanguage": "hi",
                        }]
                    }
                },
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        translator = GoogleCloudTranslator("test-key", client=client)
        try:
            first = await translator.translate("आप YouTube खोलते हो")
            second = await translator.translate("आप YouTube खोलते हो")
            self.assertEqual(first.translated_text, "You open YouTube.")
            self.assertEqual(first.detected_source_language, "hi")
            self.assertFalse(first.cached)
            self.assertTrue(second.cached)
            self.assertEqual(len(calls), 1)
            self.assertEqual(request_query(calls[0], "target"), "en")
            self.assertEqual(request_query(calls[0], "key"), "test-key")
        finally:
            await translator.close()
            await client.aclose()

    async def test_empty_text_is_rejected(self):
        client = httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(500)
        ))
        translator = GoogleCloudTranslator("test-key", client=client)
        try:
            with self.assertRaises(ValueError):
                await translator.translate("   ")
        finally:
            await translator.close()
            await client.aclose()

    async def test_source_language_can_be_explicit(self):
        captured = {}

        def handler(request):
            captured["body"] = request.content.decode()
            return httpx.Response(
                200,
                json={"data": {"translations": [{"translatedText": "Hello"}]}},
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        translator = GoogleCloudTranslator("test-key", client=client)
        try:
            await translator.translate("नमस्ते", source_language="hi")
            self.assertIn("source=hi", captured["body"])
        finally:
            await translator.close()
            await client.aclose()


def request_query(request, key):
    return dict(item.split("=", 1) for item in request.url.query.decode().split("&"))[key]


if __name__ == "__main__":
    unittest.main()
