import wave
from pathlib import Path

import numpy as np

from audio.vad import VoiceActivityDetector


INPUT = Path("recordings/test.wav")
OUTPUT_DIR = Path("recordings/segments")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

with wave.open(str(INPUT), "rb") as wav:
    channels = wav.getnchannels()
    sample_rate = wav.getframerate()
    sample_width = wav.getsampwidth()
    frames = wav.readframes(wav.getnframes())

if sample_width != 2:
    raise ValueError("Expected a 16-bit PCM WAV file")

audio = np.frombuffer(frames, dtype="<i2")

if channels > 1:
    audio = audio.reshape(-1, channels)

detector = VoiceActivityDetector(
    sample_rate=sample_rate,
    aggressiveness=2,
)

segments = detector.detect(audio)

print(f"Input duration: {len(audio) / sample_rate:.2f} seconds")
print(f"Detected speech segments: {len(segments)}")

for index, segment in enumerate(segments, start=1):
    clip = audio[segment.start_sample:segment.end_sample]

    output = OUTPUT_DIR / f"speech_{index:03d}.wav"

    with wave.open(str(output), "wb") as wav:
        wav.setnchannels(1 if clip.ndim == 1 else clip.shape[1])
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(clip.astype("<i2").tobytes())

    print(
        f"{index}. "
        f"{segment.start_sample / sample_rate:.2f}s - "
        f"{segment.end_sample / sample_rate:.2f}s "
        f"({segment.duration_ms:.0f} ms) -> {output}"
    )
