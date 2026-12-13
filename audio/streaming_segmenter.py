from collections import deque
from dataclasses import dataclass

import numpy as np
import webrtcvad


@dataclass
class StreamingSpeechSegment:
    start_sample: int
    end_sample: int
    audio: np.ndarray

    @property
    def duration_ms(self):
        return (self.end_sample - self.start_sample) * 1000 / 48000


class StreamingVADSegmenter:
    def __init__(
        self,
        sample_rate=48000,
        frame_duration_ms=30,
        aggressiveness=2,
        pre_roll_ms=200,
        silence_ms=450,
        trailing_padding_ms=200,
        max_segment_ms=15000,
    ):
        if sample_rate not in (8000, 16000, 32000, 48000):
            raise ValueError("Unsupported WebRTC VAD sample rate")

        if frame_duration_ms not in (10, 20, 30):
            raise ValueError("Frame duration must be 10, 20, or 30 ms")

        self.sample_rate = sample_rate
        self.frame_duration_ms = frame_duration_ms
        self.frame_samples = sample_rate * frame_duration_ms // 1000

        self.pre_roll_frames = pre_roll_ms // frame_duration_ms
        self.silence_frames = max(1, silence_ms // frame_duration_ms)
        self.trailing_frames = trailing_padding_ms // frame_duration_ms
        self.max_segment_frames = max(1, max_segment_ms // frame_duration_ms)

        self.vad = webrtcvad.Vad(aggressiveness)

        self.pending = np.empty(0, dtype=np.int16)
        self.pre_roll = deque(maxlen=self.pre_roll_frames)
        self.current_frames = []
        self.current_start_sample = None
        self.silent_count = 0
        self.total_samples = 0

    def _convert_to_mono_pcm16(self, audio):
        audio = np.asarray(audio)

        if audio.ndim == 2:
            audio = audio.astype(np.float32).mean(axis=1)

        if np.issubdtype(audio.dtype, np.floating):
            audio = np.clip(audio, -1.0, 1.0)
            audio = (audio * 32767).astype(np.int16)
        else:
            audio = np.clip(audio, -32768, 32767).astype(np.int16)

        return audio

    def _emit(self, trim_trailing_silence=True):
        if not self.current_frames:
            return None

        frames = self.current_frames

        if trim_trailing_silence and self.trailing_frames:
            frames = frames[:-self.trailing_frames] if len(frames) > self.trailing_frames else frames

        if not frames:
            self.current_frames = []
            self.current_start_sample = None
            self.silent_count = 0
            return None

        audio = np.concatenate(frames)
        start_sample = self.current_start_sample
        end_sample = start_sample + len(audio)

        result = StreamingSpeechSegment(
            start_sample=start_sample,
            end_sample=end_sample,
            audio=audio,
        )

        self.current_frames = []
        self.current_start_sample = None
        self.silent_count = 0

        return result

    def process(self, audio):
        mono = self._convert_to_mono_pcm16(audio)
        if len(mono) == 0:
            return []

        self.pending = np.concatenate((self.pending, mono))
        emitted = []

        while len(self.pending) >= self.frame_samples:
            frame = self.pending[:self.frame_samples]
            self.pending = self.pending[self.frame_samples:]

            frame_start = self.total_samples
            self.total_samples += self.frame_samples

            is_speech = self.vad.is_speech(
                frame.tobytes(),
                self.sample_rate,
            )

            if is_speech:
                if not self.current_frames:
                    previous = list(self.pre_roll)

                    if previous:
                        self.current_start_sample = previous[0][0]
                        self.current_frames = [item[1] for item in previous]
                    else:
                        self.current_start_sample = frame_start

                self.current_frames.append(frame.copy())
                self.silent_count = 0

            elif self.current_frames:
                self.current_frames.append(frame.copy())
                self.silent_count += 1

                if self.silent_count >= self.silence_frames:
                    segment = self._emit()
                    if segment is not None:
                        emitted.append(segment)

            if (
                self.current_frames
                and len(self.current_frames) >= self.max_segment_frames
            ):
                segment = self._emit(trim_trailing_silence=False)
                if segment is not None:
                    emitted.append(segment)

            if not self.current_frames:
                self.pre_roll.append((frame_start, frame.copy()))

        return emitted

    def flush(self):
        """Emit any remaining speech when capture stops."""
        if not self.current_frames:
            return None

        return self._emit(trim_trailing_silence=True)
