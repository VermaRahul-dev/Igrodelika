"""Declarative YAML/dict builder for `World2D` environments, parallax layers, tilemaps, cameras, and entities."""

from __future__ import annotations

from typing import Any

from game_kit.world.world_builder import WorldBuilder
from game_kit.worlds.world2d.camera2d import Camera2D
from game_kit.worlds.world2d.environment2d import PointLight2D
from game_kit.worlds.world2d.object_builder import Object2DBuilder
from graphic_kit.g2d.renderers.scene2d_renderer import ParallaxLayer2D


class World2DBuilder(WorldBuilder):
    """Stateless declarative builder populating `World2D` from a manifest dictionary."""

    @classmethod
    def build_environment(cls, world: Any, cfg: dict[str, Any]) -> None:
        env = world.environment
        env.mode = str(cfg.get("mode", env.mode)).strip().lower()

        raw_grav = cfg.get("gravity")
        if isinstance(raw_grav, (list, tuple)) and len(raw_grav) >= 2:
            env.gravity = (float(raw_grav[0]), float(raw_grav[1]))
        elif isinstance(raw_grav, (int, float)):
            env.gravity = (0.0, float(raw_grav))

        raw_wind = cfg.get("wind")
        if isinstance(raw_wind, (list, tuple)) and len(raw_wind) >= 2:
            env.wind = (float(raw_wind[0]), float(raw_wind[1]))

        if "ground_y" in cfg:
            gy = cfg["ground_y"]
            env.ground_y = float(gy) if gy is not None else None

        raw_fb = cfg.get("floor_bounds")
        if isinstance(raw_fb, (list, tuple)) and len(raw_fb) >= 2:
            env.floor_bounds = (float(raw_fb[0]), float(raw_fb[1]))

        if "lane_tolerance" in cfg:
            lt = cfg["lane_tolerance"]
            env.lane_tolerance = float(lt) if lt is not None else None
            if hasattr(world.collision_resolver, "lane_tolerance"):
                world.collision_resolver.lane_tolerance = env.lane_tolerance

        raw_amb = cfg.get("ambient_color")
        if isinstance(raw_amb, (list, tuple)) and len(raw_amb) >= 3:
            env.ambient_color = (
                float(raw_amb[0]),
                float(raw_amb[1]),
                float(raw_amb[2]),
                float(raw_amb[3]) if len(raw_amb) >= 4 else 1.0,
            )

        # 1. Параллакс-слои фона и переднего плана
        for idx, layer_spec in enumerate(cfg.get("parallax") or cfg.get("layers") or ()):
            if not isinstance(layer_spec, dict):
                continue
            raw_tint = layer_spec.get("tint", (1.0, 1.0, 1.0, 1.0))
            tint = (
                float(raw_tint[0]),
                float(raw_tint[1]),
                float(raw_tint[2]),
                float(raw_tint[3]) if len(raw_tint) >= 4 else 1.0,
            )
            env.add_parallax_layer(
                ParallaxLayer2D(
                    layer_id=str(layer_spec.get("id") or f"layer_{idx}"),
                    visual=layer_spec.get("visual") or layer_spec.get("texture") or layer_spec.get("color"),
                    z_layer=int(layer_spec.get("z_layer", -10)),
                    parallax_x=float(layer_spec.get("parallax_x", layer_spec.get("parallax", 1.0))),
                    parallax_y=float(layer_spec.get("parallax_y", layer_spec.get("parallax", 1.0))),
                    scroll_speed_x=float(layer_spec.get("scroll_speed_x", 0.0)),
                    scroll_speed_y=float(layer_spec.get("scroll_speed_y", 0.0)),
                    width=float(layer_spec["width"]) if "width" in layer_spec else None,
                    height=float(layer_spec["height"]) if "height" in layer_spec else None,
                    y=float(layer_spec.get("y", layer_spec.get("offset_y", 0.0))),
                    repeat_x=bool(layer_spec.get("repeat_x", True)),
                    repeat_y=bool(layer_spec.get("repeat_y", False)),
                    tint=tint,
                    shader=layer_spec.get("shader"),
                    visible=bool(layer_spec.get("visible", True)),
                )
            )

        # 2. Статические 2D AABB препятствия (стены, платформы)
        for box_spec in cfg.get("colliders") or cfg.get("walls") or ():
            if isinstance(box_spec, (list, tuple)) and len(box_spec) >= 4:
                world.collision_resolver.add_static_collider(
                    float(box_spec[0]), float(box_spec[1]), float(box_spec[2]), float(box_spec[3])
                )
            elif isinstance(box_spec, dict):
                x, y = float(box_spec.get("x", 0.0)), float(box_spec.get("y", 0.0))
                w, h = float(box_spec.get("width", 32.0)), float(box_spec.get("height", 32.0))
                world.collision_resolver.add_static_collider(x, y, x + w, y + h)

        # 3. Точечные 2D-источники света
        for idx, l_spec in enumerate(cfg.get("lights") or ()):
            if not isinstance(l_spec, dict):
                continue
            raw_col = l_spec.get("color", (1.0, 0.85, 0.55, 1.0))
            col = (
                float(raw_col[0]),
                float(raw_col[1]),
                float(raw_col[2]),
                float(raw_col[3]) if len(raw_col) >= 4 else 1.0,
            )
            env.add_light(
                PointLight2D(
                    light_id=str(l_spec.get("id") or f"light2d_{idx}"),
                    x=float(l_spec.get("x", 0.0)),
                    y=float(l_spec.get("y", 0.0)),
                    radius=float(l_spec.get("radius", 200.0)),
                    color=col,
                    intensity=float(l_spec.get("intensity", 1.0)),
                    enabled=bool(l_spec.get("enabled", True)),
                )
            )

    @classmethod
    def create_entity(cls, world: Any, spec: dict[str, Any], index: int = 0) -> Any:
        ent = Object2DBuilder.build(spec)
        if ent is not None:
            world.add_entity(ent)
        return ent

    @classmethod
    def post_build(cls, world: Any, cfg: dict[str, Any]) -> None:
        cam_cfg = cfg.get("camera")
        if isinstance(cam_cfg, dict):
            cam_kwargs = dict(cam_cfg)
            target_id = cam_kwargs.pop("target", None)
            sec_id = cam_kwargs.pop("secondary_target", None)
            if world.active_camera is None:
                world.active_camera = Camera2D(**cam_kwargs)
            else:
                for k, v in cam_kwargs.items():
                    if hasattr(world.active_camera, k):
                        setattr(world.active_camera, k, v)

            if isinstance(target_id, str):
                target_ent = world.entities.get(target_id)
                if target_ent is not None:
                    world.active_camera.attach(target_ent, snap=True)
            if isinstance(sec_id, str):
                world.active_camera.secondary_target = world.entities.get(sec_id)
