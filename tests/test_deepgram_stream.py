"""Unit tests for Deepgram audio conversion and response normalization."""

import unittest

import numpy as np

from providers.asr.deepgram_stream import (
    DeepgramStreamingASR,
    float_audio_to_pcm16,
    parse_result,
)


class DeepgramStreamTests(unittest.TestCase):
    def test_float_audio_converts_to_mono_pcm16(self):
        stereo = np.array([[1.0, 1.0], [-1.0, -1.0], [0.5, 0.5]], dtype=np.float32)
        pcm = float_audio_to_pcm16(stereo)
        samples = np.frombuffer(pcm, dtype="<i2")
        self.assertEqual(samples.tolist(), [32767, -32767, 16383])

    def test_final_result_normalization(self):
        payload = {
            "type": "Results",
            "is_final": True,
            "speech_final": True,
            "start": 1.25,
            "duration": 2.5,
            "channel": {"alternatives": [{
                "transcript": "नमस्ते दुनिया",
                "confidence": 0.98,
                "languages": ["hi"],
                "words": [{"word": "नमस्ते", "language": "hi"}],
            }]},
        }
        event = parse_result(payload)
        self.assertIsNotNone(event)
        self.assertEqual(event.text, "नमस्ते दुनिया")
        self.assertEqual(event.languages, ("hi",))
        self.assertTrue(event.is_final)
        self.assertTrue(event.speech_final)
        self.assertAlmostEqual(event.start_seconds, 1.25)

    def test_final_chunks_are_combined_until_speech_final(self):
        provider = DeepgramStreamingASR(api_key="test")
        first = parse_result({
            "type": "Results", "is_final": True, "speech_final": False,
            "channel": {"alternatives": [{"transcript": "Hello there"}]},
        })
        second = parse_result({
            "type": "Results", "is_final": True, "speech_final": True,
            "channel": {"alternatives": [{"transcript": "how are you"}]},
        })
        self.assertIsNone(provider.consume_utterance(first))
        self.assertEqual(
            provider.consume_utterance(second),
            "Hello there how are you",
        )

    def test_non_result_messages_are_ignored(self):
        self.assertIsNone(parse_result({"type": "Metadata"}))


if __name__ == "__main__":
    unittest.main()
