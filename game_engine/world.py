from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Iterable, Iterator, Protocol, Sequence
from .protocols import *
from .teams import *
from .selection import *
from .registry import *
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class WorldCommand:
    """Базовая команда, поступающая в мир от игрока или ИИ."""
    team: int | str = 1


class World(ABC):
    """Базовый автономный игровой мир (отвязан от Kivy и рендерера)."""

    def __init__(self, team_count: int = 2) -> None:
        self.time: float = 0.0
        self.time_scale: float = 1.0
        self.paused: bool = False

        self.teams = TeamManager(team_count=team_count)
        self.selection = SelectionManager()
        self.entities = EntityRegistry()

        self._commands: list[WorldCommand] = list()
        self._events: list[Any] = list()
        self._listeners: dict[type, list[Callable[[Any], None]]] = defaultdict(list)

    def send_command(self, command: WorldCommand) -> None:
        """Поставить команду в очередь на исполнение в ближайшем тике."""
        self._commands.append(command)

    def on(self, event_type: type, handler: Callable[[Any], None]) -> Callable[[Any], None]:
        """Подписать функцию или лямбду на конкретный класс события."""
        self._listeners[event_type].append(handler)
        return handler

    def off(self, event_type: type, handler: Callable[[Any], None]) -> None:
        handlers = self._listeners.get(event_type)
        if handlers and handler in handlers:
            handlers.remove(handler)

    def tick(self, dt: float) -> None:
        if self.paused or not (dt > 0.0):
            return
        scaled_dt = dt * self.time_scale
        self.time += scaled_dt

        # 1. Исполняем все команды, пришедшие за кадр
        if self._commands:
            cmds, self._commands = self._commands, list()
            for cmd in cmds:
                self.handle_command(cmd)

        # 2. Шаг симуляции мира
        self.update(scaled_dt)

        # 3. Забираем и очищаем накопившиеся события перед рассылкой
        events = self.drain_events()
        for ev in events:
            for cls in type(ev).__mro__:
                for handler in self._listeners.get(cls, ()):
                    handler(ev)

    def handle_command(self, command: WorldCommand) -> None:
        """Переопределяется в конкретных мирах (TileWorld, MinesweeperWorld)."""

    @abstractmethod
    def update(self, dt: float) -> None:
        """Основной шаг симуляции мира."""

    def emit(self, event: Any) -> None:
        self._events.append(event)

    def drain_events(self) -> list[Any]:
        events, self._events = self._events, list()
        return events
