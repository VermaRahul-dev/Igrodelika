from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from .appearance import DIRTY_VISUAL, Appearance


class Appearance2D(Appearance):
    """2D sprite, state-map, overlay layers, and flip state module."""

    __slots__ = (
        "visuals",
        "overlay_layers",
        "_current_visual",
        "_flip_x",
        "_flip_y",
    )

    def __init__(
        self,
        *,
        visuals: dict[str, Any] | None = None,
        overlay_layers: Iterable[Any] | None = None,
        current_visual: Any = None,
        flip_x: bool = False,
        flip_y: bool = False,
        state: str = "idle",
        tint_color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        visible: bool = True,
        playing: bool = True,
        on_dirty: Callable[[int], None] | None = None,
    ) -> None:
        super().__init__(
            state=state,
            tint_color=tint_color,
            visible=visible,
            playing=playing,
            on_dirty=on_dirty,
        )
        self.visuals: dict[str, Any] = (
            {str(k).lower(): v for k, v in visuals.items()} if visuals else {}
        )
        self.overlay_layers: list[Any] = list(overlay_layers) if overlay_layers else []
        self._current_visual: Any = current_visual
        self._flip_x: bool = bool(flip_x)
        self._flip_y: bool = bool(flip_y)

        if self._current_visual is None:
            self._sync_active_visual()

    def _on_state_changed(self) -> None:
        self._sync_active_visual()

    def _sync_active_visual(self) -> None:
        """Compose `current_visual` from `visuals[state]` and `overlay_layers`."""
        base_asset = self.visuals.get(self._state)
        if base_asset is None and self.visuals:
            base_asset = self.visuals.get("default")

        if self.overlay_layers:
            layers: list[Any] = []
            if base_asset is not None:
                if isinstance(base_asset, list):
                    layers.extend(base_asset)
                else:
                    layers.append(base_asset)
            layers.extend(self.overlay_layers)
            composed: Any = layers
        else:
            composed = base_asset

        if self._current_visual != composed:
            self._current_visual = composed
            self._mark_dirty(DIRTY_VISUAL)

    # --- Visuals & Overlay management ---

    def set_visual(self, state: str, asset_spec: Any) -> None:
        """Assign or replace an asset specification for a given state."""
        normalized = str(state).lower()
        self.visuals[normalized] = asset_spec
        if normalized == self._state or (
            normalized == "default" and self._state not in self.visuals
        ):
            self._sync_active_visual()

    def set_overlays(self, layers: Iterable[Any]) -> None:
        """Replace all overlay layers and refresh active visual."""
        self.overlay_layers = list(layers)
        self._sync_active_visual()

    def add_overlay(self, layer_spec: Any) -> None:
        """Append an overlay layer if not already present."""
        if layer_spec not in self.overlay_layers:
            self.overlay_layers.append(layer_spec)
            self._sync_active_visual()

    def remove_overlay(self, layer_spec: Any) -> bool:
        """Remove an overlay layer if present and refresh active visual."""
        if layer_spec in self.overlay_layers:
            self.overlay_layers.remove(layer_spec)
            self._sync_active_visual()
            return True
        return False

    # --- Reactive 2D properties ---

    @property
    def current_visual(self) -> Any:
        return self._current_visual

    @current_visual.setter
    def current_visual(self, value: Any) -> None:
        if self._current_visual != value:
            self._current_visual = value
            self._mark_dirty(DIRTY_VISUAL)

    @property
    def flip_x(self) -> bool:
        return self._flip_x

    @flip_x.setter
    def flip_x(self, value: bool) -> None:
        val = bool(value)
        if self._flip_x != val:
            self._flip_x = val
            self._mark_dirty(DIRTY_VISUAL)

    @property
    def flip_y(self) -> bool:
        return self._flip_y

    @flip_y.setter
    def flip_y(self, value: bool) -> None:
        val = bool(value)
        if self._flip_y != val:
            self._flip_y = val
            self._mark_dirty(DIRTY_VISUAL)
