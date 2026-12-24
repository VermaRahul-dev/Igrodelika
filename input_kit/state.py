# input_kit/state.py
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class Pointer:
    id: int = -1
    x: float = 0.0
    y: float = 0.0
    button: int = 0          # 0 - левая/тач, 1 - правая
    just_pressed: bool = False
    just_released: bool = False
    active: bool = False     # Флаг: занят ли этот слот в пуле прямо сейчас
    _pressed_consumed: bool = False
    _pending_release_consumed: bool = False


@dataclass(slots=True)
class InputState:
    # Клавиатура
    pressed_keys: set[str] = field(default_factory=set)        # Keys currently held down across frames
    just_pressed_keys: set[str] = field(default_factory=set)   # Keys pressed down on this exact frame (single trigger)
    just_released_keys: set[str] = field(default_factory=set)  # Keys released on this exact frame (single trigger)

    # Мышь и тачи
    pointers: dict[int, Pointer] = field(default_factory=dict)
    mouse_pos: tuple[float, float] = (0.0, 0.0)
    scroll_y: float = 0.0
    # Relative mouse delta accumulated since the previous poll (in pixels).
    # Filled by the backend (e.g. KivyInputBackend) in relative mouse mode /
    # free-look; consumed by Player3DInputController via feed_mouse_delta().
    # In absolute (drag) mode this stays (0.0, 0.0).
    mouse_delta: tuple[float, float] = (0.0, 0.0)

    # Удобные хелперы прямо в модели данных
    def is_key_down(self, key: str) -> bool:
        return key in self.pressed_keys

    def is_key_just_pressed(self, key: str) -> bool:
        return key in self.just_pressed_keys

    def is_key_just_released(self, key: str) -> bool:
        return key in self.just_released_keys