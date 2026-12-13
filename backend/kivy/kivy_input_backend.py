from input_kit.state import Pointer, InputState
from input_kit.input_backend import InputBackend
from kivy.core.window import Window

class KivyInputBackend(InputBackend):
    def __init__(self, max_pointers: int = 10) -> None:
        self._state = InputState()
        self._pointer_pool: list[Pointer] = [Pointer() for _ in range(max_pointers)]

    def _acquire_pointer(self, uid: int) -> Pointer | None:
        # Ищем уже занятый этим пальцем или первый свободный слот
        free_slot = None
        for ptr in self._pointer_pool:
            if ptr.active and ptr.id == uid:
                return ptr
            if not ptr.active and free_slot is None:
                free_slot = ptr
        return free_slot

    def feed_touch_down(self, touch) -> None:
        ptr = self._acquire_pointer(touch.uid)
        if not ptr:
            return  # Игнорируем 11-й одновременный палец

        # обновляем поля
        ptr.id = touch.uid
        ptr.x = touch.x
        ptr.y = Window.height - touch.y
        ptr.button = 1 if touch.button == 'right' else 0
        ptr.just_pressed = True
        ptr.just_released = False
        ptr.active = True

        self._state.pointers[touch.uid] = ptr

    def feed_touch_move(self, touch) -> None:
        ptr = self._state.pointers.get(touch.uid)
        if ptr:
            # Никаких новых объектов при движении мыши/пальца!
            ptr.x = touch.x
            ptr.y = Window.height - touch.y

    def feed_touch_up(self, touch) -> None:
        ptr = self._state.pointers.get(touch.uid)
        if ptr:
            ptr.x = touch.x
            ptr.y = Window.height - touch.y
            ptr.just_released = True

    def poll_state(self) -> InputState:
        # Очищаем отпущенные указатели в конце кадра
        # Собираем только ключи на удаление (обычно 0 или 1)
        to_remove = [uid for uid, ptr in self._state.pointers.items() if ptr.just_released]
        for uid in to_remove:
            ptr = self._state.pointers.pop(uid)
            ptr.active = False  # Возвращаем объект обратно в пул

        # У оставшихся сбрасываем флаг нового нажатия
        for ptr in self._state.pointers.values():
            ptr.just_pressed = False

        return self._state
