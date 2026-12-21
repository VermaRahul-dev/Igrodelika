from __future__ import annotations

from collections.abc import Callable
from typing import Any

DIRTY_ANIM: int = 4
DIRTY_VISUAL: int = 8


class Appearance:
    """Base visual state module shared by 2D and 3D entities."""

    __slots__ = (
        "_state",
        "_tint_color",
        "_visible",
        "_playing",
        "on_dirty",
    )

    def __init__(
        self,
        *,
        state: str = "idle",
        tint_color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        visible: bool = True,
        playing: bool = True,
        on_dirty: Callable[[int], None] | None = None,
    ) -> None:
        self._state: str = str(state).lower()
        self._tint_color: tuple[float, float, float, float] = (
            float(tint_color[0]),
            float(tint_color[1]),
            float(tint_color[2]),
            float(tint_color[3]) if len(tint_color) >= 4 else 1.0,
        )
        self._visible: bool = bool(visible)
        self._playing: bool = bool(playing)
        self.on_dirty: Callable[[int], None] | None = on_dirty

    def _mark_dirty(self, mask: int) -> None:
        if self.on_dirty is not None:
            self.on_dirty(mask)

    def on_attach(self, owner: Any) -> None:
        self.on_dirty = owner._mark_dirty

    # --- Reactive common properties ---

    @property
    def state(self) -> str:
        return self._state

    @state.setter
    def state(self, value: str) -> None:
        normalized = str(value).lower()
        if self._state != normalized:
            self._state = normalized
            self._mark_dirty(DIRTY_ANIM)
            self._on_state_changed()

    def _on_state_changed(self) -> None:
        """Hook overridden by subclasses when `state` changes."""

    @property
    def tint_color(self) -> tuple[float, float, float, float]:
        return self._tint_color

    @tint_color.setter
    def tint_color(self, value: tuple[float, float, float, float]) -> None:
        if self._tint_color != value:
            self._tint_color = value
            self._mark_dirty(DIRTY_VISUAL)

    @property
    def visible(self) -> bool:
        return self._visible

    @visible.setter
    def visible(self, value: bool) -> None:
        val = bool(value)
        if self._visible != val:
            self._visible = val
            self._mark_dirty(DIRTY_VISUAL)

    @property
    def playing(self) -> bool:
        return self._playing

    @playing.setter
    def playing(self, value: bool) -> None:
        val = bool(value)
        if self._playing != val:
            self._playing = val
            self._mark_dirty(DIRTY_ANIM)

    def update(self, dt: float) -> None:
        """Advance time-dependent visual state (overridden by animated subclasses)."""
