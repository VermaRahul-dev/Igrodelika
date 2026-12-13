from pathlib import Path
from typing import Any
import os
os.environ.setdefault('KIVY_AUDIO', 'sdl2')

from kivy.core.audio import SoundLoader
from sound_kit.sound_backend import SoundBackend


class KivySoundBackend(SoundBackend):
    """Kivy implementation of SoundBackend."""

    def load(self, path: Path, streaming: bool = False) -> Any:
        return SoundLoader.load(str(path))