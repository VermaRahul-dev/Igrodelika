from __future__ import annotations

from collections.abc import Iterable, Iterator, MutableMapping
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


class GameObject:
    """Base simulation entity independent of Kivy clock or UI widgets."""

    __slots__ = (
        "entity_id",
        "kind",
        "entity_type",
        "team",
        "team_id",
        "tags",
        "immune_tags",
        "_props",
        "z_layer",
        "selectable",
        "group_selectable",
        "is_3d",
        "transform",
        "rigid_body",
        "collider",
        "_state",
        "assets",
        "overlay_layers",
        "_current_asset",
        "_tint_color",
        "_visible",
        "_playing",
        "_flip_x",
        "_flip_y",
        "_dirty_mask",
        "_view",
        "age",
        "lifetime",
        "max_lifetime",
        "destroyed",
        "auto_remove",
        "_components",
    )

    def __init__(
        self,
        *,
        entity_id: int | str | None = None,
        kind: str = "entity",
        entity_type: str = "unit",
        team: str | None = None,
        team_id: int = 0,
        tags: Iterable[str] | None = None,
        immune_tags: Iterable[str] | None = None,
        props: dict[str, Any] | None = None,
        z_layer: int | None = None,
        selectable: bool | None = None,
        group_selectable: bool | None = None,
        is_3d: bool = False,
        transform: Transform | None = None,
        rigid_body: RigidBody | None = None,
        collider: Collider2D | Collider3D | None = None,
        state: str = "idle",
        assets: dict[str, Any] | None = None,
        overlay_layers: list[Any] | None = None,
        current_asset: Any = None,
        tint_color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        visible: bool = True,
        playing: bool = True,
        flip_x: bool = False,
        flip_y: bool = False,
        lifetime: float | None = None,
        auto_remove: bool | None = None,
        components: list | None = None,
    ) -> None:
        self.entity_id: str = (
            f"obj_{next(_ENTITY_ID_COUNTER)}" if entity_id is None else str(entity_id)
        )
        self.kind: str = kind
        self.entity_type: str = entity_type
        self.team: str | None = team
        self.team_id: int = team_id
        self.tags: set[str] = set(tags) if tags else set()
        self.immune_tags: set[str] = set(immune_tags) if immune_tags else set()
        self._props: _TrackedProps = _TrackedProps(self, props)
        self._components = components

        default_sel, default_group_sel, default_z, default_auto_remove = (
            ENTITY_TYPE_DEFAULTS.get(entity_type, _DEFAULT_TYPE_PRESET)
        )
        self.selectable: bool = default_sel if selectable is None else selectable
        self.group_selectable: bool = (
            default_group_sel if group_selectable is None else group_selectable
        )
        self.z_layer: int = default_z if z_layer is None else z_layer
        self.is_3d: bool = is_3d or isinstance(collider, Collider3D)

        if transform is None:
            self.transform: Transform = Transform(on_dirty=self._on_transform_dirty)
        else:
            transform.on_dirty = self._on_transform_dirty
            self.transform = transform

        self.rigid_body: RigidBody | None = rigid_body
        self.collider: Collider2D | Collider3D | None = collider

        self._state: str = state.lower()
        self.assets: dict[str, Any] = (
            {str(k).lower(): v for k, v in assets.items()} if assets else {}
        )
        self.overlay_layers: list[Any] = list(overlay_layers) if overlay_layers else []
        self._current_asset: Any = current_asset
        self._tint_color: tuple[float, float, float, float] = tint_color
        self._visible: bool = visible
        self._playing: bool = playing
        self._flip_x: bool = flip_x
        self._flip_y: bool = flip_y

        self._dirty_mask: int = DIRTY_ALL
        self._view: Any = None

        self.age: float = 0.0
        self.lifetime: float | None = lifetime
        self.max_lifetime: float | None = lifetime
        self.destroyed: bool = False
        if auto_remove is not None:
            self.auto_remove: bool = auto_remove
        elif lifetime is not None:
            self.auto_remove = True
        else:
            self.auto_remove = default_auto_remove

        if self._current_asset is None:
            self._sync_active_asset()

    # --- Dirty flags management ---

    def _on_transform_dirty(self, mask: int) -> None:
        """Propagate transform dirty bits into entity dirty mask."""
        self._dirty_mask |= mask

    def _mark_dirty(self, mask: int) -> None:
        """Set specified dirty bits on the entity."""
        self._dirty_mask |= mask

    def consume_dirty(self, mask: int = DIRTY_ALL) -> int:
        """Return active dirty bits from `mask` and clear them."""
        active = self._dirty_mask & mask
        self._dirty_mask &= ~mask
        return active

    # --- Active asset and overlay management ---

    def _sync_active_asset(self) -> None:
        """Compose `current_asset` from `assets[state]` and `overlay_layers`."""
        base_asset = self.assets.get(self._state)
        if base_asset is None and self.assets:
            base_asset = self.assets.get("idle")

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

        if self._current_asset != composed:
            self._current_asset = composed
            self._mark_dirty(DIRTY_VISUAL)

    def set_asset(self, state: str, asset_spec: Any) -> None:
        """Assign or replace an asset specification for a given state."""
        normalized = state.lower()
        self.assets[normalized] = asset_spec
        if normalized == self._state or (
            normalized == "idle" and self._state not in self.assets
        ):
            self._sync_active_asset()

    def set_overlays(self, layers: Iterable[Any]) -> None:
        """Replace all overlay layers and refresh active asset."""
        self.overlay_layers = list(layers)
        self._sync_active_asset()

    def add_overlay(self, layer_spec: Any) -> None:
        """Append an overlay layer if not already present."""
        if layer_spec not in self.overlay_layers:
            self.overlay_layers.append(layer_spec)
            self._sync_active_asset()

    def remove_overlay(self, layer_spec: Any) -> bool:
        """Remove an overlay layer if present and refresh active asset."""
        if layer_spec in self.overlay_layers:
            self.overlay_layers.remove(layer_spec)
            self._sync_active_asset()
            return True
        return False

    # --- Reactive visual and metadata properties ---

    @property
    def props(self) -> _TrackedProps:
        return self._props

    @props.setter
    def props(self, value: dict[str, Any]) -> None:
        self._props = _TrackedProps(self, value)
        self._mark_dirty(DIRTY_VISUAL)

    @property
    def layer(self) -> int:
        return self.z_layer

    @layer.setter
    def layer(self, value: int) -> None:
        if self.z_layer != value:
            self.z_layer = value
            self._mark_dirty(DIRTY_VISUAL)

    @property
    def state(self) -> str:
        return self._state

    @state.setter
    def state(self, value: str) -> None:
        normalized = value.lower()
        if self._state != normalized:
            self._state = normalized
            self._mark_dirty(DIRTY_ANIM)
            self._sync_active_asset()

    @property
    def current_asset(self) -> Any:
        return self._current_asset

    @current_asset.setter
    def current_asset(self, value: Any) -> None:
        if self._current_asset != value:
            self._current_asset = value
            self._mark_dirty(DIRTY_VISUAL)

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
        if self._visible != value:
            self._visible = value
            self._mark_dirty(DIRTY_VISUAL)

    @property
    def playing(self) -> bool:
        return self._playing

    @playing.setter
    def playing(self, value: bool) -> None:
        if self._playing != value:
            self._playing = value
            self._mark_dirty(DIRTY_ANIM)

    @property
    def flip_x(self) -> bool:
        return self._flip_x

    @flip_x.setter
    def flip_x(self, value: bool) -> None:
        if self._flip_x != value:
            self._flip_x = value
            self._mark_dirty(DIRTY_VISUAL)

    @property
    def flip_y(self) -> bool:
        return self._flip_y

    @flip_y.setter
    def flip_y(self, value: bool) -> None:
        if self._flip_y != value:
            self._flip_y = value
            self._mark_dirty(DIRTY_VISUAL)

    # --- Lifecycle ---

    @property
    def life_progress(self) -> float:
        """Return normalized elapsed lifetime in range [0.0, 1.0]."""
        if self.max_lifetime is None or self.max_lifetime <= 0.0:
            return 0.0
        progress = self.age / self.max_lifetime
        if progress <= 0.0:
            return 0.0
        if progress >= 1.0:
            return 1.0
        return progress

    def destroy(self) -> None:
        """Mark the entity for removal at the end of the simulation tick."""
        self.destroyed = True

    def on_lifetime_expired(self, world: Any = None) -> None:
        """Hook invoked once when `lifetime` reaches zero."""

    def on_destroy(self, world: Any = None) -> None:
        """Lifecycle hook invoked by the world right before removing the entity."""

    # --- Simulation loop ---

    def _integrate_physics(self, dt: float) -> None:
        """Advance attached rigid body kinematics using 2D or 3D solver."""
        if self.rigid_body is None:
            return
        if self.is_3d:
            self.rigid_body.update_physics(self.transform, dt)
        else:
            self.rigid_body.update_physics_2d(self.transform, dt)

    def step(self, dt: float, world: Any = None) -> None:
        """Custom per-frame simulation behavior overridden by subclasses."""

    def update(self, dt: float, world: Any = None) -> None:
        """Advance entity lifetime, physics, and custom simulation logic by `dt` seconds."""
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

        if self._components:
            for comp in tuple(self._components.values()):
                updater = getattr(comp, "update", None)
                if callable(updater):
                    updater(self, dt, world)

        self.step(dt, world)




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



    #-----------------------------------------------------


    def add_component(self, component: Any) -> Any:
        self._components[type(component)] = component
        on_attach = getattr(component, "on_attach", None)
        if callable(on_attach):
            on_attach(self)
        return component

    def get_component(self, comp_type: type[Any]) -> Any | None:
        return self._components.get(comp_type)

    def remove_component(self, comp_type: type[Any]) -> Any | None:
        comp = self._components.pop(comp_type, None)
        if comp is not None:
            on_detach = getattr(comp, "on_detach", None)
            if callable(on_detach):
                on_detach(self)
        return comp

    #------------------------------------------------------------------
    #
    #------------------------------------------------------------------
    @classmethod
    def from_spec(cls, spec: dict[str, Any], **overrides: Any) -> GameObject:
        """Instantiate a GameObject from a normalized prefab/manifest dictionary."""
        cfg: dict[str, Any] = dict(spec)
        if overrides:
            cfg.update(overrides)

        entity_type = str(cfg.get("entity_type") or "unit").strip().lower()
        is_3d = bool(cfg.get("is_3d", False))

        # Build optional RigidBody from 'rigid_body' or 'physics' sub-dict
        rb: RigidBody | None = None
        rb_cfg = cfg.get("rigid_body") or cfg.get("physics")
        if isinstance(rb_cfg, dict):
            rb = RigidBody(
                mass=float(rb_cfg.get("mass", 1.0)),
                gravity=float(rb_cfg.get("gravity", 0.0)),
                drag=float(rb_cfg.get("drag", 0.0)),
                angular_drag=float(rb_cfg.get("angular_drag", 0.0)),
                max_speed=rb_cfg.get("max_speed"),
            )

        # Build optional Collider2D / Collider3D from 'collider' sub-dict
        col_obj: Collider2D | Collider3D | None = None
        col_cfg = cfg.get("collider")
        if isinstance(col_cfg, dict):
            shape = str(col_cfg.get("shape") or ("aabb" if is_3d else "rect")).strip().lower()
            is_trigger = bool(col_cfg.get("is_trigger", False))
            if is_3d or shape in ("sphere", "aabb"):
                is_3d = True
                offset3 = tuple(col_cfg.get("offset", (0.0, 0.0, 0.0)))
                if shape == "sphere":
                    col_obj = Collider3D.sphere(
                        radius=float(col_cfg.get("radius", 0.5)),
                        offset=offset3,  # type: ignore[arg-type]
                        is_trigger=is_trigger,
                    )
                else:
                    size3 = tuple(col_cfg.get("size", (1.0, 1.0, 1.0)))
                    col_obj = Collider3D.aabb(
                        size=size3,  # type: ignore[arg-type]
                        offset=offset3,  # type: ignore[arg-type]
                        is_trigger=is_trigger,
                    )
            else:
                offset2 = tuple(col_cfg.get("offset", (0.0, 0.0)))
                if shape == "circle":
                    col_obj = Collider2D.circle(
                        radius=float(col_cfg.get("radius", 0.5)),
                        offset=offset2,  # type: ignore[arg-type]
                        is_trigger=is_trigger,
                    )
                elif shape == "polygon" and col_cfg.get("vertices") is not None:
                    col_obj = Collider2D.polygon(
                        vertices=col_cfg["vertices"],
                        offset=offset2,  # type: ignore[arg-type]
                        is_trigger=is_trigger,
                        concave=bool(col_cfg.get("concave", False)),
                    )
                else:
                    col_obj = Collider2D.rect(
                        width=float(col_cfg.get("width", 1.0)),
                        height=float(col_cfg.get("height", 1.0)),
                        offset=offset2,  # type: ignore[arg-type]
                        is_trigger=is_trigger,
                    )

        raw_tint = cfg.get("tint_color")
        tint = (
            tuple(float(c) for c in raw_tint)  # type: ignore[assignment]
            if isinstance(raw_tint, (list, tuple)) and len(raw_tint) == 4
            else (1.0, 1.0, 1.0, 1.0)
        )

        obj = cls(
            entity_id=cfg.get("entity_id") or cfg.get("id"),
            kind=str(cfg.get("kind") or cfg.get("name") or "entity"),
            entity_type=entity_type,
            team=cfg.get("team"),
            team_id=int(cfg.get("team_id", 0)),
            tags=cfg.get("tags"),
            immune_tags=cfg.get("immune_tags"),
            props=cfg.get("props"),
            z_layer=cfg.get("z_layer"),
            selectable=cfg.get("selectable"),
            group_selectable=cfg.get("group_selectable"),
            is_3d=is_3d,
            rigid_body=rb,
            collider=col_obj,
            state=str(cfg.get("initial_state") or cfg.get("state") or "idle"),
            assets=cfg.get("assets"),
            overlay_layers=cfg.get("overlay_layers"),
            current_asset=cfg.get("current_asset"),
            tint_color=tint,  # type: ignore[arg-type]
            visible=bool(cfg.get("visible", True)),
            playing=bool(cfg.get("playing", True)),
            flip_x=bool(cfg.get("flip_x", False)),
            flip_y=bool(cfg.get("flip_y", False)),
            lifetime=float(cfg["lifetime"]) if cfg.get("lifetime") is not None else None,
            auto_remove=cfg.get("auto_remove"),
        )

        # Apply optional Transform coordinates, rotation, and scale
        pos = cfg.get("position")
        if isinstance(pos, (list, tuple)):
            obj.transform.set_pos(
                float(pos[0]),
                float(pos[1]),
                float(pos[2]) if len(pos) > 2 else 0.0,
            )
        elif any(k in cfg for k in ("x", "y", "z")):
            obj.transform.set_pos(
                float(cfg.get("x", 0.0)),
                float(cfg.get("y", 0.0)),
                float(cfg.get("z", 0.0)),
            )

        rot = cfg.get("rotation")
        if isinstance(rot, (list, tuple)):
            obj.transform.set_rotation(
                float(rot[0]),
                float(rot[1]),
                float(rot[2]) if len(rot) > 2 else 0.0,
            )
        elif any(k in cfg for k in ("rx", "ry", "rz", "angle")):
            obj.transform.set_rotation(
                float(cfg.get("rx", 0.0)),
                float(cfg.get("ry", 0.0)),
                float(cfg.get("rz", cfg.get("angle", 0.0))),
            )

        sc = cfg.get("scale")
        if isinstance(sc, (list, tuple)):
            obj.transform.set_scale(
                float(sc[0]),
                float(sc[1]),
                float(sc[2]) if len(sc) > 2 else 1.0,
            )
        elif sc is not None:
            s = float(sc)
            obj.transform.set_scale(s, s, 1.0 if not is_3d else s)

        # Attach optional FacingController if configured in spec
        facing_mode = cfg.get("facing_mode")
        if isinstance(facing_mode, str) and facing_mode.strip():
            from game_engine.components.facing import FacingController
            obj.add_component(
                FacingController(
                    mode=facing_mode,
                    anim_prefix=str(cfg.get("anim_prefix", "walk")),
                    idle_prefix=str(cfg.get("idle_prefix", "idle")),
                )
            )

        return obj    
