"""3D simulation world with Model catalog, cameras, declarative 3D geometry, collisions, and raycasting."""

from __future__ import annotations

import math
from typing import Any

from game_kit.world import World
from game_kit.worlds.world3d.camera3d import Camera3D
from game_kit.worlds.world3d.object3d import GameObject3D
from math_kit import Collider3D
from math_kit.geometry3d import ray_intersects_aabb3d
from math_kit.transform import Transform
AABB3D = tuple[float, float, float, float, float, float]


class World3D(World):
    """Headless 3D simulation world built on top of `World`, `GameObject3D`, `Camera3D`, and `Collider3D`."""

    def __init__(
        self,
        *,
        ground_y: float | None = 0.0,
        gravity: float = 0.0,
        **world_kwargs: Any,
    ) -> None:
        super().__init__(**world_kwargs)
        self.lights: list[Any] = []
        self.ground_y: float | None = float(ground_y) if ground_y is not None else None
        self.gravity: float = float(gravity)
        self.models: dict[str, Any] = {}
        self.camera_config: dict[str, Any] = {}
        self.lighting_config: dict[str, Any] = {}
        self.static_colliders: list[AABB3D] = []
        self.static_models: list[
            tuple[Any, tuple[float, float, float], float, float, tuple[float, float, float]]
        ] = []

        # Базовая свободная камера мира и ссылка на текущую активную камеру
        self.god_camera: Camera3D = Camera3D(mode="free")
        self.active_camera: Camera3D = self.god_camera

    # ------------------------------------------------------------------ #
    #  Camera Management
    # ------------------------------------------------------------------ #

    def use_god_camera(self) -> Camera3D:
        """Switch active view back to the world's free god/spectator camera."""
        self.set_active_camera(self.god_camera)
        return self.god_camera

    def set_active_camera(self, camera: Camera3D) -> None:
        """Set active `Camera3D` for rendering."""
        self.active_camera = camera
        camera.update(0.0, self)


    def watch(
        self,
        target: Any,
        *,
        mode: str | None = None,
        align_yaw: bool = True,
    ) -> Camera3D | None:
        """Switch active view to an entity or entity ID (or back to `god_camera` if `None`)."""
        if target is None:
            return self.use_god_camera()

        ent = self.entities.get(target) if isinstance(target, str) else target
        if ent is None:
            return None

        if ent.camera is not None:
            ent.camera.attach(ent, mode=mode, align_yaw=align_yaw)
            self.set_active_camera(ent.camera)
            return ent.camera

        self.god_camera.attach(ent, mode=mode, align_yaw=align_yaw)
        self.set_active_camera(self.god_camera)
        return self.god_camera


    # ------------------------------------------------------------------ #
    #  Environment & World Build
    # ------------------------------------------------------------------ #

    def add_static_collider(
        self,
        min_x: float,
        min_y: float,
        min_z: float,
        max_x: float,
        max_y: float,
        max_z: float,
    ) -> AABB3D:
        """Register an immovable world-space AABB obstacle (wall, pillar, floor block, stair step)."""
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
        """Read 3D scene settings (`ground_y`, `gravity`, `models`, `camera`, `lighting`, `colliders`, `geometry`)."""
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
        self.god_camera = Camera3D(mode="free")
        if self.camera_config:
            pos = self.camera_config.get("position") or self.camera_config.get("pos") or (0.0, 1.6, 4.0)
            self.god_camera.position = (float(pos[0]), float(pos[1]), float(pos[2]))
            self.god_camera.yaw = float(self.camera_config.get("yaw", 0.0))
            self.god_camera.pitch = float(self.camera_config.get("pitch", 0.0))
            if "distance" in self.camera_config:
                self.god_camera.distance = float(self.camera_config["distance"])
            if "shoulder_offset" in self.camera_config:
                self.god_camera.shoulder_offset = float(self.camera_config["shoulder_offset"])
        self.active_camera = self.god_camera

        raw_light = cfg.get("lighting")
        self.lighting_config = dict(raw_light) if isinstance(raw_light, dict) else {}

        self.lights.clear()
        raw_lights = cfg.get("lights")
        if isinstance(raw_lights, list):
            from graphic_kit.g3d.light3d import PointLight3D
            for l_entry in raw_lights:
                if isinstance(l_entry, dict):
                    self.lights.append(PointLight3D.from_spec(l_entry))

        # Сначала читаем явные коллайдеры из манифеста (если заданы вручную)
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

        # Затем строим процедурную архитектуру (полы, стены, проёмы, лестницы) и её коллайдеры
        self._build_geometry(cfg.get("geometry"))

    def build(self, spec: dict[str, Any]) -> World3D:
        """Build 3D world environment, spawn entities, and attach initial camera target if configured."""
        super().build(spec)
        target_ref = self.camera_config.get("target")
        if target_ref:
            cam_mode = self.camera_config.get("mode")
            self.watch(target_ref, mode=str(cam_mode) if cam_mode else None)
        return self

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
            self.static_models.clear()
            self.lights.clear()
            self.god_camera.target = None
            self.god_camera.mode = "free"
            self.active_camera = self.god_camera

    def _create_entity_from_spec(self, spec: dict[str, Any], index: int) -> GameObject3D:
        """Instantiate a `GameObject3D` (or `Door3D`) from a manifest/prefab entry."""
        cfg = dict(spec)

        model_ref = cfg.get("model")
        if isinstance(model_ref, str) and model_ref.strip() in self.models:
            cfg["model"] = self.models[model_ref.strip()]

        if cfg.get("entity_type") == "door" or "door_type" in cfg:
            from game_kit.worlds.world3d.door3d import Door3D
            return Door3D.from_spec(cfg)

        if cfg.get("entity_type") in ("sky", "sky_dome"):
            from game_kit.worlds.world3d.sky3d import SkyDome3D
            return SkyDome3D.from_spec(cfg)
        
        obj = GameObject3D.from_spec(cfg)
        if obj.team:
            obj.team_id = self.teams.get_team_id(obj.team)
        return obj

    def update(self, dt: float) -> None:
        """Advance simulation, physics, collisions, and update active camera."""
        super().update(dt)
        if self.active_camera is not None:
            self.active_camera.update(dt, self)

    def update_world(self, dt: float) -> None:
        """Apply optional world gravity and advance all active 3D entities."""
        for entity in list(self.entities):
            if entity.destroyed:
                continue
            if entity.rigid_body is not None and self.gravity != 0.0:
                entity.rigid_body.add_force(0.0, self.gravity * entity.rigid_body.mass, 0.0)
            entity.update(dt, self)

    # ------------------------------------------------------------------ #
    #  Declarative 3D Architecture Builder
    # ------------------------------------------------------------------ #

    def _build_geometry(self, items: Any) -> None:
        """Build procedural static geometry models & colliders from a declarative `geometry` list."""
        self.static_models.clear()
        if not isinstance(items, list) or not items:
            return

        from asset_kit.manager.asset_manager import AssetManager
        from graphic_kit.g3d.factories.model_factory import ModelFactory

        assets = AssetManager.default()

        for entry in items:
            if not isinstance(entry, dict):
                continue

            tex_name = entry.get("texture")
            tex = assets.load_texture(str(tex_name)) if tex_name else None

            bark_name = entry.get("bark_texture") or entry.get("trunk_texture")
            bark_tex = assets.load_texture(str(bark_name)) if bark_name else None

            raw_col = entry.get("color")
            if isinstance(raw_col, (list, tuple)) and len(raw_col) >= 3:
                color = (
                    float(raw_col[0]),
                    float(raw_col[1]),
                    float(raw_col[2]),
                    float(raw_col[3]) if len(raw_col) >= 4 else 1.0,
                )
            else:
                color = (1.0, 1.0, 1.0, 1.0)

            model, local_boxes = ModelFactory.build_geometry(
                entry,
                texture=tex,
                bark_texture=bark_tex,
                color=color,
            )
            if model is None:
                continue

            raw_pos = entry.get("position") or entry.get("pos") or (0.0, 0.0, 0.0)
            px = float(raw_pos[0]) if len(raw_pos) >= 1 else 0.0
            py = float(raw_pos[1]) if len(raw_pos) >= 2 else 0.0
            pz = float(raw_pos[2]) if len(raw_pos) >= 3 else 0.0

            rot_y = float(entry.get("rot_y", entry.get("angle", 0.0)))
            if str(entry.get("axis", "")).lower() == "zy":
                rot_y += 90.0

            raw_scale = entry.get("scale")
            if isinstance(raw_scale, (int, float)):
                sx = sy = sz = float(raw_scale)
            elif isinstance(raw_scale, (list, tuple)) and len(raw_scale) >= 3:
                sx, sy, sz = float(raw_scale[0]), float(raw_scale[1]), float(raw_scale[2])
            else:
                sx = sy = sz = 1.0

            uniform_scale = (sx + sy + sz) / 3.0
            self.static_models.append((model, (px, py, pz), uniform_scale, rot_y, (0.0, 0.0, 0.0)))
            
            solid = bool(entry.get("solid", True))
            if solid and local_boxes:
                rad = math.radians(rot_y)
                cos_y = math.cos(rad)
                sin_y = math.sin(rad)

                for bx0, by0, bz0, bx1, by1, bz1 in local_boxes:
                    corners = (
                        (bx0 * sx, bz0 * sz),
                        (bx1 * sx, bz0 * sz),
                        (bx1 * sx, bz1 * sz),
                        (bx0 * sx, bz1 * sz),
                    )
                    xs = [lx * cos_y + lz * sin_y for lx, lz in corners]
                    zs = [-lx * sin_y + lz * cos_y for lx, lz in corners]
                    self.add_static_collider(
                        px + min(xs),
                        py + by0 * sy,
                        pz + min(zs),
                        px + max(xs),
                        py + by1 * sy,
                        pz + max(zs),
                    )

    # ------------------------------------------------------------------ #
    #  3D Environment & Entity Collision Resolution
    # ------------------------------------------------------------------ #

    def _push_entity_out_of_environment(self, entity: GameObject3D) -> None:
        """Resolve ground plane and static world AABB collisions (including step-up for stairs)."""
        col = entity.collider
        if not isinstance(col, Collider3D) or col.is_trigger:
            return

        rb = entity.rigid_body

        # 1. Плоскость земли (ground_y)
        if self.ground_y is not None:
            _min_x, min_y, _min_z, _max_x, _max_y, _max_z = col.get_world_aabb(entity.transform)
            if self.ground_y > min_y:
                pen = self.ground_y - min_y
                entity.transform.ty += pen
                if rb is not None:
                    rest = float(entity.props.get("restitution", rb.restitution))
                    rb.reflect_velocity_3d(0.0, 1.0, 0.0, restitution=rest)
                self._dispatch_collision(entity, None, (0.0, 1.0, 0.0), pen, False)

        # 2. Статические препятствия мира (стены, проёмы, ступеньки лестниц)
        step_height = float(entity.props.get("step_height", 0.35))
        for box in self.static_colliders:
            hit, nx, ny, nz, pen = col.collide_aabb(entity.transform, box)
            if hit and pen > 0.0:
                ent_box = col.get_world_aabb(entity.transform)
                rise = box[4] - ent_box[1]
                # Автоподъём по ступеньке при горизонтальном касании невысокого препятствия
                if 0.5 > abs(ny) and step_height >= rise > 0.0:
                    entity.transform.ty += rise + 1e-3
                    if any(col.collide_aabb(entity.transform, b)[0] for b in self.static_colliders):
                        entity.transform.ty -= rise + 1e-3
                    else:
                        continue

                entity.transform.tx += nx * pen
                entity.transform.ty += ny * pen
                entity.transform.tz += nz * pen
                if rb is not None:
                    rest = float(entity.props.get("restitution", rb.restitution))
                    rb.reflect_velocity_3d(nx, ny, nz, restitution=rest)
                self._dispatch_collision(entity, None, (nx, ny, nz), pen, False)

    def _resolve_environment_collisions(self) -> None:
        """Keep all solid 3D entities above `ground_y` and outside `static_colliders`."""
        for entity in self.entities:
            if not entity.destroyed:
                self._push_entity_out_of_environment(entity)

    def _resolve_entity_collisions(self) -> None:
        """Resolve dynamic RigidBody pairs via mixin, plus kinematic/pushable 3D entities."""
        super()._resolve_entity_collisions()

        items = [
            e for e in self.entities
            if not e.destroyed and isinstance(e.collider, Collider3D)
        ]
        n = len(items)
        for i in range(n):
            a = items[i]
            if a.destroyed:
                continue
            rb_a = a.rigid_body
            col_a: Collider3D = a.collider

            for j in range(i + 1, n):
                b = items[j]
                if b.destroyed:
                    continue
                rb_b = b.rigid_body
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

        for entity in items:
            if entity.rigid_body is not None:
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
            if entity.destroyed:
                continue
            col = entity.collider
            if not isinstance(col, Collider3D):
                continue
            if col.is_trigger and not include_triggers:
                continue

            hit, dist = col.raycast(ox, oy, oz, dx, dy, dz, entity.transform)
            if hit and best_dist > dist >= 0.0:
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
            if hit and best_dist > dist >= 0.0:
                best_dist = dist
                found = True

        return best_dist if found else None


    #----------------------------------------------------------------------------
    #
    #-----------------------------------------------------------------------------
    def toggle_nearest_door(self, actor: Any, max_distance: float = 2.6) -> Any:
        """Toggle the closest `Door3D` entity near `actor`."""
        if actor is None:
            return None
        from game_kit.worlds.world3d.door3d import Door3D

        best_door = None
        best_dist = float(max_distance)
        for ent in self.entities:
            if not isinstance(ent, Door3D) or ent.destroyed or ent.door_type == "revolving":
                continue
            ax, ay, az = ent.anchor_pos
            dist = math.hypot(ax - float(actor.x), az - float(actor.z))
            if abs(ay - float(actor.y)) <= ent.door_height and best_dist >= dist:
                best_dist = dist
                best_door = ent

        if best_door is not None:
            best_door.toggle()
        return best_door