from __future__ import annotations

from collections.abc import Iterator, MutableMapping
from dataclasses import dataclass, field
from itertools import count
from typing import Any

from math_kit import Collider2D, Collider3D, RigidBody, Transform

DIRTY_POS: int = 1
DIRTY_TRANSFORM: int = 2
DIRTY_ANIM: int = 4
DIRTY_VISUAL: int = 8
DIRTY_ALL: int = 15

_ENTITY_ID_COUNTER: count[int] = count(1)

# entity_type -> (selectable, group_selectable, z_layer, auto_remove)
ENTITY_TYPE_DEFAULTS: dict[str, tuple[bool, bool, int, bool]] = {
    "unit": (True, True, 20, False),
    "building": (True, False, 10, False),
    "resource": (True, False, 10, False),
    "item": (True, False, 15, False),
    "decoration": (False, False, 5, False),
    "effect": (False, False, 30, True),
}
_DEFAULT_TYPE_PRESET: tuple[bool, bool, int, bool] = (False, False, 0, False)


class _TrackedProps(MutableMapping[str, Any]):
    """Dictionary wrapper that marks its owner visually dirty upon any mutation."""

    __slots__ = ("_owner", "_data")

    def __init__(self, owner: GameObject, initial: dict[str, Any] | None = None) -> None:
        self._owner: GameObject = owner
        self._data: dict[str, Any] = dict(initial) if initial else {}

    def _notify(self) -> None:
        self._owner._mark_dirty(DIRTY_VISUAL)

    def __getitem__(self, key: str) -> Any:
        return self._data[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self._data[key] = value
        self._notify()

    def __delitem__(self, key: str) -> None:
        del self._data[key]
        self._notify()

    def __iter__(self) -> Iterator[str]:
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def __contains__(self, key: object) -> bool:
        return key in self._data

    def __repr__(self) -> str:
        return repr(self._data)

    def clear(self) -> None:
        if self._data:
            self._data.clear()
            self._notify()

    def pop(self, key: str, *args: Any) -> Any:
        had_key = key in self._data
        result = self._data.pop(key, *args)
        if had_key:
            self._notify()
        return result

    def popitem(self) -> tuple[str, Any]:
        result = self._data.popitem()
        self._notify()
        return result

    def setdefault(self, key: str, default: Any = None) -> Any:
        if key not in self._data:
            self._data[key] = default
            self._notify()
            return default
        return self._data[key]

    def update(self, *args: Any, **kwargs: Any) -> None:
        self._data.update(*args, **kwargs)
        self._notify()

    def copy(self) -> dict[str, Any]:
        return self._data.copy()


@dataclass(slots=True, kw_only=True)
class GameObject:
    """Base simulation entity independent of Kivy clock or UI widgets."""

    # --- Identity & Classification ---
    entity_id: str = field(default_factory=lambda: f"obj_{next(_ENTITY_ID_COUNTER)}")
    kind: str = "entity"
    entity_type: str = "unit"
    team: str | None = None
    team_id: int = 0
    tags: set[str] = field(default_factory=set)
    immune_tags: set[str] = field(default_factory=set)
    sounds: dict[str, Any] = field(default_factory=dict)

    # --- Selection & Layering ---
    z_layer: int | None = None
    selectable: bool | None = None
    group_selectable: bool | None = None
    is_3d: bool = False

    # --- Core Modules (Direct Composition) ---
    transform: Transform = field(default_factory=Transform)
    transform_start: Transform | None = None
    appearance: Any = None
    rigid_body: RigidBody | None = None
    collider: Collider2D | Collider3D | None = None
    facing: Any = None
    modifiers: Any = None
    slots: Any = None

    # --- Lifecycle ---
    age: float = 0.0
    lifetime: float | None = None
    max_lifetime: float | None = field(default=None, init=False)
    destroyed: bool = False
    auto_remove: bool | None = None

    # --- Internal backing slots ---
    _props: _TrackedProps = field(init=False, repr=False)
    _dirty_mask: int = field(default=DIRTY_ALL, init=False, repr=False)
    _view: Any = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        self.entity_id = str(self.entity_id)
        self.tags = set(self.tags) if self.tags else set()
        self.immune_tags = set(self.immune_tags) if self.immune_tags else set()
        self.sounds = dict(self.sounds) if isinstance(self.sounds, dict) else {}
        self._props = _TrackedProps(self)

        default_sel, default_group_sel, default_z, default_auto_remove = (
            ENTITY_TYPE_DEFAULTS.get(self.entity_type, _DEFAULT_TYPE_PRESET)
        )
        if self.selectable is None:
            self.selectable = default_sel
        if self.group_selectable is None:
            self.group_selectable = default_group_sel
        if self.z_layer is None:
            self.z_layer = default_z
        if self.auto_remove is None:
            self.auto_remove = True if self.lifetime is not None else default_auto_remove

        self.max_lifetime = self.lifetime
        self.is_3d = self.is_3d or isinstance(self.collider, Collider3D)

        self.transform.on_dirty = self._mark_dirty
        if self.transform_start is None:
            self.transform_start = Transform(
                translation=self.transform.position,
                rotation=self.transform.rotation,
                scale=self.transform.scale,
            )

        for module in (self.appearance, self.facing, self.slots, self.modifiers):
            if module is not None and hasattr(module, "on_attach"):
                module.on_attach(self)

        self._dirty_mask = DIRTY_ALL

    # --- Dirty flags management ---

    def _mark_dirty(self, mask: int) -> None:
        self._dirty_mask |= mask

    def consume_dirty(self, mask: int = DIRTY_ALL) -> int:
        active = self._dirty_mask & mask
        self._dirty_mask &= ~mask
        return active

    # --- Reactive props & layer ---

    @property
    def props(self) -> _TrackedProps:
        return self._props

    @props.setter
    def props(self, value: dict[str, Any] | None) -> None:
        self._props = _TrackedProps(self, value)
        self._mark_dirty(DIRTY_VISUAL)

    @property
    def layer(self) -> int:
        return self.z_layer  # type: ignore[return-value]

    @layer.setter
    def layer(self, value: int) -> None:
        if self.z_layer != value:
            self.z_layer = value
            self._mark_dirty(DIRTY_VISUAL)

    # --- Appearance proxy properties ---

    @property
    def state(self) -> str:
        return self.appearance.state if self.appearance is not None else "idle"

    @state.setter
    def state(self, value: str) -> None:
        if self.appearance is not None:
            self.appearance.state = value

    @property
    def visible(self) -> bool:
        return self.appearance.visible if self.appearance is not None else True

    @visible.setter
    def visible(self, value: bool) -> None:
        if self.appearance is not None:
            self.appearance.visible = value

    @property
    def playing(self) -> bool:
        return self.appearance.playing if self.appearance is not None else True

    @playing.setter
    def playing(self, value: bool) -> None:
        if self.appearance is not None:
            self.appearance.playing = value

    @property
    def tint_color(self) -> tuple[float, float, float, float]:
        return self.appearance.tint_color if self.appearance is not None else (1.0, 1.0, 1.0, 1.0)

    @tint_color.setter
    def tint_color(self, value: tuple[float, float, float, float]) -> None:
        if self.appearance is not None:
            self.appearance.tint_color = value

    @property
    def current_visual(self) -> Any:
        return getattr(self.appearance, "current_visual", None)

    @current_visual.setter
    def current_visual(self, value: Any) -> None:
        if self.appearance is not None and hasattr(self.appearance, "current_visual"):
            self.appearance.current_visual = value

    @property
    def flip_x(self) -> bool:
        return bool(getattr(self.appearance, "flip_x", False))

    @flip_x.setter
    def flip_x(self, value: bool) -> None:
        if self.appearance is not None and hasattr(self.appearance, "flip_x"):
            self.appearance.flip_x = value

    @property
    def flip_y(self) -> bool:
        return bool(getattr(self.appearance, "flip_y", False))

    @flip_y.setter
    def flip_y(self, value: bool) -> None:
        if self.appearance is not None and hasattr(self.appearance, "flip_y"):
            self.appearance.flip_y = value

    # --- Lifecycle & Simulation ---

    @property
    def life_progress(self) -> float:
        if self.max_lifetime is None or self.max_lifetime <= 0.0:
            return 0.0
        progress = self.age / self.max_lifetime
        return max(0.0, min(1.0, progress))

    def destroy(self) -> None:
        self.destroyed = True

    def on_lifetime_expired(self, world: Any = None) -> None:
        """Hook invoked once when `lifetime` reaches zero."""

    def on_destroy(self, world: Any = None) -> None:
        """Lifecycle hook invoked by the world right before removing the entity."""

    def _integrate_physics(self, dt: float) -> None:
        if self.rigid_body is None:
            return
        if self.is_3d:
            self.rigid_body.update_physics(self.transform, dt)
        else:
            self.rigid_body.update_physics_2d(self.transform, dt)

    def step(self, dt: float, world: Any = None) -> None:
        """Custom per-frame simulation behavior overridden by subclasses."""

    def update(self, dt: float, world: Any = None) -> None:
        if self.destroyed:
            return

        self.age += dt
        if self.lifetime is not None:
            self.lifetime -= dt
            if self.lifetime <= 0.0:
                self.lifetime = None
                self.on_lifetime_expired(world)
                if self.auto_remove:
                    self.destroy()
                    return

        self._integrate_physics(dt)

        if self.modifiers is not None and hasattr(self.modifiers, "update"):
            self.modifiers.update(self, dt, world)

        self.step(dt, world)

        if self.facing is not None:
            self.facing.update(self, dt, world)

        if self.appearance is not None:
            self.appearance.update(dt)

    # --- Transform convenience wrappers ---

    def reset_transform(self) -> None:
        if self.transform_start is not None:
            self.transform.set_pos(*self.transform_start.position)
            self.transform.set_rotation(*self.transform_start.rotation)
            self.transform.set_scale(*self.transform_start.scale)

    @property
    def angle(self) -> float:
        return self.transform.rz

    @angle.setter
    def angle(self, value: float) -> None:
        self.transform.rz = float(value)

    @property
    def scale_x(self) -> float:
        return self.transform.sx

    @scale_x.setter
    def scale_x(self, value: float) -> None:
        self.transform.sx = float(value)

    @property
    def scale_y(self) -> float:
        return self.transform.sy

    @scale_y.setter
    def scale_y(self, value: float) -> None:
        self.transform.sy = float(value)

    @property
    def scale(self) -> float:
        return (self.transform.sx + self.transform.sy) * 0.5

    @scale.setter
    def scale(self, value: float) -> None:
        s = float(value)
        self.transform.sx = s
        self.transform.sy = s

    @property
    def visuals(self) -> dict[str, Any]:
        return getattr(self.appearance, "visuals", {})
