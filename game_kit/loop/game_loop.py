from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable
from di.engine import Engine
from input_kit.state import InputState

# Сигнатура функции кадра: принимает dt и актуальный снимок ввода
TickCallback = Callable[[float, InputState], None]

class GameLoop(ABC):
    """Abstract main game loop orchestrating Input -> Update -> Render."""

    def __init__(self, target_fps: float = 60.0) -> None:
        self.target_fps: float = float(target_fps)
        self._on_tick: TickCallback | None = None
        self._running: bool = False

    def set_tick_callback(self, callback: TickCallback) -> None:
        self._on_tick = callback

    @property
    def is_running(self) -> bool:
        return self._running

    def _step(self, dt: float) -> None:
        """Единый конвейер кадра для любого движка."""
        if not self._running or self._on_tick is None:
            return

        # 1. Гарантированно собираем ввод ОДИН раз в начале кадра
        input_state = Engine.inputs.poll_state()

        # 2. Передаем dt и готовый input_state в игру (она сама обновит мир и рендер)
        self._on_tick(dt, input_state)

    @abstractmethod
    def start(self) -> None:
        """Start the loop."""
        pass

    @abstractmethod
    def stop(self) -> None:
        """Stop the loop."""
        pass
