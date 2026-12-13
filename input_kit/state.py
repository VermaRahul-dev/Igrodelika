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

@dataclass
class InputState:
    # Клавиатура
    pressed_keys: set[str] = field(default_factory=set)
    just_pressed_keys: set[str] = field(default_factory=set)
    just_released_keys: set[str] = field(default_factory=set)
    
    # Мышь и тачи
    pointers: dict[int, Pointer] = field(default_factory=dict)
    mouse_pos: tuple[float, float] = (0.0, 0.0)
    scroll_y: float = 0.0

    # Удобные хелперы прямо в модели данных
    def is_key_down(self, key: str) -> bool:
        return key in self.pressed_keys

    def is_key_just_pressed(self, key: str) -> bool:
        return key in self.just_pressed_keys
