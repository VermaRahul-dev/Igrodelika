"""Stateless declarative builder for `World3D` environments, lighting, cameras, geometry, and entities."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from game_kit.world.world_builder import WorldBuilder
from game_kit.worlds.world3d.camera3d import Camera3D
from game_kit.worlds.world3d.object_builder import Object3DBuilder

if TYPE_CHECKING:
    from game_kit.worlds.world3d.object3d import GameObject3D
    from game_kit.worlds.world3d.world3d import World3D


class World3DBuilder(WorldBuilder):
    """Stateless builder populating a `World3D` instance from a scene specification dictionary."""

    # Geometry types that automatically build a triangle-mesh collider when no box list is provided
    MESH_COLLIDER_TYPES: frozenset[str] = frozenset({"mountain", "terrain", "hill", "slope", "ramp"})

    @classmethod
    def build_environment(cls, world: World3D, cfg: dict[str, Any]) -> None:  # type: ignore[override]
        """Read 3D scene settings and populate world environment state."""
        if not cfg:
            return

        cls._apply_physics_settings(world, cfg)
        cls._apply_models_catalog(world, cfg.get("models"))
        cls._build_camera(world, cfg.get("camera"))
        cls._build_lighting(world, cfg.get("lighting"), cfg.get("lights"))
        cls._build_explicit_colliders(world, cfg.get("colliders"))
        cls._build_geometry(world, cfg.get("geometry"))

    @classmethod
    def post_build(cls, world: World3D, cfg: dict[str, Any]) -> None:  # type: ignore[override]
        """Attach initial camera target after entities have been spawned."""
        target_ref = world.camera_config.get("target")
        if target_ref:
            cam_mode = world.camera_config.get("mode")
            world.watch(target_ref, mode=str(cam_mode) if cam_mode else None)

    @classmethod
    def create_entity(
        cls,
        world: World3D,
        spec: dict[str, Any],
        idx: int = 0,
        **overrides: Any,
    ) -> GameObject3D:
        """Instantiate a 3D entity (standard object, door, sky dome, etc.) via `Object3DBuilder`."""
        cfg: dict[str, Any] = dict(spec)
        if overrides:
            cfg.update(overrides)
        if "id" not in cfg and "entity_id" not in cfg:
            base = str(cfg.get("type") or cfg.get("entity_type") or "entity")
            cfg["id"] = f"{base}_{idx}"
        return Object3DBuilder.build(cfg)



    # ------------------------------------------------------------------ #
    #  Environment building steps
    # ------------------------------------------------------------------ #

    @staticmethod
    def _apply_physics_settings(world: World3D, cfg: dict[str, Any]) -> None:
        if "ground_y" in cfg:
            raw_gy = cfg["ground_y"]
            world.ground_y = float(raw_gy) if raw_gy is not None else None
        if "gravity" in cfg:
            world.gravity = float(cfg["gravity"])

    @staticmethod
    def _apply_models_catalog(world: World3D, raw_models: Any) -> None:
        world.models = dict(raw_models) if isinstance(raw_models, dict) else {}

    @staticmethod
    def _build_camera(world: World3D, raw_cam: Any) -> None:
        cam_cfg = dict(raw_cam) if isinstance(raw_cam, dict) else {}
        world.camera_config = cam_cfg

        cam = Camera3D(mode="free")
        if cam_cfg:
            pos = cam_cfg.get("position") or cam_cfg.get("pos") or (0.0, 1.6, 4.0)
            cam.position = (float(pos[0]), float(pos[1]), float(pos[2]))
            cam.yaw = float(cam_cfg.get("yaw", 0.0))
            cam.pitch = float(cam_cfg.get("pitch", 0.0))
            if "distance" in cam_cfg:
                cam.distance = float(cam_cfg["distance"])
            if "shoulder_offset" in cam_cfg:
                cam.shoulder_offset = float(cam_cfg["shoulder_offset"])

        world.god_camera = cam
        world.active_camera = cam

    @staticmethod
    def _build_lighting(world: World3D, raw_lighting: Any, raw_lights: Any) -> None:
        world.lighting_config = dict(raw_lighting) if isinstance(raw_lighting, dict) else {}
        world.lights.clear()

        if isinstance(raw_lights, list):
            from graphic_kit.g3d.light3d import PointLight3D

            for entry in raw_lights:
                if isinstance(entry, dict):
                    world.lights.append(PointLight3D.from_spec(entry))

    @staticmethod
    def _build_explicit_colliders(world: World3D, raw_cols: Any) -> None:
        world.static_colliders.clear()
        if not isinstance(raw_cols, list):
            return

        for entry in raw_cols:
            if isinstance(entry, dict):
                if "min" in entry and "max" in entry:
                    mn, mx = entry["min"], entry["max"]
                    world.add_static_collider(mn[0], mn[1], mn[2], mx[0], mx[1], mx[2])
                elif "pos" in entry and "size" in entry:
                    px, py, pz = entry["pos"]
                    sx, sy, sz = entry["size"]
                    world.add_static_collider(
                        px - sx * 0.5, py - sy * 0.5, pz - sz * 0.5,
                        px + sx * 0.5, py + sy * 0.5, pz + sz * 0.5,
                    )
            elif isinstance(entry, (list, tuple)) and len(entry) >= 6:
                world.add_static_collider(*entry[:6])

    @classmethod
    def _build_geometry(cls, world: World3D, items: Any) -> None:
        """Build static visual models and attach AABB or triangle-mesh colliders."""
        world.static_models.clear()
        world.static_mesh_colliders.clear()
        if not isinstance(items, list) or not items:
            return

        from asset_kit.manager.asset_manager import AssetManager
        from graphic_kit.g3d.factories.model_factory import ModelFactory
        from math_kit import Transform

        assets = AssetManager.default()

        for entry in items:
            if not isinstance(entry, dict):
                continue

            tex_name = entry.get("texture")
            tex = assets.load_texture(str(tex_name)) if tex_name else None

            extra_textures = {
                k: assets.load_texture(str(v))
                for k, v in entry.items()
                if k.endswith("_texture") and isinstance(v, str) and v
            }

            geom_type = str(entry.get("type", "")).strip().lower()
            default_shader = "foliage_wind" if geom_type in ("grass", "grass_patch", "meadow") else None
            shader_name = entry.get("shader", default_shader)
            shader_obj = assets.load_shader(str(shader_name)) if shader_name else None

            pos = cls._parse_vec3(entry.get("position") or entry.get("pos"))
            rot_y = float(entry.get("rot_y", entry.get("angle", 0.0)))
            if str(entry.get("axis", "")).lower() == "zy":
                rot_y += 90.0

            conform_mode = str(entry.get("conform", "flat")).strip().lower()
            max_slope = float(entry.get("max_slope", 48.0))
            surface_sampler = None
            if conform_mode in ("surface", "top"):
                px, py, pz = pos
                rad = math.radians(rot_y)
                cos_y, sin_y = math.cos(rad), math.sin(rad)

                def _sample_local(
                    lx,
                    lz,
                    ox=px,
                    oy=py,
                    oz=pz,
                    cy=cos_y,
                    sy=sin_y,
                    cm=conform_mode,
                    ms=max_slope,
                ):
                    wx = lx * cy + lz * sy + ox
                    wz = -lx * sy + lz * cy + oz
                    ys, mask = world.sample_surface(wx, wz, mode=cm, max_slope_deg=ms)
                    return ys - oy, mask

                surface_sampler = _sample_local

            color = cls._parse_rgba(entry.get("color"))
            model, local_boxes = ModelFactory.build_geometry(
                entry,
                texture=tex,
                shader=shader_obj,
                surface_sampler=surface_sampler,
                color=color,
                **extra_textures,
            )
            if model is None:
                continue

            sx, sy, sz = cls._parse_scale(entry.get("scale"))
            uniform_scale = (sx + sy + sz) / 3.0
            world.static_models.append((model, pos, uniform_scale, rot_y, (0.0, 0.0, 0.0)))

            if not bool(entry.get("solid", True)):
                continue

            col_mode = str(entry.get("collider", "")).strip().lower()
            use_mesh_collider = col_mode == "mesh" or (
                not local_boxes and geom_type in cls.MESH_COLLIDER_TYPES
            )

            if use_mesh_collider:
                mesh_tf = Transform(
                    x=pos[0], y=pos[1], z=pos[2],
                    ry=rot_y,
                    sx=uniform_scale, sy=uniform_scale, sz=uniform_scale,
                )
                world.add_static_mesh_collider(model, mesh_tf)
            elif local_boxes:
                cls._register_rotated_boxes(world, local_boxes, pos, (sx, sy, sz), rot_y)

            
    @staticmethod
    def _register_rotated_boxes(
        world: World3D,
        local_boxes: list[tuple[float, float, float, float, float, float]],
        pos: tuple[float, float, float],
        scale: tuple[float, float, float],
        rot_y: float,
    ) -> None:
        px, py, pz = pos
        sx, sy, sz = scale
        rad = math.radians(rot_y)
        cos_y, sin_y = math.cos(rad), math.sin(rad)

        for bx0, by0, bz0, bx1, by1, bz1 in local_boxes:
            corners = (
                (bx0 * sx, bz0 * sz),
                (bx1 * sx, bz0 * sz),
                (bx1 * sx, bz1 * sz),
                (bx0 * sx, bz1 * sz),
            )
            xs = [lx * cos_y + lz * sin_y for lx, lz in corners]
            zs = [-lx * sin_y + lz * cos_y for lx, lz in corners]
            world.add_static_collider(
                px + min(xs), py + by0 * sy, pz + min(zs),
                px + max(xs), py + by1 * sy, pz + max(zs),
            )

    @staticmethod
    def _parse_rgba(raw_col: Any) -> tuple[float, float, float, float]:
        if isinstance(raw_col, (list, tuple)) and len(raw_col) >= 3:
            return (
                float(raw_col[0]),
                float(raw_col[1]),
                float(raw_col[2]),
                float(raw_col[3]) if len(raw_col) >= 4 else 1.0,
            )
        return (1.0, 1.0, 1.0, 1.0)

    @staticmethod
    def _parse_vec3(raw: Any) -> tuple[float, float, float]:
        if isinstance(raw, (list, tuple)):
            return (
                float(raw[0]) if len(raw) >= 1 else 0.0,
                float(raw[1]) if len(raw) >= 2 else 0.0,
                float(raw[2]) if len(raw) >= 3 else 0.0,
            )
        return (0.0, 0.0, 0.0)

    @staticmethod
    def _parse_scale(raw_scale: Any) -> tuple[float, float, float]:
        if isinstance(raw_scale, (int, float)):
            s = float(raw_scale)
            return (s, s, s)
        if isinstance(raw_scale, (list, tuple)) and len(raw_scale) >= 3:
            return (float(raw_scale[0]), float(raw_scale[1]), float(raw_scale[2]))
        return (1.0, 1.0, 1.0)
