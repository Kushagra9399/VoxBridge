"""Tests for Cartesia's raw WebSocket TTS stream."""
import base64
import json
import unittest
from unittest.mock import AsyncMock, patch

from providers.tts.cartesia_stream import CartesiaStreamingTTS


class FakeSocket:
    def __init__(self, events):
        self.events = iter(events)
        self.sent = []
        self.closed = False

    async def send(self, payload):
        self.sent.append(json.loads(payload))

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            return json.dumps(next(self.events))
        except StopIteration:
            raise StopAsyncIteration

    async def close(self):
        self.closed = True


class CartesiaStreamingTTSTests(unittest.IsolatedAsyncioTestCase):
    async def test_stream_yields_pcm_and_sends_expected_request(self):
        pcm = b"\x01\x00\x02\x00"
        socket = FakeSocket([
            {"type": "chunk", "data": base64.b64encode(pcm).decode(), "context_id": "ctx"},
            {"type": "done", "done": True, "context_id": "ctx"},
        ])
        tts = CartesiaStreamingTTS("test-key", "voice-id")
        tts._socket = socket
        with patch("providers.tts.cartesia_stream.uuid.uuid4", return_value="ctx"):
            chunks = [chunk async for chunk in tts.stream("Hello", "en")]
        self.assertEqual(chunks, [pcm])
        request = socket.sent[0]
        self.assertEqual(request["model_id"], "sonic-3.6")
        self.assertEqual(request["voice"], {"mode": "id", "id": "voice-id"})
        self.assertEqual(request["output_format"]["encoding"], "pcm_s16le")
        self.assertFalse(request["continue"])

    async def test_empty_text_rejected(self):
        tts = CartesiaStreamingTTS("test-key", "voice-id")
        with self.assertRaisesRegex(ValueError, "empty"):
            _ = [chunk async for chunk in tts.stream("  ")]

    async def test_close_releases_socket(self):
        socket = FakeSocket([])
        tts = CartesiaStreamingTTS("test-key", "voice-id")
        tts._socket = socket
        await tts.close()
        self.assertTrue(socket.closed)
        self.assertIsNone(tts._socket)


if __name__ == "__main__":
    unittest.main()
