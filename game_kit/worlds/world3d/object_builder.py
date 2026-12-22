"""Declarative builder for `GameObject3D` instances and `Collider3D` setups."""

from __future__ import annotations

from typing import Any, Callable

from game_kit.go.builder import GameObjectBuilder
from game_kit.go.components.appearance3d import Appearance3D
from game_kit.worlds.world3d.builders import BUILTIN_BUILDERS_3D
from game_kit.worlds.world3d.object3d import GameObject3D
from graphic_kit.g3d.m3d.animation3d import compute_model_profile_boxes
from math_kit import Collider3D


class Object3DBuilder:
    """Constructs `GameObject3D` instances and dispatches specialized entity types via registry."""

    _BUILDERS: dict[str, Callable[..., GameObject3D]] = dict(BUILTIN_BUILDERS_3D)

    @classmethod
    def register(cls, entity_type: str, builder_fn: Callable[..., GameObject3D]) -> None:
        """Register a custom builder function `fn(spec, **overrides) -> GameObject3D`."""
        cls._BUILDERS[str(entity_type).strip().lower()] = builder_fn

    @classmethod
    def build(cls, spec: dict[str, Any], **overrides: Any) -> GameObject3D:
        cfg: dict[str, Any] = dict(spec)
        if overrides:
            cfg.update(overrides)

        entity_type = str(cfg.get("entity_type") or "").strip().lower()
        if not entity_type and "door_type" in cfg:
            entity_type = "door"

        custom_builder = cls._BUILDERS.get(entity_type)
        if custom_builder is not None:
            return custom_builder(cfg)

        return cls._build_standard(cfg)

    @classmethod
    def _build_standard(cls, cfg: dict[str, Any]) -> GameObject3D:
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
