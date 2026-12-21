"""3D simulation entity with ModelAnimator playback, fit_height support, and Collider3D."""

from __future__ import annotations

from typing import Any

from graphic_kit.g3d.m3d.animation3d import ModelAnimator, compute_model_profile_boxes
from game_kit.go.game_object import DIRTY_TRANSFORM, GameObject
from math_kit import Collider3D
from .camera3d import Camera3D

class GameObject3D(GameObject):
    """3D world entity backed by a shared `Model`, optional `ModelAnimator`, and `Collider3D`."""

    __slots__ = (
        "model",
        "camera",
        "render_model",
        "animator",
        "gpu_skinning",
        "model_offset",
        "anim_speed",
        "loop_anim",
        "cast_shadow",
        "receive_shadow",
        "_last_anim_state",
         "default_collider",
        "colliders_by_state",
    )

    def __init__(
        self,
        x: float = 0.0,
        y: float = 0.0,
        z: float = 0.0,
        *,
        model: Any = None,
        camera: Any = None,
        gpu_skinning: bool = True,
        fit_height: float | None = None,
        model_offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
        anim_speed: float = 1.0,
        loop_anim: bool = True,
        cast_shadow: bool = True,
        receive_shadow: bool = True,
        auto_collider: bool = True,
        collider_spec: Any = None,
        **kwargs: Any,
    ) -> None:
        kwargs["is_3d"] = True
        super().__init__(**kwargs)

        self.model: Any = model

        self.camera: Camera3D | None = None
        if isinstance(camera, Camera3D):
            self.camera = camera
            self.camera.attach(self)
        elif isinstance(camera, dict):
            self.camera = Camera3D(**camera)
            self.camera.attach(self)

        self.gpu_skinning: bool = bool(gpu_skinning)
        self.model_offset: tuple[float, float, float] = (
            float(model_offset[0]),
            float(model_offset[1]),
            float(model_offset[2]),
        )
        self.anim_speed: float = float(anim_speed)
        self.loop_anim: bool = bool(loop_anim)
        self.cast_shadow: bool = bool(cast_shadow)
        self.receive_shadow: bool = bool(receive_shadow)

        self.animator: ModelAnimator | None = None
        self.render_model: Any = model

        if model is not None and (
            getattr(model, "animations", None) or getattr(model, "skeleton", None)
        ):
            self.animator = ModelAnimator(model, gpu_skinning=self.gpu_skinning)
            self.render_model = self.animator.posed
            if self.animator.clip_names:
                default_anim = getattr(model, "default_animation", None)
                if self.state in self.animator.clip_names:
                    initial_clip = self.state
                elif default_anim in self.animator.clip_names:
                    initial_clip = default_anim
                else:
                    initial_clip = self.animator.clip_names[0]
                self.state = initial_clip
                self.animator.play(initial_clip)

        self._last_anim_state: str = self.state

        if x != 0.0 or y != 0.0 or z != 0.0:
            self.transform.set_pos(float(x), float(y), float(z))

        if fit_height is not None and self.render_model is not None:
            self._apply_fit_height(float(fit_height))

        self.default_collider: Collider3D | None = self.collider
        self.colliders_by_state: dict[str, Collider3D] = {}

        if auto_collider and self.collider is None and self.render_model is not None:
            self._build_collider_from_spec(collider_spec)

        

    def _apply_fit_height(self, target_height: float) -> None:
        """Compute uniform scale and model_offset so the mesh stands on Y=0 with `target_height`."""
        m = self.render_model
        if getattr(m, "bounding_type", None) == "aabb3d" and getattr(m, "bounding", None) is not None:
            min_x, min_y, min_z, max_x, max_y, max_z = m.bounding
            max_dim = max(max_x - min_x, max_y - min_y, max_z - min_z) or 1.0
            s = float(target_height) / max_dim
            self.transform.set_scale(s, s, s)
            cx = (min_x + max_x) * 0.5
            cz = (min_z + max_z) * 0.5
            self.model_offset = (-cx, -min_y, -cz)

    def _build_collider_from_model(self) -> None:
        """Derive a default Collider3D from `render_model.bounding` if available."""
        m = self.render_model
        if getattr(m, "bounding_type", None) == "aabb3d" and getattr(m, "bounding", None) is not None:
            min_x, min_y, min_z, max_x, max_y, max_z = m.bounding
            sx = max(0.05, float(max_x - min_x))
            sy = max(0.05, float(max_y - min_y))
            sz = max(0.05, float(max_z - min_z))
            ox = 0.5 * float(min_x + max_x) + self.model_offset[0]
            oy = 0.5 * float(min_y + max_y) + self.model_offset[1]
            oz = 0.5 * float(min_z + max_z) + self.model_offset[2]

            # Для анимированных персонажей T-поза сильно раздувает ширину по рукам:
            # ограничиваем горизонтальный размер толщиной корпуса (sz)
            if self.animator is not None or self.entity_type == "unit":
                body_w = min(sx, sz * 1.15)
                sx = body_w
                sz = body_w

            self.collider = Collider3D.aabb(size=(sx, sy, sz), offset=(ox, oy, oz))

    def _sync_state_collider(self) -> None:
        if self.colliders_by_state:
            target = self.colliders_by_state.get(self.state, self.default_collider)
            if target is not None:
                self.collider = target

    def _build_collider_from_spec(self, collider_spec: Any = None) -> None:
        """Build single or multi-state Collider3D ('aabb', 'sphere', 'complex') from model & spec."""
        m = self.render_model
        if m is None:
            return

        ox_off, oy_off, oz_off = self.model_offset
        is_character = bool(self.animator is not None or self.entity_type == 'unit')

        if isinstance(collider_spec, str):
            shape_mode = collider_spec.strip().lower()
            cfg: dict[str, Any] = {}
        elif isinstance(collider_spec, dict):
            cfg = collider_spec
            shape_mode = str(cfg.get('shape') or cfg.get('type') or 'complex').strip().lower()
        else:
            cfg = {}
            shape_mode = 'complex' if is_character else 'aabb'

        is_trigger = bool(cfg.get('is_trigger', False))
        slices = int(cfg.get('slices', 12))
        tolerance = float(cfg.get('tolerance', 0.08))

        def _make_complex_for_clip(clip_name: str | None) -> Collider3D | None:
            boxes = compute_model_profile_boxes(
                self.model or m,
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

        if shape_mode in ('complex', 'compound', 'auto'):
            if self.animator is not None and self.animator.clip_names:
                for clip in self.animator.clip_names:
                    col = _make_complex_for_clip(clip)
                    if col is not None:
                        self.colliders_by_state[clip] = col

                visuals = getattr(self, 'visuals', None)
                if isinstance(visuals, dict):
                    for st_name, vis_cfg in visuals.items():
                        clip_ref = vis_cfg.get('clip') if isinstance(vis_cfg, dict) else None
                        if clip_ref and clip_ref in self.colliders_by_state:
                            self.colliders_by_state[str(st_name)] = self.colliders_by_state[clip_ref]

                self.default_collider = (
                    self.colliders_by_state.get(self.state)
                    or next(iter(self.colliders_by_state.values()), None)
                )
                self.collider = self.default_collider
                if self.collider is not None:
                    return

            base_complex = _make_complex_for_clip(None)
            if base_complex is not None:
                self.default_collider = base_complex
                self.collider = base_complex
                return

        if getattr(m, 'bounding_type', None) == 'aabb3d' and getattr(m, 'bounding', None) is not None:
            min_x, min_y, min_z, max_x, max_y, max_z = m.bounding
            sx = max(0.05, float(max_x - min_x))
            sy = max(0.05, float(max_y - min_y))
            sz = max(0.05, float(max_z - min_z))
            ox = 0.5 * float(min_x + max_x) + ox_off
            oy = 0.5 * float(min_y + max_y) + oy_off
            oz = 0.5 * float(min_z + max_z) + oz_off

            if shape_mode == 'sphere':
                rad = 0.5 * max(sx, sy, sz)
                self.default_collider = Collider3D.sphere(rad, offset=(ox, oy, oz), is_trigger=is_trigger)
            else:
                if is_character:
                    body_w = min(sx, max(sz * 1.4, sy * 0.35))
                    sx = body_w
                    sz = body_w
                self.default_collider = Collider3D.aabb(size=(sx, sy, sz), offset=(ox, oy, oz), is_trigger=is_trigger)

            self.collider = self.default_collider

    # --- 3D Transform convenience properties ---

    @property
    def x(self) -> float:
        return self.transform.tx

    @x.setter
    def x(self, value: float) -> None:
        self.transform.tx = float(value)

    @property
    def y(self) -> float:
        return self.transform.ty

    @y.setter
    def y(self, value: float) -> None:
        self.transform.ty = float(value)

    @property
    def z(self) -> float:
        return self.transform.tz

    @z.setter
    def z(self, value: float) -> None:
        self.transform.tz = float(value)

    @property
    def rx(self) -> float:
        return self.transform.rx

    @rx.setter
    def rx(self, value: float) -> None:
        self.transform.rx = float(value)

    @property
    def ry(self) -> float:
        return self.transform.ry

    @ry.setter
    def ry(self, value: float) -> None:
        self.transform.ry = float(value)

    @property
    def rz(self) -> float:
        return self.transform.rz

    @rz.setter
    def rz(self, value: float) -> None:
        self.transform.rz = float(value)

    @property
    def is_skinned_gpu(self) -> bool:
        return bool(self.animator is not None and self.animator.gpu_skinning)

    @property
    def clip_names(self) -> list[str]:
        return list(self.animator.clip_names) if self.animator is not None else []

    def play_clip(self, name: str, *, loop: bool | None = None) -> None:
        """Switch active animation clip by name and update `self.state`."""
        self.state = str(name)
        self._last_anim_state = self.state
        if self.animator is not None and self.state in self.animator.clip_names:
            self.animator.play(self.state, loop=loop)
            self._mark_dirty(DIRTY_TRANSFORM)
        self._sync_state_collider()

    def step(self, dt: float, world: Any = None) -> None:
        """Advance `ModelAnimator` playback when `playing` is enabled."""
        if self.animator is None:
            return

        if self.state != self._last_anim_state:
            self._last_anim_state = self.state
            if self.state in self.animator.clip_names:
                self.animator.play(self.state)
            self._sync_state_collider()

        if self.playing and dt > 0.0:
            if self.animator.update(dt * self.anim_speed):
                self._mark_dirty(DIRTY_TRANSFORM)

    @classmethod
    def from_spec(cls, spec: dict[str, Any], **overrides: Any) -> GameObject3D:
        """Instantiate a GameObject3D from a prefab/manifest dictionary."""
        cfg: dict[str, Any] = dict(spec)
        if overrides:
            cfg.update(overrides)
        cfg["is_3d"] = True

        cam_cfg = cfg.pop("camera", None)
        collider_spec = cfg.pop("collider", None)
        if collider_spec is None and "bounding" in cfg:
            collider_spec = cfg.pop("bounding")

        base = GameObject.from_spec(cfg)

        # Явный ручной коллайдер (если в dict заданы конкретные size или radius)
        if isinstance(collider_spec, dict):
            shape = str(collider_spec.get("shape") or collider_spec.get("type") or "aabb").strip().lower()
            raw_off = collider_spec.get("offset", (0.0, 0.0, 0.0))
            off3 = (
                float(raw_off[0]),
                float(raw_off[1]),
                float(raw_off[2]) if len(raw_off) >= 3 else 0.0,
            )
            is_trig = bool(collider_spec.get("is_trigger", False))
            if shape == "sphere" and "radius" in collider_spec:
                base.collider = Collider3D.sphere(
                    float(collider_spec["radius"]),
                    offset=off3,
                    is_trigger=is_trig,
                )
            elif shape in ("aabb", "box") and "size" in collider_spec:
                sz = collider_spec["size"]
                base.collider = Collider3D.aabb(
                    size=(float(sz[0]), float(sz[1]), float(sz[2])),
                    offset=off3,
                    is_trigger=is_trig,
                )

        model_obj = cfg.get("model")
        if isinstance(model_obj, str) and model_obj.strip():
            from asset_kit.manager.asset_manager import AssetManager
            mgr = AssetManager.default()
            try:
                model_obj = mgr.load_model_bundle(model_obj.strip())
            except FileNotFoundError:
                model_obj = mgr.load_model(model_obj.strip())

        raw_offset = cfg.get("model_offset", (0.0, 0.0, 0.0))
        model_offset = (
            float(raw_offset[0]),
            float(raw_offset[1]),
            float(raw_offset[2]),
        )

        raw_pos = cfg.get("position") or cfg.get("pos")
        if isinstance(raw_pos, (list, tuple)) and len(raw_pos) >= 3:
            px, py, pz = float(raw_pos[0]), float(raw_pos[1]), float(raw_pos[2])
        else:
            px = float(cfg.get("x", base.transform.tx))
            py = float(cfg.get("y", base.transform.ty))
            pz = float(cfg.get("z", base.transform.tz))

        fit_h = cfg.get("fit_height")
        obj = cls(
            x=px,
            y=py,
            z=pz,
            model=model_obj,
            camera=cam_cfg,
            visible=bool(cfg.get("visible", True)),
            gpu_skinning=bool(cfg.get("gpu_skinning", True)),
            fit_height=float(fit_h) if fit_h is not None else None,
            model_offset=model_offset,
            anim_speed=float(cfg.get("anim_speed", 1.0)),
            loop_anim=bool(cfg.get("loop_anim", True)),
            cast_shadow=bool(cfg.get("cast_shadow", True)),
            receive_shadow=bool(cfg.get("receive_shadow", True)),
            auto_collider=bool(cfg.get("auto_collider", True)),
            collider_spec=collider_spec,
            entity_id=base.entity_id,
            kind=base.kind,
            entity_type=base.entity_type,
            team=base.team,
            team_id=base.team_id,
            tags=base.tags,
            immune_tags=base.immune_tags,
            props=dict(base.props),
            z_layer=base.z_layer,
            selectable=base.selectable,
            group_selectable=base.group_selectable,
            rigid_body=base.rigid_body,
            collider=base.collider,
            state=base.state,
            visuals=base.visuals,
            overlay_layers=base.overlay_layers,
            current_visual=base.current_visual,
            tint_color=base.tint_color,
            playing=base.playing,
            flip_x=base.flip_x,
            flip_y=base.flip_y,
            lifetime=base.lifetime,
            auto_remove=base.auto_remove,
        )

        rx = float(cfg.get("rx", 0.0))
        ry = float(cfg.get("ry", cfg.get("angle", 0.0)))
        rz = float(cfg.get("rz", 0.0))
        obj.transform.set_rotation(rx, ry, rz)

        # Выравниваем камеру сущности уже после установки её реального угла ry
        if obj.camera is not None:
            obj.camera.attach(obj, align_yaw=True)

        if fit_h is None:
            obj.transform.set_scale(base.transform.sx, base.transform.sy, base.transform.sz)

        if base._components:
            for comp in base._components.values():
                obj.add_component(comp)

        return obj
