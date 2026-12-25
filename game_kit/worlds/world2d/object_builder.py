"""Declarative builder for `GameObject2D` instances and `Collider2D` setups (including alpha-mask hulls)."""

from __future__ import annotations

from typing import Any, Callable

import numpy as np

from game_kit.go.builder import GameObjectBuilder
from game_kit.worlds.world2d.object2d import GameObject2D
from math_kit import Collider2D
from math_kit.geometry2d import polygon_from_alpha_mask

class Object2DBuilder:
    """Constructs `GameObject2D` instances and dispatches specialized entity types via registry."""

    _BUILDERS: dict[str, Callable[..., GameObject2D]] = {}
    _TEXTURE_COLLIDER_CACHE: dict[tuple[Any, ...], Collider2D | None] = {}

    @classmethod
    def register(cls, entity_type: str, builder_fn: Callable[..., GameObject2D]) -> None:
        """Register a custom builder function `fn(spec, **overrides) -> GameObject2D`."""
        cls._BUILDERS[str(entity_type).strip().lower()] = builder_fn

    @classmethod
    def clear_cache(cls) -> None:
        """Clear cached alpha-mask polygon colliders."""
        cls._TEXTURE_COLLIDER_CACHE.clear()

    @classmethod
    def build(cls, spec: dict[str, Any], **overrides: Any) -> GameObject2D:
        cfg: dict[str, Any] = dict(spec)
        if overrides:
            cfg.update(overrides)

        entity_type = str(cfg.get("entity_type") or "").strip().lower()
        custom_builder = cls._BUILDERS.get(entity_type)
        if custom_builder is not None:
            return custom_builder(cfg)

        return cls._build_standard(cfg)

    @classmethod
    def _build_standard(cls, cfg: dict[str, Any]) -> GameObject2D:
        cfg["is_3d"] = False

        cam_cfg = cfg.pop("camera", None)
        states_collider_spec = cfg.pop("colliders_by_state", None)
        raw_props = cfg.get("props")

        raw_size = cfg.pop("size", None)
        if isinstance(raw_size, (list, tuple)) and len(raw_size) >= 2:
            w, h = float(raw_size[0]), float(raw_size[1])
        else:
            w = float(cfg.pop("width", 32.0))
            h = float(cfg.pop("height", 32.0))

        anchor = str(cfg.pop("anchor", "bottom_center")).strip().lower()
        has_shadow = bool(cfg.pop("has_shadow", False))
        jump_gravity = float(cfg.pop("jump_gravity", -980.0))

        # Перехватываем collider: { shape: texture / alpha_polygon }, чтобы построить его из альфа-канала
        raw_col_cfg = cfg.get("collider")
        use_texture_hull = False
        tex_col_cfg: dict[str, Any] = {}
        if isinstance(raw_col_cfg, dict):
            col_shape = str(raw_col_cfg.get("shape", "")).strip().lower()
            if col_shape in ("texture", "alpha_polygon", "hull"):
                use_texture_hull = True
                tex_col_cfg = dict(raw_col_cfg)
                cfg = dict(cfg)
                cfg.pop("collider", None)

        base_kwargs = GameObjectBuilder.parse_base_kwargs(cfg)
        if base_kwargs.get("appearance") is None:
            base_kwargs["appearance"] = GameObjectBuilder.build_appearance_2d(cfg)

        obj = GameObject2D(
            **base_kwargs,
            width=w,
            height=h,
            anchor=anchor,
            has_shadow=has_shadow,
            jump_gravity=jump_gravity,
            camera=cam_cfg,
        )
        if raw_props:
            obj.props = raw_props

        # 1. Генерация выпуклого полигона из альфа-канала текстуры (с кэшированием и поддержкой анимаций)
        if use_texture_hull:
            cls._apply_texture_colliders(obj, tex_col_cfg, width=w, height=h, anchor=anchor)

        # 2. Автоматический rect-коллайдер по габаритам спрайта, если явный collider не задан
        if bool(cfg.get("auto_collider", True)) and obj.collider is None:
            ox = 0.0 if anchor != "bottom_left" else w * 0.5
            oy = h * 0.5 if anchor != "center" else 0.0
            obj.default_collider = Collider2D.rect(w, h, offset=(ox, oy))
            obj.collider = obj.default_collider

        # 3. Явные переопределения коллайдеров/триггеров по состояниям анимации
        if isinstance(states_collider_spec, dict):
            for state_name, state_spec in states_collider_spec.items():
                if isinstance(state_spec, dict):
                    st_col = GameObjectBuilder._build_collider_2d({"collider": state_spec})
                    if isinstance(st_col, Collider2D):
                        obj.colliders_by_state[str(state_name).strip().lower()] = st_col
            if obj.state in obj.colliders_by_state:
                obj.collider = obj.colliders_by_state[obj.state]

        return obj

    @classmethod
    def _apply_texture_colliders(
        cls,
        obj: GameObject2D,
        col_cfg: dict[str, Any],
        *,
        width: float,
        height: float,
        anchor: str,
    ) -> None:
        threshold = float(col_cfg.get("alpha_threshold", 0.2))
        max_verts = int(col_cfg.get("max_vertices", 12))
        is_trigger = bool(col_cfg.get("is_trigger", False))

        visuals_map = obj.visuals
        if isinstance(visuals_map, dict) and visuals_map:
            for state_name, vis_spec in visuals_map.items():
                col = cls._get_or_build_texture_collider(
                    vis_spec,
                    width=width,
                    height=height,
                    anchor=anchor,
                    threshold=threshold,
                    max_vertices=max_verts,
                    is_trigger=is_trigger,
                )
                if col is not None:
                    obj.colliders_by_state[str(state_name).strip().lower()] = col

            if obj.colliders_by_state:
                obj.default_collider = (
                    obj.colliders_by_state.get(obj.state)
                    or obj.colliders_by_state.get("default")
                    or next(iter(obj.colliders_by_state.values()))
                )
                obj.collider = obj.default_collider
                return

        cur_vis = obj.current_visual
        if cur_vis is not None:
            col = cls._get_or_build_texture_collider(
                cur_vis,
                width=width,
                height=height,
                anchor=anchor,
                threshold=threshold,
                max_vertices=max_verts,
                is_trigger=is_trigger,
            )
            if col is not None:
                obj.default_collider = col
                obj.collider = col

    @classmethod
    def _get_or_build_texture_collider(
        cls,
        vis_spec: Any,
        *,
        width: float,
        height: float,
        anchor: str,
        threshold: float,
        max_vertices: int,
        is_trigger: bool,
    ) -> Collider2D | None:
        vis_key = cls._resolve_visual_key(vis_spec)
        if not vis_key:
            return None

        cache_key = (
            vis_key,
            round(float(width), 3),
            round(float(height), 3),
            anchor,
            round(float(threshold), 3),
            int(max_vertices),
            bool(is_trigger),
        )
        if cache_key in cls._TEXTURE_COLLIDER_CACHE:
            return cls._TEXTURE_COLLIDER_CACHE[cache_key]

        mask = cls._extract_alpha_mask(vis_key, threshold=threshold)
        if mask is None:
            cls._TEXTURE_COLLIDER_CACHE[cache_key] = None
            return None

        verts = polygon_from_alpha_mask(
            mask,
            width=width,
            height=height,
            anchor=anchor,
            max_vertices=max_vertices,
            flip_y=True,
        )
        result = Collider2D.polygon(verts, is_trigger=is_trigger) if verts is not None else None
        cls._TEXTURE_COLLIDER_CACHE[cache_key] = result
        return result

    @staticmethod
    def _resolve_visual_key(vis_spec: Any) -> str | None:
        if isinstance(vis_spec, (list, tuple)) and vis_spec:
            vis_spec = vis_spec[0]
        if isinstance(vis_spec, dict):
            vis_spec = vis_spec.get("texture") or vis_spec.get("image") or vis_spec.get("sprite")
        if not isinstance(vis_spec, str):
            return None
        key = vis_spec.strip()
        if not key or key.startswith("mdi:") or key.startswith("#"):
            return None
        return key

    @staticmethod
    def _extract_alpha_mask(key: str, *, threshold: float = 0.2) -> np.ndarray | None:
        from asset_kit.manager.asset_manager import AssetManager

        mgr = AssetManager.default()
        tex = None
        for loader_name in ("load_texture", "load_sprite", "load_image"):
            loader = getattr(mgr, loader_name, None)
            if callable(loader):
                try:
                    asset = loader(key)
                    tex = getattr(asset, "texture", asset)
                    if tex is not None:
                        break
                except Exception:
                    continue

        if tex is None or not hasattr(tex, "pixels") or not hasattr(tex, "size"):
            return None

        tw, th = int(tex.size[0]), int(tex.size[1])
        if tw <= 0 or th <= 0:
            return None
        rgba = np.frombuffer(tex.pixels, dtype=np.uint8).reshape((th, tw, 4))
        return (rgba[:, :, 3].astype(np.float32) / 255.0) >= float(threshold)


__all__ = [
    "Object2DBuilder",
]
