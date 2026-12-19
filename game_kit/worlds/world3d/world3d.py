"""3D simulation world with Model catalog, 3D environment/entity collisions, and 3D raycasting."""

from __future__ import annotations

from typing import Any

from game_kit.world import World
from game_kit.worlds.world3d.object3d import GameObject3D
from math_kit import Collider3D
from math_kit.geometry3d import (
    broadphase_aabb3d,
    collide_aabb3d,
    collide_sphere_aabb3d,
    ray_intersects_aabb3d,
)

AABB3D = tuple[float, float, float, float, float, float]


class World3D(World):
    """Headless 3D simulation world built on top of `World`, `GameObject3D`, and `Collider3D`."""

    def __init__(
        self,
        *,
        ground_y: float | None = 0.0,
        gravity: float = 0.0,
        **world_kwargs: Any,
    ) -> None:
        super().__init__(**world_kwargs)
        self.ground_y: float | None = float(ground_y) if ground_y is not None else None
        self.gravity: float = float(gravity)
        self.models: dict[str, Any] = {}
        self.camera_config: dict[str, Any] = {}
        self.lighting_config: dict[str, Any] = {}
        self.static_colliders: list[AABB3D] = []

    def add_static_collider(
        self,
        min_x: float,
        min_y: float,
        min_z: float,
        max_x: float,
        max_y: float,
        max_z: float,
    ) -> AABB3D:
        """Register an immovable world-space AABB obstacle (wall, pillar, floor block)."""
        box: AABB3D = (
            min(float(min_x), float(max_x)),
            min(float(min_y), float(max_y)),
            min(float(min_z), float(max_z)),
            max(float(min_x), float(max_x)),
            max(float(min_y), float(max_y)),
            max(float(min_z), float(max_z)),
        )
        self.static_colliders.append(box)
        return box

    def _build_environment(self, cfg: dict[str, Any]) -> None:
        """Read 3D scene settings (`ground_y`, `gravity`, `models`, `camera`, `lighting`, `colliders`)."""
        if not cfg:
            return

        if "ground_y" in cfg:
            raw_gy = cfg["ground_y"]
            self.ground_y = float(raw_gy) if raw_gy is not None else None
        if "gravity" in cfg:
            self.gravity = float(cfg["gravity"])

        raw_models = cfg.get("models")
        self.models = dict(raw_models) if isinstance(raw_models, dict) else {}

        raw_cam = cfg.get("camera")
        self.camera_config = dict(raw_cam) if isinstance(raw_cam, dict) else {}

        raw_light = cfg.get("lighting")
        self.lighting_config = dict(raw_light) if isinstance(raw_light, dict) else {}

        self.static_colliders.clear()
        raw_cols = cfg.get("colliders")
        if isinstance(raw_cols, list):
            for entry in raw_cols:
                if isinstance(entry, dict):
                    if "min" in entry and "max" in entry:
                        mn, mx = entry["min"], entry["max"]
                        self.add_static_collider(mn[0], mn[1], mn[2], mx[0], mx[1], mx[2])
                    elif "pos" in entry and "size" in entry:
                        px, py, pz = entry["pos"]
                        sx, sy, sz = entry["size"]
                        self.add_static_collider(
                            px - sx * 0.5, py - sy * 0.5, pz - sz * 0.5,
                            px + sx * 0.5, py + sy * 0.5, pz + sz * 0.5,
                        )
                elif isinstance(entry, (list, tuple)) and len(entry) >= 6:
                    self.add_static_collider(*entry[:6])

    def clear(
        self,
        *,
        entities: bool = True,
        queues: bool = True,
        reset_time: bool = True,
    ) -> None:
        super().clear(entities=entities, queues=queues, reset_time=reset_time)
        if entities:
            self.models.clear()
            self.camera_config.clear()
            self.lighting_config.clear()
            self.static_colliders.clear()

    def _create_entity_from_spec(self, spec: dict[str, Any], index: int) -> GameObject3D:
        """Instantiate a `GameObject3D` from a manifest/prefab entry."""
        cfg = dict(spec)

        model_ref = cfg.get("model")
        if isinstance(model_ref, str) and model_ref.strip() in self.models:
            cfg["model"] = self.models[model_ref.strip()]

        obj = GameObject3D.from_spec(cfg)
        if obj.team and hasattr(self.teams, "get_team_id"):
            obj.team_id = self.teams.get_team_id(obj.team)
        return obj

    def update_world(self, dt: float) -> None:
        """Apply optional world gravity and advance all active 3D entities."""
        for entity in list(self.entities):
            if getattr(entity, "destroyed", False):
                continue
            rb = getattr(entity, "rigid_body", None)
            if rb is not None and self.gravity != 0.0:
                rb.add_force(0.0, self.gravity * rb.mass, 0.0)
            updater = getattr(entity, "update", None)
            if callable(updater):
                updater(dt, self)

    # ------------------------------------------------------------------ #
    #  3D Environment & Entity Collision Resolution
    # ------------------------------------------------------------------ #

    def _push_entity_out_of_environment(self, entity: Any) -> None:
        """Resolve ground plane and static world AABB collisions for a single entity."""
        col = getattr(entity, "collider", None)
        if not isinstance(col, Collider3D) or col.is_trigger:
            return

        rb = getattr(entity, "rigid_body", None)

        # 1. Ground plane
        if self.ground_y is not None:
            min_x, min_y, min_z, _max_x, _max_y, _max_z = col.get_world_aabb(entity.transform)
            if self.ground_y > min_y:
                pen = self.ground_y - min_y
                entity.transform.ty += pen
                if rb is not None:
                    rest = float(entity.props.get("restitution", 0.0)) if hasattr(entity, "props") else 0.0
                    rb.reflect_velocity_3d(0.0, 1.0, 0.0, elasticity=rest)
                self._dispatch_collision(entity, None, (0.0, 1.0, 0.0), pen, False)

        # 2. Static world AABBs (walls, barriers)
        for box in self.static_colliders:
            if col.shape == "sphere":
                cx, cy, cz = col.world_center(entity.transform)
                r = col.bounding_radius(entity.transform)
                hit, nx, ny, nz, pen = collide_sphere_aabb3d(cx, cy, cz, r, *box)
            else:
                ent_box = col.get_world_aabb(entity.transform)
                if not broadphase_aabb3d(*ent_box, *box):
                    continue
                hit, nx, ny, nz, pen = collide_aabb3d(*ent_box, *box)

            if hit and pen > 0.0:
                entity.transform.tx += nx * pen
                entity.transform.ty += ny * pen
                entity.transform.tz += nz * pen
                if rb is not None:
                    rest = float(entity.props.get("restitution", rb.restitution)) if hasattr(entity, "props") else rb.restitution
                    rb.reflect_velocity_3d(nx, ny, nz, restitution=rest)
                self._dispatch_collision(entity, None, (nx, ny, nz), pen, False)

    def _resolve_environment_collisions(self) -> None:
        """Keep all solid 3D entities above `ground_y` and outside `static_colliders`."""
        for entity in self.entities:
            if getattr(entity, "destroyed", False):
                continue
            self._push_entity_out_of_environment(entity)

    def _resolve_entity_collisions(self) -> None:
        """Resolve dynamic RigidBody pairs via mixin, plus kinematic/pushable 3D entities."""
        super()._resolve_entity_collisions()

        items = [
            e for e in self.entities
            if not getattr(e, "destroyed", False) and isinstance(getattr(e, "collider", None), Collider3D)
        ]
        n = len(items)
        for i in range(n):
            a = items[i]
            if a.destroyed:
                continue
            rb_a = getattr(a, "rigid_body", None)
            col_a: Collider3D = a.collider

            for j in range(i + 1, n):
                b = items[j]
                if b.destroyed:
                    continue
                rb_b = getattr(b, "rigid_body", None)
                if rb_a is not None or rb_b is not None:
                    continue

                col_b: Collider3D = b.collider
                hit, nx, ny, nz, pen = col_a.collide(a.transform, col_b, b.transform)
                if not hit:
                    continue

                is_trigger = bool(col_a.is_trigger or col_b.is_trigger)
                if not is_trigger and pen > 0.0:
                    push_a = bool(a.props.get("pushable", False))
                    push_b = bool(b.props.get("pushable", False))

                    if push_b and not push_a:
                        b.transform.tx -= nx * pen
                        b.transform.ty -= ny * pen
                        b.transform.tz -= nz * pen
                        self._push_entity_out_of_environment(b)
                        hit2, nx2, ny2, nz2, pen2 = col_a.collide(a.transform, col_b, b.transform)
                        if hit2 and pen2 > 0.0:
                            a.transform.tx += nx2 * pen2
                            a.transform.ty += ny2 * pen2
                            a.transform.tz += nz2 * pen2
                            self._push_entity_out_of_environment(a)
                    elif push_a and not push_b:
                        a.transform.tx += nx * pen
                        a.transform.ty += ny * pen
                        a.transform.tz += nz * pen
                        self._push_entity_out_of_environment(a)
                        hit2, nx2, ny2, nz2, pen2 = col_a.collide(a.transform, col_b, b.transform)
                        if hit2 and pen2 > 0.0:
                            b.transform.tx -= nx2 * pen2
                            b.transform.ty -= ny2 * pen2
                            b.transform.tz -= nz2 * pen2
                            self._push_entity_out_of_environment(b)
                    else:
                        half = pen * 0.5
                        a.transform.tx += nx * half
                        a.transform.ty += ny * half
                        a.transform.tz += nz * half
                        b.transform.tx -= nx * half
                        b.transform.ty -= ny * half
                        b.transform.tz -= nz * half
                        self._push_entity_out_of_environment(a)
                        self._push_entity_out_of_environment(b)

                self._dispatch_collision(a, b, (nx, ny, nz), pen, is_trigger)

        # Повторный проход по стенам для RigidBody-тел после взаимного расталкивания
        for entity in items:
            if getattr(entity, "rigid_body", None) is not None:
                self._push_entity_out_of_environment(entity)

    # ------------------------------------------------------------------ #
    #  3D Raycasting
    # ------------------------------------------------------------------ #

    
    def raycast(
        self,
        origin: tuple[float, float, float],
        direction: tuple[float, float, float],
        max_distance: float = 1000.0,
        *,
        include_triggers: bool = False,
    ) -> tuple[GameObject3D, float, tuple[float, float, float]] | None:
        """Cast a 3D ray against all active entities with `Collider3D` and return closest hit."""
        best_hit: tuple[GameObject3D, float, tuple[float, float, float]] | None = None
        best_dist = float(max_distance)
        ox, oy, oz = float(origin[0]), float(origin[1]), float(origin[2])
        dx, dy, dz = float(direction[0]), float(direction[1]), float(direction[2])

        for entity in self.entities:
            if getattr(entity, "destroyed", False):
                continue
            col = getattr(entity, "collider", None)
            if not isinstance(col, Collider3D):
                continue
            if col.is_trigger and not include_triggers:
                continue

            hit, dist = col.raycast(ox, oy, oz, dx, dy, dz, entity.transform)
            if hit and (0.0 <= dist) and (dist < best_dist):
                best_dist = dist
                best_hit = (entity, dist, (0.0, 1.0, 0.0))

        return best_hit



    def raycast_environment(
        self,
        origin: tuple[float, float, float],
        direction: tuple[float, float, float],
        max_distance: float = 1000.0,
    ) -> float | None:
        """Return distance to the closest static world AABB hit along ray, or None."""
        best_dist = float(max_distance)
        found = False
        ox, oy, oz = float(origin[0]), float(origin[1]), float(origin[2])
        dx, dy, dz = float(direction[0]), float(direction[1]), float(direction[2])

        for box in self.static_colliders:
            hit, dist = ray_intersects_aabb3d(ox, oy, oz, dx, dy, dz, *box)
            if hit and (0.0 <= dist) and (dist < best_dist):
                best_dist = dist
                found = True

        return best_dist if found else None

