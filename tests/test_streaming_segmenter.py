"""Deterministic tests for streaming VAD framing and segment timestamps."""

import unittest

import numpy as np

from audio.streaming_segmenter import StreamingVADSegmenter


class AmplitudeVAD:
    def is_speech(self, frame_bytes, sample_rate):
        samples = np.frombuffer(frame_bytes, dtype=np.int16)
        return bool(np.max(np.abs(samples), initial=0) > 1000)


class StreamingSegmenterTests(unittest.TestCase):
    def make_segmenter(self, sample_rate=16000, **kwargs):
        segmenter = StreamingVADSegmenter(
            sample_rate=sample_rate,
            frame_duration_ms=30,
            pre_roll_ms=0,
            silence_ms=300,
            trailing_padding_ms=120,
            max_segment_ms=3000,
            **kwargs,
        )
        segmenter.vad = AmplitudeVAD()
        return segmenter

    def test_emits_timestamped_segment_and_trims_excess_silence(self):
        sample_rate = 16000
        segmenter = self.make_segmenter(sample_rate)
        frame_samples = sample_rate * 30 // 1000

        speech = np.full(frame_samples * 5, 0.25, dtype=np.float32)
        silence = np.zeros(frame_samples * 10, dtype=np.float32)
        output = []

        # Deliberately uneven block sizes exercise the pending-frame buffer.
        audio = np.concatenate((speech, silence))
        for offset in range(0, len(audio), 137):
            output.extend(segmenter.process(audio[offset : offset + 137]))

        self.assertEqual(len(output), 1)
        segment = output[0]
        self.assertEqual(segment.sample_rate, sample_rate)
        self.assertEqual(segment.start_sample, 0)
        self.assertAlmostEqual(segment.duration_ms, 5 * 30 + 4 * 30, delta=0.1)
        self.assertEqual(segment.end_sample - segment.start_sample, len(segment.audio))

    def test_flush_emits_open_segment(self):
        segmenter = self.make_segmenter(48000)
        frame_samples = 48000 * 30 // 1000
        audio = np.full(frame_samples * 4, 0.2, dtype=np.float32)

        self.assertEqual(segmenter.process(audio), [])
        segment = segmenter.flush()

        self.assertIsNotNone(segment)
        self.assertEqual(segment.sample_rate, 48000)
        self.assertAlmostEqual(segment.duration_ms, 120.0, delta=0.1)

    def test_invalid_vad_frame_duration_is_rejected(self):
        with self.assertRaises(ValueError):
            StreamingVADSegmenter(frame_duration_ms=25)


if __name__ == "__main__":
    unittest.main()
