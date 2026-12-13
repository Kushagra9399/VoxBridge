from dataclasses import dataclass

import numpy as np
import webrtcvad


@dataclass
class SpeechSegment:
    start_sample: int
    end_sample: int

    @property
    def duration_ms(self):
        return (self.end_sample - self.start_sample) * 1000 / self.sample_rate

    sample_rate: int


class VoiceActivityDetector:
    def __init__(
        self,
        sample_rate=48000,
        frame_duration_ms=30,
        aggressiveness=2,
        max_silence_ms=450,
        padding_ms=200,
        min_speech_ms=250,
    ):
        if sample_rate not in (8000, 16000, 32000, 48000):
            raise ValueError("Unsupported sample rate for WebRTC VAD")

        if frame_duration_ms not in (10, 20, 30):
            raise ValueError("Frame duration must be 10, 20, or 30 ms")

        self.sample_rate = sample_rate
        self.frame_duration_ms = frame_duration_ms
        self.frame_samples = sample_rate * frame_duration_ms // 1000

        self.max_silence_frames = max(1, max_silence_ms // frame_duration_ms)
        self.padding_frames = max(0, padding_ms // frame_duration_ms)
        self.min_speech_frames = max(1, min_speech_ms // frame_duration_ms)

        self.vad = webrtcvad.Vad(aggressiveness)

    def _to_mono_pcm16(self, audio):
        audio = np.asarray(audio)

        if audio.ndim == 2:
            audio = audio.astype(np.float32).mean(axis=1)

        if np.issubdtype(audio.dtype, np.floating):
            audio = np.clip(audio, -1.0, 1.0)
            audio = (audio * 32767).astype(np.int16)
        else:
            audio = np.clip(audio, -32768, 32767).astype(np.int16)

        return audio

    def detect(self, audio):
        mono = self._to_mono_pcm16(audio)

        usable_samples = (
            len(mono) // self.frame_samples
        ) * self.frame_samples

        mono = mono[:usable_samples]

        if len(mono) == 0:
            return []

        flags = []

        for start in range(0, len(mono), self.frame_samples):
            frame = mono[start:start + self.frame_samples]
            flags.append(
                self.vad.is_speech(frame.tobytes(), self.sample_rate)
            )

        segments = []
        start_frame = None
        last_speech_frame = None

        for index, is_speech in enumerate(flags):
            if is_speech:
                if start_frame is None:
                    start_frame = index

                last_speech_frame = index

            elif start_frame is not None:
                silence_frames = index - last_speech_frame

                if silence_frames > self.max_silence_frames:
                    start = max(0, start_frame - self.padding_frames)
                    end = min(
                        len(flags),
                        last_speech_frame + 1 + self.padding_frames,
                    )

                    if end - start >= self.min_speech_frames:
                        segments.append(
                            SpeechSegment(
                                start_sample=start * self.frame_samples,
                                end_sample=end * self.frame_samples,
                                sample_rate=self.sample_rate,
                            )
                        )

                    start_frame = None
                    last_speech_frame = None

        if start_frame is not None:
            start = max(0, start_frame - self.padding_frames)
            end = min(
                len(flags),
                last_speech_frame + 1 + self.padding_frames,
            )

            if end - start >= self.min_speech_frames:
                segments.append(
                    SpeechSegment(
                        start_sample=start * self.frame_samples,
                        end_sample=end * self.frame_samples,
                        sample_rate=self.sample_rate,
                    )
                )

        return segments
