"""Declarative builder for `GameObject` instances from manifest/prefab dictionaries."""

from __future__ import annotations

from typing import Any

from game_kit.go.components.appearance2d import Appearance2D
from game_kit.go.components.facing import FacingController
from game_kit.go.components.visual_slots import VisualSlots
from game_kit.go.game_object import GameObject
from math_kit import Collider2D, Collider3D, RigidBody, Transform


class GameObjectBuilder:
    """Parses prefab/manifest dictionaries into `GameObject` keyword arguments or instances."""

    @classmethod
    def build(cls, spec: dict[str, Any], **overrides: Any) -> GameObject:
        """Instantiate a `GameObject` from a dictionary specification."""
        cfg: dict[str, Any] = dict(spec)
        if overrides:
            cfg.update(overrides)

        raw_props = cfg.get("props")
        kwargs = cls.parse_base_kwargs(cfg)
        if kwargs.get("appearance") is None and not kwargs.get("is_3d", False):
            kwargs["appearance"] = cls.build_appearance_2d(cfg)

        obj = GameObject(**kwargs)
        if raw_props:
            obj.props = raw_props
        return obj

    @classmethod
    def parse_base_kwargs(cls, cfg: dict[str, Any]) -> dict[str, Any]:
        """Extract normalized `GameObject` constructor arguments from `cfg`."""
        team = cfg.get("team")
        team_id = int(cfg.get("team_id", 1 if team == "enemy" else 0))

        transform = cls._build_transform(cfg)
        rigid_body = cls._build_rigid_body(cfg.get("rigid_body"))
        collider = cls._build_collider_2d(cfg)
        facing = cls._build_facing(cfg)
        slots = cls._build_slots(cfg.get("slots"))

        raw_sounds = cfg.get("sounds")
        if isinstance(raw_sounds, str):
            initial_state = str(cfg.get("initial_state") or cfg.get("state") or "default").lower()
            sounds: dict[str, Any] = {"default": raw_sounds}
            if initial_state != "default":
                sounds[initial_state] = raw_sounds
        elif isinstance(raw_sounds, dict):
            sounds = dict(raw_sounds)
        else:
            sounds = {}

        kwargs: dict[str, Any] = {
            "kind": str(cfg.get("kind") or cfg.get("type") or "entity"),
            "entity_type": str(cfg.get("entity_type") or "unit"),
            "team": team,
            "team_id": team_id,
            "tags": cfg.get("tags") or (),
            "immune_tags": cfg.get("immune_tags") or (),
            "sounds": sounds,
            "z_layer": cfg.get("z_layer"),
            "selectable": cfg.get("selectable"),
            "group_selectable": cfg.get("group_selectable"),
            "is_3d": bool(cfg.get("is_3d", False)),
            "transform": transform,
            "rigid_body": rigid_body,
            "collider": collider,
            "facing": facing,
            "slots": slots,
            "lifetime": cfg.get("lifetime"),
            "auto_remove": cfg.get("auto_remove"),
        }

        entity_id = cfg.get("entity_id") or cfg.get("id")
        if entity_id is not None:
            kwargs["entity_id"] = str(entity_id)

        return kwargs

    @staticmethod
    def build_appearance_2d(cfg: dict[str, Any]) -> Appearance2D:
        """Build an `Appearance2D` module from sprite/visuals keys in `cfg`."""
        raw_visuals = cfg.get("visuals") or cfg.get("assets")
        initial_state = str(cfg.get("initial_state") or cfg.get("state") or "default").lower()

        if isinstance(raw_visuals, str):
            visuals: dict[str, Any] = {"default": raw_visuals}
            if initial_state != "default":
                visuals[initial_state] = raw_visuals
        elif isinstance(raw_visuals, (list, tuple)):
            visuals = {"default": tuple(raw_visuals)}
            if initial_state != "default":
                visuals[initial_state] = tuple(raw_visuals)
        elif isinstance(raw_visuals, dict):
            visuals = dict(raw_visuals)
        else:
            visuals = {}

        raw_tint = cfg.get("tint_color") or cfg.get("tint")
        tint_color = (
            (float(raw_tint[0]), float(raw_tint[1]), float(raw_tint[2]), float(raw_tint[3]))
            if isinstance(raw_tint, (list, tuple)) and len(raw_tint) >= 4
            else (1.0, 1.0, 1.0, 1.0)
        )

        return Appearance2D(
            visuals=visuals,
            overlay_layers=cfg.get("overlay_layers"),
            current_visual=cfg.get("current_visual"),
            flip_x=bool(cfg.get("flip_x", False)),
            flip_y=bool(cfg.get("flip_y", False)),
            state=initial_state,
            tint_color=tint_color,
            visible=bool(cfg.get("visible", True)),
            playing=bool(cfg.get("playing", True)),
        )

    # ------------------------------------------------------------------ #
    #  Internal module builders
    # ------------------------------------------------------------------ #

    @staticmethod
    def _build_transform(cfg: dict[str, Any]) -> Transform:
        raw_pos = cfg.get("position") or cfg.get("pos")
        if isinstance(raw_pos, (list, tuple)) and len(raw_pos) >= 2:
            x = float(raw_pos[0])
            y = float(raw_pos[1])
            z = float(raw_pos[2]) if len(raw_pos) >= 3 else 0.0
        else:
            x = float(cfg.get("x", 0.0))
            y = float(cfg.get("y", 0.0))
            z = float(cfg.get("z", 0.0))

        rx = float(cfg.get("rx", 0.0))
        ry = float(cfg.get("ry", 0.0))
        rz = float(cfg.get("rz", cfg.get("angle", 0.0)))

        raw_scale = cfg.get("scale")
        if isinstance(raw_scale, (list, tuple)) and len(raw_scale) >= 2:
            sx = float(raw_scale[0])
            sy = float(raw_scale[1])
            sz = float(raw_scale[2]) if len(raw_scale) >= 3 else 1.0
        elif isinstance(raw_scale, (int, float)):
            sx = sy = sz = float(raw_scale)
        else:
            sx = float(cfg.get("scale_x", 1.0))
            sy = float(cfg.get("scale_y", 1.0))
            sz = float(cfg.get("scale_z", 1.0))

        return Transform(x=x, y=y, z=z, rx=rx, ry=ry, rz=rz, sx=sx, sy=sy, sz=sz)

    @staticmethod
    def _build_rigid_body(rb_cfg: Any) -> RigidBody | None:
        if not isinstance(rb_cfg, dict):
            return None
        return RigidBody(
            mass=float(rb_cfg.get("mass", 1.0)),
            drag=float(rb_cfg.get("drag", 0.0)),
            restitution=float(rb_cfg.get("restitution", 0.0)),
        )

    @staticmethod
    def _build_collider_2d(cfg: dict[str, Any]) -> Collider2D | Collider3D | None:
        col_cfg = cfg.get("collider")
        if isinstance(col_cfg, dict):
            shape = str(col_cfg.get("shape", "rect")).strip().lower()
            offset = tuple(col_cfg.get("offset", (0.0, 0.0)))
            is_trigger = bool(col_cfg.get("is_trigger", False))

            if shape == "circle":
                return Collider2D.circle(
                    float(col_cfg.get("radius", 0.5)),
                    offset=offset,  # type: ignore[arg-type]
                    is_trigger=is_trigger,
                )
            if shape in ("rect", "box", "aabb"):
                sz = col_cfg.get("size") or col_cfg.get("half_extents") or (1.0, 1.0)
                if isinstance(sz, (list, tuple)) and len(sz) >= 2:
                    return Collider2D.rect(
                        float(sz[0]),
                        float(sz[1]),
                        offset=offset,  # type: ignore[arg-type]
                        is_trigger=is_trigger,
                    )
                return Collider2D.rect(
                    float(sz),
                    float(sz),
                    offset=offset,  # type: ignore[arg-type]
                    is_trigger=is_trigger,
                )
            if shape == "polygon":
                verts = col_cfg.get("vertices") or col_cfg.get("points") or []
                return Collider2D.polygon(
                    verts,
                    offset=offset,  # type: ignore[arg-type]
                    is_trigger=is_trigger,
                    concave=bool(col_cfg.get("concave", False)),
                )
            if shape == "sphere":
                return Collider3D.sphere(float(col_cfg.get("radius", 0.5)))

        if "bound_type" in cfg:
            btype = str(cfg["bound_type"]).strip().lower()
            bval = cfg.get("bound_value", 0.5)
            if btype == "circle":
                return Collider2D.circle(float(bval))
            if btype in ("rect", "box", "aabb"):
                if isinstance(bval, (list, tuple)) and len(bval) >= 2:
                    return Collider2D.rect(float(bval[0]) * 2.0, float(bval[1]) * 2.0)
                return Collider2D.rect(float(bval) * 2.0, float(bval) * 2.0)

        return None

    @staticmethod
    def _build_facing(cfg: dict[str, Any]) -> FacingController | None:
        facing_mode = cfg.get("facing_mode")
        if facing_mode and str(facing_mode).strip().lower() != "none":
            offset = cfg.get("facing_offset", cfg.get("angle_offset", 0.0))
            return FacingController(
                mode=str(facing_mode).strip().lower(),
                angle_offset=float(offset),
            )
        return None

    @staticmethod
    def _build_slots(raw_slots: Any) -> VisualSlots | None:
        if isinstance(raw_slots, dict) and raw_slots:
            return VisualSlots(raw_slots)
        return None
