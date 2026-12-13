from __future__ import annotations

from kivy.clock import Clock
from game_kit.loop.game_loop import GameLoop

class KivyGameLoop(GameLoop):
    """Kivy Clock-based implementation of GameLoop."""

    def __init__(self, target_fps: float = 60.0) -> None:
        super().__init__(target_fps=target_fps)
        self._event = None

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        interval = 1.0 / self.target_fps if self.target_fps > 0 else 0.0
        self._event = Clock.schedule_interval(self._step, interval)

    def stop(self) -> None:
        self._running = False
        if self._event is not None:
            self._event.cancel()
            self._event = None
