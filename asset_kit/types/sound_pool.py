from __future__ import annotations

from typing import Any


class SoundPool:
    """
    Пул из нескольких независимых экземпляров одного звука для наложения
    быстрых повторяющихся эффектов (взрывы, выстрелы, сбор предметов).
    """

    def __init__(self, sounds: list[Any], volume: float = 1.0) -> None:
        self._sounds: list[Any] = [s for s in sounds if s is not None]
        self._idx: int = 0
        self._volume: float = max(0.0, min(1.0, float(volume)))
        if self._sounds:
            self.set_volume(self._volume)

    @property
    def channels(self) -> int:
        return len(self._sounds)

    @property
    def volume(self) -> float:
        return self._volume

    def set_volume(self, volume: float) -> None:
        self._volume = max(0.0, min(1.0, float(volume)))
        for snd in self._sounds:
            snd.volume = self._volume

    def play(self, volume: float | None = None, *, loop: bool = False) -> Any:
        """Проигрывает звук на первом свободном канале или перезапускает самый старый."""
        if not self._sounds:
            return None

        target_vol = self._volume if volume is None else max(0.0, min(1.0, float(volume)))

        for snd in self._sounds:
            if getattr(snd, 'state', 'stop') != 'play':
                snd.volume = target_vol
                snd.loop = bool(loop)
                snd.play()
                return snd

        snd = self._sounds[self._idx]
        self._idx = (self._idx + 1) % len(self._sounds)
        snd.stop()
        snd.volume = target_vol
        snd.loop = bool(loop)
        snd.play()
        return snd

    def stop(self) -> None:
        """Останавливает воспроизведение на всех каналах пула."""
        for snd in self._sounds:
            snd.loop = False
            snd.stop()
        self._idx = 0

    def unload(self) -> None:
        """Выгружает все звуковые каналы из памяти."""
        self.stop()
        for snd in self._sounds:
            if hasattr(snd, 'unload'):
                snd.unload()
        self._sounds.clear()
