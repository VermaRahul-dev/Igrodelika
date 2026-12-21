from __future__ import annotations

from collections.abc import Iterator, MutableMapping
from dataclasses import dataclass
from typing import Any

DIRTY_VISUAL_BIT: int = 8

@dataclass(slots=True)
class VisualSlot:
    """Lightweight visual attachment descriptor bound to a parent entity."""

    current_visual: Any = None
    angle: float | None = None
    offset: tuple[float, float] = (0.0, 0.0)
    scale: float = 1.0
    tint_color: tuple[float, float, float, float] | None = None
    flip_x: bool | None = None
    flip_y: bool | None = None
    visible: bool = True
    z_order: int = 0

    @classmethod
    def from_spec(cls, spec: Any) -> VisualSlot:
        if isinstance(spec, cls):
            return spec
        if isinstance(spec, dict):
            vis = spec.get("visual") if "visual" in spec else spec
            off = spec.get("offset", (0.0, 0.0))
            raw_tint = spec.get("tint_color") or spec.get("tint")
            tint = (
                tuple(float(v) for v in raw_tint[:4])  # type: ignore[assignment]
                if isinstance(raw_tint, (list, tuple)) and len(raw_tint) >= 4
                else None
            )
            return cls(
                current_visual=vis,
                angle=float(spec["angle"]) if "angle" in spec and spec["angle"] is not None else None,
                offset=(float(off[0]), float(off[1])),
                scale=float(spec.get("scale", 1.0)),
                tint_color=tint,
                flip_x=bool(spec["flip_x"]) if "flip_x" in spec else None,
                flip_y=bool(spec["flip_y"]) if "flip_y" in spec else None,
                visible=bool(spec.get("visible", True)),
                z_order=int(spec.get("z_order", 0)),
            )
        return cls(current_visual=spec)

class VisualSlots(MutableMapping[str, VisualSlot]):
    """Component managing named visual attachment slots on a GameObject."""

    __slots__ = ("_owner", "_slots")

    def __init__(self, initial: dict[str, Any] | None = None) -> None:
        self._owner: Any = None
        self._slots: dict[str, VisualSlot] = {}
        if isinstance(initial, dict):
            for name, spec in initial.items():
                if spec is not None:
                    self._slots[str(name)] = VisualSlot.from_spec(spec)

    @property
    def slots(self) -> dict[str, VisualSlot]:
        return self._slots

    # --- Mapping interface ---

    def __getitem__(self, key: str) -> VisualSlot:
        return self._slots[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self.set(key, value)

    def __delitem__(self, key: str) -> None:
        if not self.remove(key):
            raise KeyError(key)

    def __iter__(self) -> Iterator[str]:
        return iter(self._slots)

    def __len__(self) -> int:
        return len(self._slots)

    def __contains__(self, key: object) -> bool:
        return key in self._slots

    # --- Lifecycle & dirty notification ---

    def _notify_dirty(self) -> None:
        if self._owner is not None:
            mark = getattr(self._owner, "_mark_dirty", None)
            if callable(mark):
                mark(DIRTY_VISUAL_BIT)

    def on_attach(self, owner: Any) -> None:
        self._owner = owner
        self._notify_dirty()

    def on_detach(self, owner: Any) -> None:
        self._owner = None

    # --- Slot manipulation API ---

    def get(self, name: str, default: Any = None) -> VisualSlot | Any:
        return self._slots.get(str(name), default)

    def set(self, name: str, spec: Any, **overrides: Any) -> VisualSlot:
        key = str(name)
        slot = VisualSlot.from_spec(spec)
        for attr, val in overrides.items():
            if hasattr(slot, attr):
                setattr(slot, attr, val)
        self._slots[key] = slot
        self._notify_dirty()
        return slot

    def remove(self, name: str) -> bool:
        if self._slots.pop(str(name), None) is not None:
            self._notify_dirty()
            return True
        return False

    def clear(self) -> None:
        if self._slots:
            self._slots.clear()
            self._notify_dirty()

    def set_angle(self, name: str, angle: float | None) -> None:
        slot = self._slots.get(str(name))
        if slot is not None and slot.angle != angle:
            slot.angle = angle
            self._notify_dirty()

    def set_visible(self, name: str, visible: bool) -> None:
        slot = self._slots.get(str(name))
        if slot is not None and slot.visible != visible:
            slot.visible = visible
            self._notify_dirty()
