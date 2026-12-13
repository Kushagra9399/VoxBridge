"""Linux desktop-output capture using SoundCard loopback/monitor sources."""

from __future__ import annotations

import soundcard as sc

from audio.source import AudioSource


def list_loopback_devices() -> list[dict[str, str]]:
    """
    Return available loopback devices.

    SoundCard exposes desktop-output monitor devices through
    all_microphones(include_loopback=True). We filter to loopback devices
    where the backend exposes that property, with a name-based fallback.
    """
    discovered = sc.all_microphones(include_loopback=True)
    results = []

    for mic in discovered:
        is_loopback = getattr(mic, "isloopback", None)
        name = str(getattr(mic, "name", "Unknown device"))

        if is_loopback is True or (is_loopback is None and "monitor" in name.lower()):
            results.append({
                "name": name,
                "id": str(getattr(mic, "id", "")),
            })

    return results


class LinuxMonitorSource(AudioSource):
    def __init__(
        self,
        device_id: str,
        sample_rate: int = 16000,
        channels: int = 1,
        block_duration_ms: int = 100,
    ):
        if sample_rate not in (8000, 16000, 32000, 48000):
            raise ValueError("Use a sample rate supported by the planned WebRTC VAD pipeline.")
        if channels not in (1, 2):
            raise ValueError("channels must be 1 or 2")
        if block_duration_ms <= 0:
            raise ValueError("block_duration_ms must be positive")

        self.device_id = device_id
        self.sample_rate = sample_rate
        self.channels = channels
        self.block_frames = round(sample_rate * block_duration_ms / 1000)
        self._recorder = None

    def start(self) -> None:
        if self._recorder is not None:
            return

        mic = sc.get_microphone(self.device_id, include_loopback=True)
        self._recorder = mic.recorder(
            samplerate=self.sample_rate,
            channels=self.channels,
            blocksize=self.block_frames,
        )
        self._recorder.__enter__()

    def read(self):
        if self._recorder is None:
            raise RuntimeError("Audio source is not started. Call start() first.")

        audio = self._recorder.record(numframes=self.block_frames)
        return audio

    def stop(self) -> None:
        if self._recorder is not None:
            try:
                self._recorder.__exit__(None, None, None)
            finally:
                self._recorder = None
