from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any


class PathFollower:
    """Moves an entity smoothly along a sequence of 2D world waypoints `(x, y)`."""

    __slots__ = (
        "speed",
        "waypoints",
        "on_arrive",
        "on_waypoint",
    )

    def __init__(
        self,
        speed: float = 4.0,
        *,
        on_arrive: Callable[[Any], None] | None = None,
        on_waypoint: Callable[[Any, tuple[float, float]], None] | None = None,
    ) -> None:
        self.speed: float = float(speed)
        self.waypoints: list[tuple[float, float]] = []
        self.on_arrive: Callable[[Any], None] | None = on_arrive
        self.on_waypoint: Callable[[Any, tuple[float, float]], None] | None = on_waypoint

    @property
    def is_moving(self) -> bool:
        """Return True while there are remaining waypoints in the queue."""
        return bool(self.waypoints)

    @property
    def current_target(self) -> tuple[float, float] | None:
        """Return the next `(x, y)` waypoint or None if idle."""
        return self.waypoints[0] if self.waypoints else None

    def set_path(
        self,
        path: Iterable[tuple[float, float]],
        *,
        on_arrive: Callable[[Any], None] | None = None,
    ) -> None:
        """Assign a new sequence of `(x, y)` waypoints and optional arrival callback."""
        self.waypoints = [(float(x), float(y)) for x, y in path]
        if on_arrive is not None:
            self.on_arrive = on_arrive

    def clear(self) -> None:
        """Halt movement and clear all queued waypoints."""
        self.waypoints.clear()

    def update(self, owner: Any, dt: float, world: Any = None) -> None:
        if not self.waypoints or dt <= 0.0:
            return

        effective_speed = self.get_effective_speed(owner, world)
        remaining_step = effective_speed * float(dt)

        while self.waypoints and remaining_step > 1e-7:
            tx, ty = self.waypoints[0]
            dist_before = (
                (tx - owner.transform.tx) ** 2 + (ty - owner.transform.ty) ** 2
            ) ** 0.5

            if owner.transform.step_towards_2d(tx, ty, remaining_step):
                reached = self.waypoints.pop(0)
                remaining_step = max(0.0, remaining_step - dist_before)
                if callable(self.on_waypoint):
                    self.on_waypoint(owner, reached)
            else:
                break

        if not self.waypoints and callable(self.on_arrive):
            cb = self.on_arrive
            self.on_arrive = None
            cb(owner)

    def get_effective_speed(self, owner: Any, world: Any) -> float:
        """Hook for subclasses (e.g. GridNavigator) to scale speed by terrain cost."""
        return self.speed
