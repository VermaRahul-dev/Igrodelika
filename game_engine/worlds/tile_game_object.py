from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from game_engine.game_object import GameObject
from math_kit import Collider2D


class TileGameObject(GameObject):
    """Grid-based entity supporting discrete Sokoban-style movement and smooth interpolation."""

    __slots__ = (
        "tile_size",
        "move_speed",
        "solid",
        "pushable",
        "_is_moving_grid",
        "_target_row",
        "_target_col",
        "_held_dir",
        "_buffered_dir",
        "on_bump",
        "on_push",
    )

    def __init__(
        self,
        row: float = 0.0,
        col: float = 0.0,
        *,
        tile_size: float = 1.0,
        move_speed: float = 5.0,
        solid: bool = True,
        pushable: bool = False,
        on_bump: Callable[[TileGameObject, int, int, Any], None] | None = None,
        on_push: Callable[[TileGameObject, TileGameObject, int, int, Any], bool] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.tile_size: float = float(tile_size)
        self.move_speed: float = float(move_speed)
        self.solid: bool = solid
        self.pushable: bool = pushable

        self.transform.tx = float(col) * self.tile_size
        self.transform.ty = float(row) * self.tile_size

        self._is_moving_grid: bool = False
        self._target_row: float = float(row)
        self._target_col: float = float(col)
        self._held_dir: tuple[int, int] | None = None
        self._buffered_dir: tuple[int, int] | None = None

        self.on_bump: Callable[[TileGameObject, int, int, Any], None] | None = on_bump
        self.on_push: Callable[[TileGameObject, TileGameObject, int, int, Any], bool] | None = (
            on_push
        )

        if self.collider is None:
            self.collider = Collider2D(
                shape="rect",
                width=self.tile_size,
                height=self.tile_size,
            )

    # --- Backward-compatible grid coordinates ---

    @property
    def row(self) -> float:
        """Grid row coordinate synchronized with `transform.ty`."""
        return self.transform.ty / self.tile_size

    @row.setter
    def row(self, value: float) -> None:
        self.transform.ty = float(value) * self.tile_size

    @property
    def col(self) -> float:
        """Grid column coordinate synchronized with `transform.tx`."""
        return self.transform.tx / self.tile_size

    @col.setter
    def col(self, value: float) -> None:
        self.transform.tx = float(value) * self.tile_size

    # --- Backward-compatible transform wrappers ---

    @property
    def angle(self) -> float:
        """Rotation angle around Z axis in degrees."""
        return self.transform.rz

    @angle.setter
    def angle(self, value: float) -> None:
        self.transform.rz = float(value)

    @property
    def scale_x(self) -> float:
        """Horizontal scale factor."""
        return self.transform.sx

    @scale_x.setter
    def scale_x(self, value: float) -> None:
        self.transform.sx = float(value)

    @property
    def scale_y(self) -> float:
        """Vertical scale factor."""
        return self.transform.sy

    @scale_y.setter
    def scale_y(self, value: float) -> None:
        self.transform.sy = float(value)

    @property
    def scale(self) -> float:
        """Uniform scale factor (average of `sx` and `sy`)."""
        return (self.transform.sx + self.transform.sy) * 0.5

    @scale.setter
    def scale(self, value: float) -> None:
        s = float(value)
        self.transform.sx = s
        self.transform.sy = s

    def get_world_polygon(self) -> np.ndarray:
        """Compute world-space vertices via `Collider2D` and `Transform`."""
        if isinstance(self.collider, Collider2D):
            return self.collider.get_world_polygon(self.transform)
        half = 0.5 * self.tile_size
        cx, cy = self.transform.tx, self.transform.ty
        return np.array(
            [
                [cx - half, cy - half],
                [cx + half, cy - half],
                [cx + half, cy + half],
                [cx - half, cy + half],
            ],
            dtype=np.float32,
        )
