"""3D simulation world with Model catalog, ground plane collisions, and 3D raycasting."""

from __future__ import annotations

from typing import Any

from game_engine.world import World
from game_engine.worlds.world3d.object3d import GameObject3D
from math_kit import Collider3D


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

    def _build_environment(self, cfg: dict[str, Any]) -> None:
        """Read 3D scene settings (`ground_y`, `gravity`, `models`, `camera`, `lighting`)."""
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

    def _create_entity_from_spec(self, spec: dict[str, Any], index: int) -> GameObject3D:
        """Instantiate a `GameObject3D` from a manifest/prefab entry."""
        cfg = dict(spec)
        if "id" not in cfg and "entity_id" not in cfg:
            cfg["entity_id"] = f"obj3d_{index}"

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

    def _resolve_environment_collisions(self) -> None:
        """Keep dynamic 3D bodies above `ground_y` if a ground plane is configured."""
        if self.ground_y is None:
            return

        gy = self.ground_y
        for entity in self.entities:
            if getattr(entity, "destroyed", False):
                continue
            rb = getattr(entity, "rigid_body", None)
            col = getattr(entity, "collider", None)
            if rb is None or not isinstance(col, Collider3D) or col.is_trigger:
                continue

            min_pt, _ = col.get_world_aabb(entity.transform)
            bottom_y = float(min_pt[1])
            if gy > bottom_y:
                pen = gy - bottom_y
                entity.transform.ty += pen
                rest = float(entity.props.get("restitution", 0.0)) if hasattr(entity, "props") else 0.0
                rb.reflect_velocity_3d(0.0, 1.0, 0.0, restitution=rest)
                self._dispatch_collision(entity, None, (0.0, 1.0, 0.0), pen, False)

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

        for entity in self.entities:
            if getattr(entity, "destroyed", False):
                continue
            col = getattr(entity, "collider", None)
            if not isinstance(col, Collider3D):
                continue
            if col.is_trigger and not include_triggers:
                continue

            hit, dist, normal = col.raycast(entity.transform, origin, direction, best_dist)
            if hit and best_dist > dist:
                best_dist = dist
                best_hit = (entity, dist, normal)

        return best_hit