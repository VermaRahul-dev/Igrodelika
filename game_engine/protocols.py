from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from game_engine.world import World


@dataclass(frozen=True)
class WorldEvent:
    """Base immutable event emitted during a simulation tick."""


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
