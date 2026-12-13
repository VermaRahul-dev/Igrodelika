from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

class SoundBackend(ABC):
    """Abstract driver for loading audio assets."""

    @abstractmethod
    def load(self, path: Path, streaming: bool = False) -> Any:
        """Load an audio file into a backend sound object."""
        raise NotImplementedError