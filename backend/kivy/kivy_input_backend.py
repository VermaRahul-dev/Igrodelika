# kivy_input_backend.py
from __future__ import annotations

from kivy.core.window import Keyboard, Window
from input_kit.input_backend import InputBackend
from input_kit.state import InputState, Pointer


class KivyInputBackend(InputBackend):

    _SCANCODE_MAP: dict[int, str] = {
        4: 'a',       # A / Ф
        7: 'd',       # D / В
        22: 's',      # S / Ы
        26: 'w',      # W / Ц
        44: 'space',  # Spacebar
    }

    def __init__(self, max_pointers: int = 10) -> None:
        self._state = InputState()
        self._pointer_pool: list[Pointer] = [Pointer() for _ in range(max_pointers)]

        # Буферы для событий, пришедших между кадрами
        self._buf_just_pressed_keys: set[str] = set()
        self._buf_just_released_keys: set[str] = set()
        self._buf_scroll_y: float = 0.0

        # Подписываемся на глобальные события окна Kivy
        Window.bind(
            on_key_down=self._on_key_down,
            on_key_up=self._on_key_up,
            mouse_pos=self._on_mouse_pos,
        )

    def _normalize_key(self, key: int, scancode: int = 0) -> str:
        # 1. Сначала проверяем физический scancode (спасает на русской раскладке)
        if scancode in self._SCANCODE_MAP:
            return self._SCANCODE_MAP[scancode]

        # 2. Иначе берем строковое имя клавиши Kivy
        name = Keyboard.keycode_to_string(Window, key) or str(key)
        mapping = {
            'spacebar': 'space',
            'shift_l': 'shift',
            'shift_r': 'shift',
            'lctrl': 'ctrl',
            'rctrl': 'ctrl',
            'alt-gr': 'alt',
            'lalt': 'alt',
        }
        return mapping.get(name, name)

    def _on_key_down(self, _window, key: int, scancode: int = 0, *_args) -> None:
        k = self._normalize_key(key, scancode)
        if k not in self._state.pressed_keys:
            self._buf_just_pressed_keys.add(k)
        self._state.pressed_keys.add(k)

    def _on_key_up(self, _window, key: int, scancode: int = 0, *_args) -> None:
        k = self._normalize_key(key, scancode)
        self._state.pressed_keys.discard(k)
        self._buf_just_released_keys.add(k)

    def _on_mouse_pos(self, _window, pos: tuple[float, float]) -> None:
        self._state.mouse_pos = (float(pos[0]), float(Window.height - pos[1]))

    # --- Пул указателей (тачи и кнопки мыши) ---

    def _acquire_pointer(self, uid: int) -> Pointer | None:
        free_slot = None
        for ptr in self._pointer_pool:
            if ptr.active and ptr.id == uid:
                return ptr
            if not ptr.active and free_slot is None:
                free_slot = ptr
        return free_slot

    def feed_touch_down(self, touch) -> None:
        if touch.button in ('scrollup', 'scrolldown'):
            self._buf_scroll_y += 1.0 if touch.button == 'scrollup' else -1.0
            return

        ptr = self._acquire_pointer(touch.uid)
        if not ptr:
            return

        ptr.id = touch.uid
        ptr.x = float(touch.x)
        ptr.y = float(Window.height - touch.y)
        ptr.button = 1 if touch.button == 'right' else 0
        ptr.just_pressed = True
        ptr.just_released = False
        ptr.active = True

        self._state.pointers[touch.uid] = ptr

    def feed_touch_move(self, touch) -> None:
        ptr = self._state.pointers.get(touch.uid)
        if ptr:
            ptr.x = float(touch.x)
            ptr.y = float(Window.height - touch.y)

    def feed_touch_up(self, touch) -> None:
        ptr = self._state.pointers.get(touch.uid)
        if ptr:
            ptr.x = float(touch.x)
            ptr.y = float(Window.height - touch.y)
            ptr.just_released = True

    # --- Обновление снимка ввода раз в кадр ---

    def poll_state(self) -> InputState:
        # 1. Сбрасываем одноразовые флаги ПРОШЛОГО кадра
        self._state.just_pressed_keys.clear()
        self._state.just_released_keys.clear()

        to_remove: list[int] = []
        for uid, ptr in self._state.pointers.items():
            # Если палец был отпущен в ПРОШЛОМ кадре — теперь возвращаем его в пул
            if ptr.just_released and not getattr(ptr, '_pending_release_consumed', False):
                ptr._pending_release_consumed = True
            elif ptr.just_released:
                to_remove.append(uid)

            # Сбрасываем just_pressed только если оно уже пережило 1 кадр
            if ptr.just_pressed and getattr(ptr, '_pressed_consumed', False):
                ptr.just_pressed = False
                ptr._pressed_consumed = False
            elif ptr.just_pressed:
                ptr._pressed_consumed = True

        for uid in to_remove:
            ptr = self._state.pointers.pop(uid)
            ptr.active = False
            ptr.just_released = False
            ptr._pending_release_consumed = False

        # 2. Переносим накопленные события в текущий кадр (без создания новых объектов)
        self._state.just_pressed_keys.update(self._buf_just_pressed_keys)
        self._state.just_released_keys.update(self._buf_just_released_keys)
        self._state.scroll_y = self._buf_scroll_y

        self._buf_just_pressed_keys.clear()
        self._buf_just_released_keys.clear()
        self._buf_scroll_y = 0.0

        return self._state
