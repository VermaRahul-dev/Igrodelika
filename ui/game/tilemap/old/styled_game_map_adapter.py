"""
StyledGameMapAdapter — base data & view-recycling adapter for StyledGameMap.

Supports arbitrary cell widgets (e.g. lightweight `UISprite`, `StyledLabel`, multi-layer
layouts) as well as virtualized overlay `GameObject` views (e.g. interactive `StyledSprite`),
O(1) single-cell invalidation, viewport-wide updates, and coalesced Dirty-Mask sync.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Iterable
import weakref

from kivy.uix.widget import Widget
from asset_kit.manager.asset_manager import AssetManager

from game_engine.worlds.tile_game_object import (
    DIRTY_ANIM,
    DIRTY_POS,
    DIRTY_TRANSFORM,
    DIRTY_VISUAL,
)

if TYPE_CHECKING:
    from game_engine.worlds.tile_game_object import GameObject


class StyledGameMapAdapter:
    """Base adapter providing cell views, object views, and data binding for StyledGameMap."""

    def __init__(self, rows: int = 0, cols: int = 0):
        self._rows: int = max(0, int(rows))
        self._cols: int = max(0, int(cols))
        self._asset_manager = AssetManager.default()
        self._map_ref: weakref.ref | None = None

    @property
    def game_map(self):
        return self._map_ref() if self._map_ref is not None else None

    def get_grid_size(self) -> tuple[int, int]:
        """Return (rows, cols) of the map."""
        return (self._rows, self._cols)

    def set_grid_size(self, rows: int, cols: int) -> None:
        self._rows = max(0, int(rows))
        self._cols = max(0, int(cols))
        self.notify_data_changed()

    # ------------------------------------------------------------------ #
    #  Tile Cell Views (e.g. lightweight UISprite)
    # ------------------------------------------------------------------ #

    def get_cell_type(self, row: int, col: int) -> str:
        """Return view pool key for cell (row, col)."""
        return 'default'

    def create_cell(self, cell_type: str) -> Widget:
        """Instantiate a reusable cell widget (`UISprite`, `StyledLabel`, `FloatLayout`, etc.)."""
        raise NotImplementedError("Subclasses must implement create_cell(cell_type)")

    def bind_cell(self, view: Widget, row: int, col: int, cell_size: float) -> None:
        """Populate `view` with data for (row, col). `cell_size` is current zoomed size in px."""
        raise NotImplementedError("Subclasses must implement bind_cell(view, row, col, cell_size)")

    def unbind_cell(self, view: Widget) -> None:
        """Optional cleanup before `view` goes back to the cell recycle pool."""

    # ------------------------------------------------------------------ #
    #  World GameObject Views (e.g. StyledSprite) & Dirty-Mask Sync
    # ------------------------------------------------------------------ #

    def get_visible_objects(
        self,
        r0: int,
        r1: int,
        c0: int,
        c1: int,
        margin: int = 2,
    ) -> Iterable[GameObject]:
        """Return `GameObject` instances that should be rendered inside the viewport."""
        return ()

    def get_object_pool_key(self, obj: GameObject) -> str:
        """Return view pool key for `obj` (defaults to `obj.kind`)."""
        return obj.kind

    def create_object_view(self, pool_key: str) -> Widget:
        """Instantiate a reusable sprite widget for a `GameObject` (e.g. `StyledSprite`)."""
        raise NotImplementedError("Subclasses must implement create_object_view(pool_key)")

    def bind_object_view(self, view: Widget, obj: GameObject) -> None:
        """One-time setup when `view` is acquired from the pool for `obj`."""

    def unbind_object_view(self, view: Widget, obj: GameObject | None = None) -> None:
        """Optional cleanup before `view` goes back to the object recycle pool."""

    def sync_object_view(
        self,
        view: Widget,
        obj: GameObject,
        cell_size: float,
        world_pos_fn: Callable[[float, float, float, float], tuple[float, float]],
    ) -> None:
        """Apply only the attribute groups accumulated in `obj._dirty_mask` during this frame."""
        mask = obj._dirty_mask
        if not mask:
            return

        if mask & DIRTY_POS:
            w_px = cell_size * obj.scale_x
            h_px = cell_size * obj.scale_y
            wx, wy = world_pos_fn(obj.row, obj.col, obj.scale_x, obj.scale_y)
            view.size = (w_px, h_px)
            view.pos = (wx, wy)

        if mask & DIRTY_TRANSFORM:
            if hasattr(view, 'angle'):
                view.angle = obj.angle
            if hasattr(view, 'flip_x'):
                view.flip_x = obj.flip_x
            if hasattr(view, 'flip_y'):
                view.flip_y = obj.flip_y

        if mask & (DIRTY_ANIM | DIRTY_VISUAL):
            asset = obj.current_asset
            if asset:
                is_anim = (
                    self._asset_manager is not None
                    and self._asset_manager.get_animation(asset) is not None
                )
                if is_anim:
                    if getattr(view, 'current_clip', None) != asset:
                        if hasattr(view, 'play'):
                            view.play(asset)
                        elif hasattr(view, 'current_clip'):
                            view.current_clip = asset
                    if hasattr(view, 'playing') and view.playing != obj.playing:
                        view.playing = obj.playing
                else:
                    if getattr(view, 'current_clip', ''):
                        if hasattr(view, 'clear_animation'):
                            view.clear_animation()
                        elif hasattr(view, 'stop'):
                            view.stop()
                    if hasattr(view, 'asset') and view.asset != asset:
                        view.asset = asset

            if hasattr(view, 'tint_color'):
                view.tint_color = obj.tint_color
            view.opacity = 1.0 if obj.visible else 0.0
            
        obj._dirty_mask = 0

    # ------------------------------------------------------------------ #
    #  Map Invalidation Notifications
    # ------------------------------------------------------------------ #

    def notify_data_changed(self) -> None:
        gm = self.game_map
        if gm is not None:
            gm.notify_data_changed()

    def notify_cell_changed(self, row: int, col: int) -> None:
        gm = self.game_map
        if gm is not None:
            gm.notify_cell_changed(row, col)

    def notify_cells_changed(self, cells: Iterable[tuple[int, int]]) -> None:
        gm = self.game_map
        if gm is not None:
            gm.notify_cells_changed(cells)

    def notify_viewport_changed(self) -> None:
        gm = self.game_map
        if gm is not None:
            gm.notify_viewport_changed()
