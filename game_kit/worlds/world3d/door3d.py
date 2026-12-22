"""Interactive 3D door entity (`GameObject3D` subclass) supporting swing, slide, lift, double-slide & revolving doors."""

from __future__ import annotations

import math
from typing import Any

from game_kit.go.components.appearance3d import Appearance3D
from game_kit.worlds.world3d.object3d import GameObject3D
from math_kit import Collider3D, Transform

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
        swing_away: bool = False,
        door_closer: bool = True,
        push_power: float = 0.0,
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
        self._active_open_angle: float = float(open_angle)
        self.swing_away: bool = bool(swing_away)
        self.door_closer: bool = bool(door_closer)
        self.push_power: float = max(0.0, float(push_power))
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
        self.is_jammed: bool = False
        self.progress: float = 0.0
        self.target_progress: float = 0.0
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
        kwargs.pop("auto_collider", None)

        super().__init__(
            transform=Transform(
                x=start_pos[0],
                y=start_pos[1],
                z=start_pos[2],
                ry=self.base_yaw,
            ),
            appearance=Appearance3D(model=built_model),
            collider=col,
            **kwargs,
        )

    def _local_to_world(self, lx: float, ly: float, lz: float) -> tuple[float, float, float]:
        rad = math.radians(self.base_yaw)
        c, s = math.cos(rad), math.sin(rad)
        ax, ay, az = self.anchor_pos
        return (ax + lx * c + lz * s, ay + ly, az - lx * s + lz * c)

    def _build_leaf_collider(
        self,
        width: float,
        height: float,
        thickness: float,
        *,
        model: Any = None,
    ) -> Collider3D:
        """Build a rotation-safe collider derived directly from the leaf mesh local AABB."""
        col_d = max(thickness, 0.34)
        if self.door_type != "swing":
            return Collider3D.aabb(size=(width, height, col_d), offset=(0.0, height * 0.5, 0.0))

        # Read exact local vertex bounds of the built door mesh so spheres match the mesh 1:1
        b = getattr(model, "bounding", None)
        if isinstance(b, (tuple, list)) and len(b) >= 6:
            min_x, min_y, min_z, max_x, max_y, max_z = (float(v) for v in b[:6])
        else:
            min_x, min_y, min_z = 0.0, 0.0, -col_d * 0.5
            max_x, max_y, max_z = width, height, col_d * 0.5

        span_x = max_x - min_x
        span_y = max_y - min_y
        span_z = max_z - min_z
        cz = 0.5 * (min_z + max_z)

        r = max(min(span_x, span_z) * 0.65, 0.12)
        cols = max(5, int(math.ceil(span_x / (r * 1.1))))
        rows = max(4, int(math.ceil(span_y / (r * 1.2))))
        parts: list[Collider3D] = []

        x0 = min_x + r * 0.5
        x1 = max_x - r * 0.5
        y0 = min_y + r * 0.7
        y1 = max_y - r * 0.7

        for ix in range(cols):
            tx = ix / max(1, cols - 1)
            lx = x0 + (x1 - x0) * tx
            for iy in range(rows):
                ty = iy / max(1, rows - 1)
                ly = y0 + (y1 - y0) * ty
                parts.append(Collider3D.sphere(r, offset=(lx, ly, cz)))

        return Collider3D.complex(parts)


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

        if self.door_type == "swing":
            m = custom_model or ArchitectureFactory.door_leaf(
                get_mesh, w, h, t, pivot="hinge", texture=texture, color=color,
            )
            pos = self._local_to_world(-w * 0.5, 0.0, 0.0)
            col = self._build_leaf_collider(w, h, t, model=m)
            return m, pos, col

        if self.door_type in ("slide_side", "slide_up"):
            m = custom_model or ArchitectureFactory.door_leaf(
                get_mesh, w, h, t, pivot="center", texture=texture, color=color,
            )
            pos = self._local_to_world(0.0, 0.0, 0.0)
            col = self._build_leaf_collider(w, h, t, model=m)
            return m, pos, col

        if self.door_type == "double_slide":
            half_w = w * 0.5
            m = custom_model or ArchitectureFactory.door_leaf(
                get_mesh, half_w, h, t, pivot="center", texture=texture, color=color,
            )
            self._second_leaf_model = m
            pos = self._local_to_world(-half_w * 0.5, 0.0, 0.0)
            col = self._build_leaf_collider(half_w, h, t, model=m)
            return m, pos, col

        # revolving: build cross-shaped compound collider for 4 wings
        radius = w * 0.5
        m = custom_model or ArchitectureFactory.revolving_door(
            get_mesh, radius=radius, height=h, wings=4, thickness=t, texture=texture, color=color,
        )
        r = max(t * 0.7, 0.10)
        steps = max(3, int(math.ceil(radius / (r * 1.2))))
        rows = max(4, int(math.ceil(h / (r * 1.3))))
        wing_parts: list[Collider3D] = []
        for w_idx in range(4):
            ang = w_idx * (math.pi * 0.5)
            ca, sa = math.cos(ang), math.sin(ang)
            for s_idx in range(1, steps + 1):
                dist = (radius - r * 0.5) * (s_idx / steps)
                lx, lz = ca * dist, sa * dist
                for iy in range(rows):
                    ty = iy / max(1, rows - 1)
                    ly = r * 0.8 + (h - r * 1.6) * ty
                    wing_parts.append(Collider3D.sphere(r, offset=(lx, ly, lz)))
        return m, self.anchor_pos, Collider3D.complex(wing_parts)


    def open(self) -> None:
        self.is_open = True
        self.target_progress = 1.0
        self.is_jammed = False

    def close(self) -> None:
        self.is_open = False
        self.target_progress = 0.0
        self.is_jammed = False

    def set_progress(self, value: float, *, instant: bool = False) -> None:
        """Set target opening ratio in [0.0 .. 1.0] (e.g. 0.45 for a half-open jammed door)."""
        clamped = max(0.0, min(1.0, float(value)))
        self.target_progress = clamped
        self.is_open = clamped > 0.01
        self.is_jammed = False
        if instant:
            self.progress = clamped
            self._apply_progress(clamped)

    def toggle(self) -> bool:
        if not self.door_closer and self.is_jammed:
            self.is_open = self.progress < 0.4
        else:
            self.is_open = not self.is_open
        self.target_progress = 1.0 if self.is_open else 0.0
        self.is_jammed = False
        return self.is_open

    def _ensure_second_leaf(self, world: Any) -> GameObject3D | None:
        if self.door_type != "double_slide":
            return None
        if self._second_leaf is not None:
            return self._second_leaf

        half_w = self.door_width * 0.5
        wx, wy, wz = self._local_to_world(half_w * 0.5, 0.0, 0.0)
        leaf2 = GameObject3D(
            transform=Transform(x=wx, y=wy, z=wz, ry=self.base_yaw),
            appearance=Appearance3D(model=self._second_leaf_model),
            collider=Collider3D.aabb(
                size=(half_w, self.door_height, max(self.door_thickness, 0.34)),
                offset=(0.0, self.door_height * 0.5, 0.0),
            ),
            entity_id=f"{self.entity_id}_leaf_r",
            entity_type="door",
            tags={"door"},
        )
        world.add_entity(leaf2)
        self._second_leaf = leaf2
        if self.progress > 0.0:
            self._apply_progress(self.progress)
        return leaf2

    def _find_nearest_actor(self, world: Any) -> GameObject3D | None:
        if world is None:
            return None
        ax, ay, az = self.anchor_pos
        r2 = self.trigger_radius * self.trigger_radius
        best_ent = None
        best_d2 = r2
        for ent in world.entities:
            if ent.destroyed or "door" in ent.tags or ent.entity_type == "decoration":
                continue
            dx = float(ent.x) - ax
            dz = float(ent.z) - az
            d2 = dx * dx + dz * dz
            if d2 <= best_d2 and abs(float(ent.y) - ay) <= self.door_height:
                best_d2 = d2
                best_ent = ent
        return best_ent

    def _has_nearby_actor(self, world: Any) -> bool:
        return self._find_nearest_actor(world) is not None

    def _choose_swing_direction(self, world: Any) -> None:
        """Open swing door away from the nearest actor so it doesn't slam into them."""
        if not self.swing_away or world is None:
            self._active_open_angle = self.open_angle
            return
        actor = self._find_nearest_actor(world)
        if actor is None:
            self._active_open_angle = self.open_angle
            return

        ax, _, az = self.anchor_pos
        dx = float(actor.x) - ax
        dz = float(actor.z) - az
        rad = math.radians(self.base_yaw)
        fwd_x, fwd_z = math.sin(rad), math.cos(rad)
        side = dx * fwd_x + dz * fwd_z
        mag = abs(self.open_angle)
        self._active_open_angle = -mag if side >= 0.0 else mag

    def _apply_progress(self, progress: float) -> None:
        t = progress * progress * (3.0 - 2.0 * progress)

        if self.door_type == "swing":
            self.ry = self.base_yaw + self._active_open_angle * t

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

    def _resolve_leaf_obstruction(self, world: Any, dt: float, *, closing: bool) -> bool:
        """
        Check if moving door leaves collide with solid actors/props.
        Returns True if blocked (door must jam/revert step), False if clear or gently pushed aside.
        """
        if world is None:
            return False

        leaves: list[GameObject3D] = [self]
        if self._second_leaf is not None:
            leaves.append(self._second_leaf)

        static_cols = getattr(world, "static_colliders", ())

        for ent in world.entities:
            if ent.destroyed or ent is self or ent is self._second_leaf or "door" in ent.tags:
                continue
            ent_col = getattr(ent, "collider", None)
            if ent_col is None or getattr(ent_col, "is_trigger", False):
                continue

            for leaf in leaves:
                leaf_col = getattr(leaf, "collider", None)
                if leaf_col is None:
                    continue

                collided, nx, _ny, nz, depth = leaf_col.collide(leaf.transform, ent_col, ent.transform)
                if not collided or depth <= 1e-4:
                    continue

                # Overhead lift door lowering onto an actor/crate -> jam immediately
                if self.door_type == "slide_up" and closing:
                    return True

                # Non-pushable / static obstacle OR door without push power -> jam immediately
                if getattr(ent, "rigid_body", None) is None or self.push_power <= 0.0:
                    return True

                max_push = max(0.01, self.door_speed * self.push_power * dt)
                horiz_len = math.hypot(nx, nz)
                if horiz_len <= 1e-5 or depth > max_push:
                    return True

                # Normal from leaf_col.collide(leaf, ent) points ent -> leaf; push ent along (-nx, -nz)
                hx = -nx / horiz_len
                hz = -nz / horiz_len
                old_x, old_z = float(ent.x), float(ent.z)
                ent.x = old_x + hx * depth
                ent.z = old_z + hz * depth

                # Verify actor wasn't pushed into a static wall/jamb
                blocked_by_wall = False
                for scol in static_cols:
                    if scol is not None and not getattr(scol, "is_trigger", False):
                        if ent_col.collide_aabb(ent.transform, scol)[0]:
                            blocked_by_wall = True
                            break

                if blocked_by_wall:
                    ent.x = old_x
                    ent.z = old_z
                    return True

        return False


    def update(self, dt: float, world: Any = None) -> None:
        """Advance door motion, gently push or jam against obstacles, and step animation."""
        super().update(dt, world)

        if self.door_type == "double_slide":
            self._ensure_second_leaf(world)

        if self.auto_open:
            want_open = self._has_nearby_actor(world)
            if want_open != self.is_open:
                self.is_open = want_open
                self.target_progress = 1.0 if want_open else 0.0
                self.is_jammed = False

        # 1. Вращающаяся револьверная дверь
        if self.door_type == "revolving":
            if self.is_open or not self.auto_open:
                prev_ry = self.ry
                self.spin_angle = (self.spin_angle + self.door_speed * 45.0 * dt) % 360.0
                self.ry = self.base_yaw + self.spin_angle
                if self._resolve_leaf_obstruction(world, dt, closing=False):
                    self.ry = prev_ry
            return

        # 2. Плавный прогресс открытия к target_progress [0.0 .. 1.0]
        target = self.target_progress
        if abs(self.progress - target) <= 1e-4:
            return

        if self.progress <= 1e-4 and target > 0.0 and self.door_type == "swing":
            self._choose_swing_direction(world)

        prev_progress = self.progress
        prev_pos = (float(self.x), float(self.y), float(self.z))
        prev_ry = self.ry
        prev_pos2 = (
            (float(self._second_leaf.x), float(self._second_leaf.y), float(self._second_leaf.z))
            if self._second_leaf is not None
            else None
        )

        closing = target < self.progress
        step = self.door_speed * dt
        if closing:
            self.progress = max(target, self.progress - step)
        else:
            self.progress = min(target, self.progress + step)

        self._apply_progress(self.progress)

        if self._resolve_leaf_obstruction(world, dt, closing=closing):
            self.progress = prev_progress
            self.transform.set_pos(*prev_pos)
            self.ry = prev_ry
            if self._second_leaf is not None and prev_pos2 is not None:
                self._second_leaf.transform.set_pos(*prev_pos2)
            self.is_jammed = True
            if not self.door_closer:
                self.target_progress = self.progress
        else:
            self.is_jammed = False

    def interact(self, *, peek: bool = False, peek_ratio: float = 0.45) -> float:
        """
        Interact with the door:
          - `peek=False`: full open (1.0) <-> full close (0.0);
          - `peek=True`: half-open / ajar (`peek_ratio`, e.g. 0.45) <-> close (0.0).
        Returns the new `target_progress`.
        """
        ratio = max(0.1, min(0.95, float(peek_ratio)))
        if peek:
            # Если дверь закрыта или открыта почти полностью -> приоткрываем на peek_ratio; иначе закрываем
            if self.target_progress < 0.05 or self.target_progress > ratio + 0.15:
                self.set_progress(ratio, instant=False)
            else:
                self.close()
        else:
            if not self.door_closer and self.is_jammed:
                if self.progress < 0.4:
                    self.open()
                else:
                    self.close()
            elif self.target_progress > 0.05:
                self.close()
            else:
                self.open()
        return self.target_progress
