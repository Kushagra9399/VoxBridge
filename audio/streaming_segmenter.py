"""Incremental WebRTC VAD segmentation for live PCM audio blocks."""

from collections import deque
from dataclasses import dataclass

import numpy as np
import webrtcvad


@dataclass
class StreamingSpeechSegment:
    """A mono PCM16 speech segment positioned on the source sample timeline."""

    start_sample: int
    end_sample: int
    sample_rate: int
    audio: np.ndarray

    @property
    def duration_ms(self) -> float:
        return (self.end_sample - self.start_sample) * 1000.0 / self.sample_rate


class StreamingVADSegmenter:
    """Turn arbitrary-size audio blocks into timestamped speech segments.

    Input blocks may be float audio in [-1, 1] (as returned by SoundCard) or
    integer PCM. Blocks are converted to mono PCM16 and framed into WebRTC
    VAD's supported 10/20/30 ms frame sizes.
    """

    def __init__(
        self,
        sample_rate: int = 48000,
        frame_duration_ms: int = 30,
        aggressiveness: int = 2,
        pre_roll_ms: int = 200,
        silence_ms: int = 450,
        trailing_padding_ms: int = 200,
        max_segment_ms: int = 15000,
    ):
        if sample_rate not in (8000, 16000, 32000, 48000):
            raise ValueError("Unsupported WebRTC VAD sample rate")
        if frame_duration_ms not in (10, 20, 30):
            raise ValueError("Frame duration must be 10, 20, or 30 ms")
        if not 0 <= aggressiveness <= 3:
            raise ValueError("VAD aggressiveness must be between 0 and 3")
        if min(pre_roll_ms, silence_ms, trailing_padding_ms) < 0:
            raise ValueError("VAD timing values cannot be negative")
        if max_segment_ms < frame_duration_ms:
            raise ValueError("max_segment_ms must be at least one VAD frame")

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
        self.current_frames: list[np.ndarray] = []
        self.current_start_sample: int | None = None
        self.silent_count = 0
        self.total_samples = 0

    @staticmethod
    def _convert_to_mono_pcm16(audio: np.ndarray) -> np.ndarray:
        audio = np.asarray(audio)
        if audio.ndim == 2:
            audio = audio.astype(np.float32).mean(axis=1)
        elif audio.ndim != 1:
            raise ValueError("Audio must have shape (frames,) or (frames, channels)")

        if np.issubdtype(audio.dtype, np.floating):
            audio = np.nan_to_num(audio, nan=0.0, posinf=1.0, neginf=-1.0)
            audio = np.clip(audio, -1.0, 1.0)
            return (audio * 32767.0).astype(np.int16)
        return np.clip(audio, -32768, 32767).astype(np.int16)

    def _reset_current(self) -> None:
        self.current_frames = []
        self.current_start_sample = None
        self.silent_count = 0

    def _emit(self, trim_trailing_silence: bool = True):
        if not self.current_frames:
            return None

        frames = self.current_frames
        if trim_trailing_silence and self.silent_count:
            # Keep only the configured trailing padding, not the full
            # silence-detection interval that triggered segment completion.
            silence_to_remove = max(0, self.silent_count - self.trailing_frames)
            if silence_to_remove:
                frames = frames[:-silence_to_remove]

        if not frames:
            self._reset_current()
            return None

        audio = np.concatenate(frames)
        start_sample = self.current_start_sample
        result = StreamingSpeechSegment(
            start_sample=start_sample,
            end_sample=start_sample + len(audio),
            sample_rate=self.sample_rate,
            audio=audio,
        )
        self._reset_current()
        return result

    def process(self, audio: np.ndarray) -> list[StreamingSpeechSegment]:
        """Consume an arbitrary audio block and return completed segments."""
        mono = self._convert_to_mono_pcm16(audio)
        if len(mono) == 0:
            return []

        self.pending = np.concatenate((self.pending, mono))
        emitted = []

        while len(self.pending) >= self.frame_samples:
            frame = self.pending[: self.frame_samples]
            self.pending = self.pending[self.frame_samples :]
            frame_start = self.total_samples
            self.total_samples += self.frame_samples
            is_speech = self.vad.is_speech(frame.tobytes(), self.sample_rate)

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
                # Safety cap: long continuous speech is split into bounded chunks.
                segment = self._emit(trim_trailing_silence=False)
                if segment is not None:
                    emitted.append(segment)

            if not self.current_frames and self.pre_roll.maxlen:
                self.pre_roll.append((frame_start, frame.copy()))

        return emitted

    def flush(self):
        """Emit remaining speech when capture stops.

        An incomplete VAD frame is discarded because WebRTC VAD accepts only
        complete 10/20/30 ms frames.
        """
        if not self.current_frames:
            return None
        return self._emit(trim_trailing_silence=True)
