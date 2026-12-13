from abc import ABC, abstractmethod
import numpy as np


class AudioSource(ABC):
    """Platform-independent interface for audio input sources."""

    @abstractmethod
    def start(self) -> None:
        """Open the source and begin capture."""

    @abstractmethod
    def read(self) -> np.ndarray:
        """Return the next audio block as float32 PCM, shape (frames, channels)."""

    @abstractmethod
    def stop(self) -> None:
        """Stop capture and release all device resources."""
