from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from game_kit.world import World

@dataclass(frozen=True)
class WorldCommand:
    """Базовая команда, поступающая в мир от игрока или ИИ."""

    team: int | str = 1

@dataclass(frozen=True, kw_only=True)
class WorldEvent:
    """Base immutable event emitted during a simulation tick."""

    target_team: int | str | None = None


@dataclass(frozen=True, kw_only=True)
class EntitySpawnedEvent(WorldEvent):
    entity_id: str = ''


@dataclass(frozen=True, kw_only=True)
class EntityDespawnedEvent(WorldEvent):
    entity_id: str = ''


@dataclass(frozen=True, kw_only=True)
class FogUpdatedEvent(WorldEvent):
    team: int | str = 1


@dataclass(frozen=True, kw_only=True)
class SelectionChangedEvent(WorldEvent):
    selected_ids: tuple[str, ...] = ()


@dataclass(frozen=True, kw_only=True)
class TileChangedEvent(WorldEvent):
    layer: str = ''
    row: int = 0
    col: int = 0


class EntityProtocol(Protocol):
    """Minimal contract required for an object to be managed by EntityRegistry."""

    entity_id: str
    kind: str
    team_id: int
    row: float
    col: float
    is_blocking: bool
    is_effect: bool
    destroyed: bool

    def update(self, dt: float, world: World) -> None:
        """Advance entity simulation state by ``dt`` seconds."""
        ...


class PathfinderProtocol(Protocol):
    """Contract for pluggable grid pathfinding implementations."""

    def find_path(
        self,
        start: tuple[int, int],
        goal: tuple[int, int],
        *,
        allow_diagonal: bool = True,
        ignore_entity_id: str | None = None,
    ) -> list[tuple[int, int]]:
        """Compute an ordered list of grid coordinates from ``start`` to ``goal``."""
        ...

__all__ = [
    "WorldCommand",
    "WorldEvent",
    "EntitySpawnedEvent",
    "EntityDespawnedEvent",
    "FogUpdatedEvent",
    "SelectionChangedEvent",
    "TileChangedEvent",
    "EntityProtocol",
    "PathfinderProtocol",
]
