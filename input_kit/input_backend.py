from abc import ABC, abstractmethod
from .state import InputState

class InputBackend(ABC):
    @abstractmethod
    def poll_state(self) -> InputState:
        """Возвращает актуальный снимок ввода за текущий кадр и сбрасывает разовые флаги."""
        pass
