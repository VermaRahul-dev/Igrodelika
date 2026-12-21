"""Interactive 3D door entity (`GameObject3D` subclass) supporting swing, slide, lift, double-slide & revolving doors."""

from __future__ import annotations

import math
from typing import Any

from game_kit.worlds.world3d.object3d import GameObject3D
from math_kit import Collider3D

class Door3D(GameObject3D):
    """
    3D door entity living in `world.entities` and advancing automatically on `update(dt, world)`.
    Supported `door_type`: `swing`, `slide_side`, `slide_up`, `double_slide`, `revolving`.
    """

    def __init__(
        self,
        x: float = 0.0,
        y: float = 0.0,
        z: float = 0.0,
        *,
        door_type: str = "swing",
        width: float = 1.2,
        height: float = 2.2,
        thickness: float = 0.08,
        speed: float = 2.5,
        open_angle: float = 90.0,
        slide_dir: float = 1.0,
        auto_open: bool | None = None,
        trigger_radius: float = 2.4,
        texture: Any = None,
        color: tuple[float, float, float, float] = (0.55, 0.35, 0.18, 1.0),
        model: Any = None,
        **kwargs: Any,
    ) -> None:
        self.door_type: str = str(door_type).strip().lower()
        self.door_width: float = float(width)
        self.door_height: float = float(height)
        self.door_thickness: float = float(thickness)
        self.door_speed: float = float(speed)
        self.open_angle: float = float(open_angle)
        self.slide_dir: float = 1.0 if float(slide_dir) >= 0.0 else -1.0
        self.auto_open: bool = (
            bool(auto_open)
            if auto_open is not None
            else (self.door_type in ("double_slide", "revolving"))
        )
        self.trigger_radius: float = float(trigger_radius)

        self.anchor_pos: tuple[float, float, float] = (float(x), float(y), float(z))
        self.base_yaw: float = float(kwargs.pop("ry", kwargs.pop("angle", 0.0)))
        self.is_open: bool = False
        self.progress: float = 0.0
        self.spin_angle: float = 0.0
        self._second_leaf: GameObject3D | None = None
        self._second_leaf_model: Any = None

        built_model, start_pos, col = self._prepare_geometry(
            custom_model=model,
            texture=texture,
            color=color,
        )

        tags = set(kwargs.get("tags") or ())
        tags.add("door")
        kwargs["tags"] = tags
        kwargs["entity_type"] = kwargs.get("entity_type") or "door"
        kwargs["auto_collider"] = False

        super().__init__(
            x=start_pos[0],
            y=start_pos[1],
            z=start_pos[2],
            model=built_model,
            **kwargs,
        )
        self.ry = self.base_yaw
        self.collider = col

    def _local_to_world(self, lx: float, ly: float, lz: float) -> tuple[float, float, float]:
        rad = math.radians(self.base_yaw)
        c, s = math.cos(rad), math.sin(rad)
        ax, ay, az = self.anchor_pos
        return (ax + lx * c + lz * s, ay + ly, az - lx * s + lz * c)

    def _prepare_geometry(
        self,
        *,
        custom_model: Any,
        texture: Any,
        color: tuple[float, float, float, float],
    ) -> tuple[Any, tuple[float, float, float], Collider3D | None]:
        from graphic_kit.g3d.factories.architecture_factory import ArchitectureFactory
        from graphic_kit.g3d.factories.model_factory import ModelFactory

        get_mesh = ModelFactory._get_or_create_mesh
        w, h, t = self.door_width, self.door_height, self.door_thickness
        col_d = max(t, 0.14)

        if self.door_type == "swing":
            m = custom_model or ArchitectureFactory.door_leaf(
                get_mesh, w, h, t, pivot="hinge", texture=texture, color=color,
            )
            pos = self._local_to_world(-w * 0.5, 0.0, 0.0)
            col = Collider3D.aabb(size=(w, h, col_d), offset=(w * 0.5, h * 0.5, 0.0))
            return m, pos, col

        if self.door_type in ("slide_side", "slide_up"):
            m = custom_model or ArchitectureFactory.door_leaf(
                get_mesh, w, h, t, pivot="center", texture=texture, color=color,
            )
            pos = self._local_to_world(0.0, 0.0, 0.0)
            col = Collider3D.aabb(size=(w, h, col_d), offset=(0.0, h * 0.5, 0.0))
            return m, pos, col

        if self.door_type == "double_slide":
            half_w = w * 0.5
            m = custom_model or ArchitectureFactory.door_leaf(
                get_mesh, half_w, h, t, pivot="center", texture=texture, color=color,
            )
            self._second_leaf_model = m
            pos = self._local_to_world(-half_w * 0.5, 0.0, 0.0)
            col = Collider3D.aabb(size=(half_w, h, col_d), offset=(0.0, h * 0.5, 0.0))
            return m, pos, col

        # revolving
        m = custom_model or ArchitectureFactory.revolving_door(
            get_mesh, radius=w * 0.5, height=h, wings=4, thickness=t, texture=texture, color=color,
        )
        return m, self.anchor_pos, None


    def open(self) -> None:
        self.is_open = True

    def close(self) -> None:
        self.is_open = False

    def toggle(self) -> bool:
        self.is_open = not self.is_open
        return self.is_open

    def _ensure_second_leaf(self, world: Any) -> GameObject3D | None:
        if self.door_type != "double_slide":
            return None
        if self._second_leaf is not None:
            return self._second_leaf

        half_w = self.door_width * 0.5
        wx, wy, wz = self._local_to_world(half_w * 0.5, 0.0, 0.0)
        leaf2 = GameObject3D(
            x=wx,
            y=wy,
            z=wz,
            model=self._second_leaf_model,
            auto_collider=False,
            entity_id=f"{self.entity_id}_leaf_r",
            entity_type="door",
            tags={"door"},
        )
        leaf2.ry = self.base_yaw
        leaf2.collider = Collider3D.aabb(
            size=(half_w, self.door_height, max(self.door_thickness, 0.14)),
            offset=(0.0, self.door_height * 0.5, 0.0),
        )
        world.add_entity(leaf2)
        self._second_leaf = leaf2
        return leaf2

    def _has_nearby_actor(self, world: Any) -> bool:
        if world is None:
            return False
        ax, ay, az = self.anchor_pos
        r2 = self.trigger_radius * self.trigger_radius
        for ent in world.entities:
            if ent.destroyed or "door" in ent.tags or ent.entity_type == "decoration":
                continue
            dx = float(ent.x) - ax
            dz = float(ent.z) - az
            if (dx * dx + dz * dz) <= r2 and abs(float(ent.y) - ay) <= self.door_height:
                return True
        return False

    def update(self, dt: float, world: Any = None) -> None:
        """Advance door motion, synchronize leaf colliders, and step animation."""
        super().update(dt, world)

        if self.door_type == "double_slide":
            self._ensure_second_leaf(world)

        if self.auto_open:
            self.is_open = self._has_nearby_actor(world)

        # 1. Вращающаяся револьверная дверь (как в ТЦ)
        if self.door_type == "revolving":
            if self.is_open or not self.auto_open:
                self.spin_angle = (self.spin_angle + self.door_speed * 45.0 * dt) % 360.0
                self.ry = self.base_yaw + self.spin_angle
            return

        # 2. Плавный прогресс открытия [0.0 .. 1.0]
        target = 1.0 if self.is_open else 0.0
        if abs(self.progress - target) > 1e-4:
            step = self.door_speed * dt
            if target > self.progress:
                self.progress = min(1.0, self.progress + step)
            else:
                self.progress = max(0.0, self.progress - step)

        t = self.progress * self.progress * (3.0 - 2.0 * self.progress)

        if self.door_type == "swing":
            cur_yaw = self.base_yaw + self.open_angle * t
            self.ry = cur_yaw
            rad = math.radians(cur_yaw)
            c, s = math.cos(rad), math.sin(rad)
            w, d = self.door_width, max(self.door_thickness, 0.14)
            corners = [(0.0, -d * 0.5), (w, -d * 0.5), (w, d * 0.5), (0.0, d * 0.5)]
            xs = [lx * c + lz * s for lx, lz in corners]
            zs = [-lx * s + lz * c for lx, lz in corners]
            self.collider = Collider3D.aabb(
                size=(max(xs) - min(xs), self.door_height, max(zs) - min(zs)),
                offset=((min(xs) + max(xs)) * 0.5, self.door_height * 0.5, (min(zs) + max(zs)) * 0.5),
            )

        elif self.door_type == "slide_side":
            shift_x = self.slide_dir * (self.door_width * 0.92) * t
            wx, wy, wz = self._local_to_world(shift_x, 0.0, 0.0)
            self.transform.set_pos(wx, wy, wz)

        elif self.door_type == "slide_up":
            shift_y = (self.door_height * 0.92) * t
            wx, wy, wz = self._local_to_world(0.0, shift_y, 0.0)
            self.transform.set_pos(wx, wy, wz)

        elif self.door_type == "double_slide":
            half_w = self.door_width * 0.5
            travel = half_w * 0.90 * t
            lx1 = -(half_w * 0.5 + travel)
            self.transform.set_pos(*self._local_to_world(lx1, 0.0, 0.0))
            if self._second_leaf is not None:
                lx2 = half_w * 0.5 + travel
                self._second_leaf.transform.set_pos(*self._local_to_world(lx2, 0.0, 0.0))

    @classmethod
    def from_spec(cls, spec: dict[str, Any], **overrides: Any) -> Door3D:
        """Instantiate `Door3D` from a manifest spawn/object_type dictionary."""
        cfg = dict(spec)
        if overrides:
            cfg.update(overrides)

        raw_pos = cfg.pop("position", None) or cfg.pop("pos", None)
        if isinstance(raw_pos, (list, tuple)) and len(raw_pos) >= 3:
            px, py, pz = float(raw_pos[0]), float(raw_pos[1]), float(raw_pos[2])
        else:
            px, py, pz = float(cfg.pop("x", 0.0)), float(cfg.pop("y", 0.0)), float(cfg.pop("z", 0.0))

        rot_y = float(cfg.pop("rot_y", cfg.pop("angle", 0.0)))
        if str(cfg.pop("axis", "")).lower() == "zy":
            rot_y += 90.0

        tex_name = cfg.pop("texture", None)
        tex = None
        if tex_name:
            from asset_kit.manager.asset_manager import AssetManager
            tex = AssetManager.default().load_texture(str(tex_name))

        raw_col = cfg.pop("color", None)
        if isinstance(raw_col, (list, tuple)) and len(raw_col) >= 3:
            color = (
                float(raw_col[0]),
                float(raw_col[1]),
                float(raw_col[2]),
                float(raw_col[3]) if len(raw_col) >= 4 else 1.0,
            )
        else:
            color = (1.0, 1.0, 1.0, 1.0) if tex else (0.55, 0.35, 0.18, 1.0)

        return cls(
            x=px,
            y=py,
            z=pz,
            door_type=str(cfg.pop("door_type", "swing")),
            width=float(cfg.pop("width", 1.2)),
            height=float(cfg.pop("height", 2.2)),
            thickness=float(cfg.pop("thickness", 0.08)),
            speed=float(cfg.pop("speed", 2.5)),
            open_angle=float(cfg.pop("open_angle", 90.0)),
            slide_dir=float(cfg.pop("slide_dir", 1.0)),
            auto_open=cfg.pop("auto_open", None),
            trigger_radius=float(cfg.pop("trigger_radius", 2.4)),
            texture=tex,
            color=color,
            ry=rot_y,
            entity_id=cfg.get("id") or cfg.get("entity_id") or "",
        )
