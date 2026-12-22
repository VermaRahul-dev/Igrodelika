"""Declarative builder for `GameObject3D` instances and `Collider3D` setups."""

from __future__ import annotations

from typing import Any

from game_kit.go.builder import GameObjectBuilder
from game_kit.go.components.appearance3d import Appearance3D
from game_kit.worlds.world3d.object3d import GameObject3D
from graphic_kit.g3d.m3d.animation3d import compute_model_profile_boxes
from math_kit import Collider3D
from .door3d import Door3D
from .sky3d import SkyDome3D


class Object3DBuilder:
    """Constructs `GameObject3D` instances and configures their 3D appearance & colliders."""

    @classmethod
    def build(cls, spec: dict[str, Any], **overrides: Any) -> GameObject3D:
        cfg: dict[str, Any] = dict(spec)
        if overrides:
            cfg.update(overrides)
        cfg["is_3d"] = True

        cam_cfg = cfg.pop("camera", None)
        collider_spec = cfg.pop("collider", None)
        if collider_spec is None and "bounding" in cfg:
            collider_spec = cfg.pop("bounding")
        states_collider_spec = cfg.pop("colliders_by_state", None)

        base_kwargs = GameObjectBuilder.parse_base_kwargs(cfg)
        base_kwargs["collider"] = cls._build_explicit_collider(collider_spec)
        base_kwargs["appearance"] = cls._build_appearance_3d(cfg)

        fit_h = cfg.get("fit_height")
        obj = GameObject3D(
            **base_kwargs,
            camera=cam_cfg,
            fit_height=float(fit_h) if fit_h is not None else None,
        )

        rx = float(cfg.get("rx", 0.0))
        ry = float(cfg.get("ry", cfg.get("angle", 0.0)))
        rz = float(cfg.get("rz", 0.0))
        obj.transform.set_rotation(rx, ry, rz)
        if obj.transform_start is not None:
            obj.transform_start.set_rotation(rx, ry, rz)

        if obj.camera is not None:
            obj.camera.attach(obj, align_yaw=True)

        if bool(cfg.get("auto_collider", True)) and obj.collider is None and obj.render_model is not None:
            cls.build_auto_collider(obj, collider_spec)

        if isinstance(states_collider_spec, dict):
            for state_name, state_spec in states_collider_spec.items():
                st_col = cls._build_explicit_collider(state_spec)
                if st_col is not None:
                    obj.colliders_by_state[str(state_name).strip().lower()] = st_col
            if obj.state in obj.colliders_by_state:
                obj.collider = obj.colliders_by_state[obj.state]

        return obj

    # ------------------------------------------------------------------ #
    #  Appearance & Model resolution
    # ------------------------------------------------------------------ #

    @classmethod
    def _build_appearance_3d(cls, cfg: dict[str, Any]) -> Appearance3D:
        model_obj = cls._resolve_model(cfg.get("model"))

        raw_offset = cfg.get("model_offset", (0.0, 0.0, 0.0))
        model_offset = (
            float(raw_offset[0]),
            float(raw_offset[1]),
            float(raw_offset[2]) if len(raw_offset) >= 3 else 0.0,
        )

        raw_tint = cfg.get("tint_color") or cfg.get("tint")
        tint_color = (
            (float(raw_tint[0]), float(raw_tint[1]), float(raw_tint[2]), float(raw_tint[3]))
            if isinstance(raw_tint, (list, tuple)) and len(raw_tint) >= 4
            else (1.0, 1.0, 1.0, 1.0)
        )

        initial_state = str(cfg.get("initial_state") or cfg.get("state") or "idle").lower()

        return Appearance3D(
            model=model_obj,
            gpu_skinning=bool(cfg.get("gpu_skinning", True)),
            model_offset=model_offset,
            anim_speed=float(cfg.get("anim_speed", 1.0)),
            loop_anim=bool(cfg["loop_anim"]) if "loop_anim" in cfg else None,
            cast_shadow=bool(cfg.get("cast_shadow", True)),
            receive_shadow=bool(cfg.get("receive_shadow", True)),
            state=initial_state,
            tint_color=tint_color,
            visible=bool(cfg.get("visible", True)),
            playing=bool(cfg.get("playing", True)),
        )

    @staticmethod
    def _resolve_model(model_obj: Any) -> Any:
        if isinstance(model_obj, str) and model_obj.strip():
            from asset_kit.manager.asset_manager import AssetManager

            mgr = AssetManager.default()
            name = model_obj.strip()
            try:
                return mgr.load_model_bundle(name)
            except FileNotFoundError:
                return mgr.load_model(name)
        return model_obj

    # ------------------------------------------------------------------ #
    #  3D Colliders (explicit, compound & automatic profile boxes)
    # ------------------------------------------------------------------ #

    @classmethod
    def _build_explicit_collider(cls, collider_spec: Any) -> Collider3D | None:
        if not isinstance(collider_spec, dict):
            return None

        shape = str(collider_spec.get("shape") or collider_spec.get("type") or "aabb").strip().lower()
        raw_off = collider_spec.get("offset", (0.0, 0.0, 0.0))
        off3 = (
            float(raw_off[0]),
            float(raw_off[1]),
            float(raw_off[2]) if len(raw_off) >= 3 else 0.0,
        )
        is_trig = bool(collider_spec.get("is_trigger", False))

        if shape in ("complex", "compound") and isinstance(collider_spec.get("parts"), list):
            parts = [
                p for p in (cls._build_explicit_collider(item) for item in collider_spec["parts"])
                if p is not None
            ]
            return Collider3D.complex(parts, is_trigger=is_trig) if parts else None

        if shape == "sphere" and "radius" in collider_spec:
            return Collider3D.sphere(float(collider_spec["radius"]), offset=off3, is_trigger=is_trig)
        if shape in ("aabb", "box") and "size" in collider_spec:
            sz = collider_spec["size"]
            return Collider3D.aabb(
                size=(float(sz[0]), float(sz[1]), float(sz[2])),
                offset=off3,
                is_trigger=is_trig,
            )
        if shape == "mesh":
            src = collider_spec.get("mesh") or collider_spec.get("model")
            if src is not None:
                return Collider3D.from_mesh(src, is_trigger=is_trig)
        return None

    @classmethod
    def build_auto_collider(cls, obj: GameObject3D, collider_spec: Any = None) -> None:
        m = obj.render_model
        if m is None:
            return

        is_character = bool(obj.animator is not None or obj.entity_type == "unit")
        shape_mode, cfg = cls._parse_collider_spec(collider_spec, is_character=is_character)
        is_trigger = bool(cfg.get("is_trigger", False))

        if shape_mode == "mesh":
            source_model = obj.model or m
            obj.default_collider = Collider3D.from_mesh(source_model, is_trigger=is_trigger)
            obj.collider = obj.default_collider
            return

        if shape_mode in ("complex", "compound", "auto"):
            if cls._try_build_complex_colliders(obj, cfg, is_character=is_character, is_trigger=is_trigger):
                return

        if getattr(m, "bounding_type", None) == "aabb3d" and getattr(m, "bounding", None) is not None:
            cls._build_primitive_from_aabb(obj, m.bounding, shape_mode, is_character=is_character, is_trigger=is_trigger)

    @staticmethod
    def _parse_collider_spec(collider_spec: Any, *, is_character: bool) -> tuple[str, dict[str, Any]]:
        if isinstance(collider_spec, str):
            return collider_spec.strip().lower(), {}
        if isinstance(collider_spec, dict):
            mode = str(collider_spec.get("shape") or collider_spec.get("type") or "complex").strip().lower()
            return mode, collider_spec
        return ("complex" if is_character else "aabb"), {}

    @classmethod
    def _try_build_complex_colliders(
        cls,
        obj: GameObject3D,
        cfg: dict[str, Any],
        *,
        is_character: bool,
        is_trigger: bool,
    ) -> bool:
        slices = int(cfg.get("slices", 12))
        tolerance = float(cfg.get("tolerance", 0.08))
        ox_off, oy_off, oz_off = obj.model_offset
        source_model = obj.model or obj.render_model

        def _make_for_clip(clip_name: str | None) -> Collider3D | None:
            boxes = compute_model_profile_boxes(
                source_model,
                clip_name=clip_name,
                slices=slices,
                tolerance=tolerance,
                clamp_arm_span=is_character,
            )
            if not boxes:
                return None
            parts = [
                Collider3D.aabb(
                    size=sz,
                    offset=(ctr[0] + ox_off, ctr[1] + oy_off, ctr[2] + oz_off),
                    is_trigger=is_trigger,
                )
                for sz, ctr in boxes
            ]
            return Collider3D.complex(parts, is_trigger=is_trigger)

        if obj.animator is not None and obj.animator.clip_names:
            for clip in obj.animator.clip_names:
                col = _make_for_clip(clip)
                if col is not None:
                    obj.colliders_by_state[clip] = col

            obj.default_collider = (
                obj.colliders_by_state.get(obj.state)
                or next(iter(obj.colliders_by_state.values()), None)
            )
            obj.collider = obj.default_collider
            return obj.collider is not None

        base_complex = _make_for_clip(None)
        if base_complex is not None:
            obj.default_collider = base_complex
            obj.collider = base_complex
            return True

        return False

    @staticmethod
    def _build_primitive_from_aabb(
        obj: GameObject3D,
        bounding: tuple[float, float, float, float, float, float],
        shape_mode: str,
        *,
        is_character: bool,
        is_trigger: bool,
    ) -> None:
        min_x, min_y, min_z, max_x, max_y, max_z = bounding
        ox_off, oy_off, oz_off = obj.model_offset

        sx = max(0.05, float(max_x - min_x))
        sy = max(0.05, float(max_y - min_y))
        sz = max(0.05, float(max_z - min_z))
        ox = 0.5 * float(min_x + max_x) + ox_off
        oy = 0.5 * float(min_y + max_y) + oy_off
        oz = 0.5 * float(min_z + max_z) + oz_off

        if shape_mode == "sphere":
            rad = 0.5 * max(sx, sy, sz)
            obj.default_collider = Collider3D.sphere(rad, offset=(ox, oy, oz), is_trigger=is_trigger)
        else:
            if is_character:
                body_w = min(sx, max(sz * 1.4, sy * 0.35))
                sx = sz = body_w
            obj.default_collider = Collider3D.aabb(size=(sx, sy, sz), offset=(ox, oy, oz), is_trigger=is_trigger)

        obj.collider = obj.default_collider

    @classmethod
    def build_sky(cls, spec: dict[str, Any]) -> SkyDome3D:
        from asset_kit.manager.asset_manager import AssetManager
        from game_kit.go.components.appearance3d import Appearance3D
        from game_kit.worlds.world3d.sky3d import SkyDome3D
        from graphic_kit.g3d.factories.model_factory import ModelFactory
        from graphic_kit.g3d.factories.sky_factory import SkyFactory

        assets = AssetManager.default()
        radius = float(spec.get("radius", 48.0))
        rings = int(spec.get("rings", 14))
        segments = int(spec.get("segments", 28))
        below_horizon = float(spec.get("below_horizon", 0.08))

        tex_name = spec.get("texture")
        tex = assets.load_texture(str(tex_name)) if tex_name else None

        shader_name = str(spec.get("shader", "sky3d")).strip()
        sky_shader = assets.load_shader(shader_name) if shader_name else None

        model = SkyFactory.sky_dome(
            ModelFactory._get_or_create_mesh,
            radius=radius,
            rings=rings,
            segments=segments,
            below_horizon=below_horizon,
            texture=tex,
            shader=sky_shader,
            name=str(spec.get("id", "sky")),
        )

        return SkyDome3D(
            entity_id=spec.get("id"),
            entity_type=str(spec.get("entity_type", "sky")),
            appearance=Appearance3D(
                model=model,
                cast_shadow=False,
                receive_shadow=False,
            ),
            time_of_day=spec.get("time_of_day", "day"),
            time_scale=float(spec.get("time_scale", 0.0)),
            transition_speed=float(spec.get("transition_speed", 4.0)),
            follow_camera=bool(spec.get("follow_camera", True)),
        )

    @classmethod
    def build_door(cls, spec: dict[str, Any], **overrides: Any) -> Any:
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

        return Door3D(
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
