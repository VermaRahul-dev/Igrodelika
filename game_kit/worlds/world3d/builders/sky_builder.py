"""Declarative builder for `SkyDome3D` entities."""

from __future__ import annotations

from typing import Any

from asset_kit.manager.asset_manager import AssetManager
from game_kit.go.components.appearance3d import Appearance3D
from graphic_kit.g3d.factories.model_factory import ModelFactory
from graphic_kit.g3d.factories.sky_factory import SkyFactory
from ..sky3d import SkyDome3D
from ..sky_cycle import WEATHER_PRESETS, resolve_moon_color


def build_sky(spec: dict[str, Any], **overrides: Any) -> SkyDome3D:
    """Instantiate `SkyDome3D` from a manifest specification dictionary."""
    cfg = dict(spec)
    if overrides:
        cfg.update(overrides)

    assets = AssetManager.default()
    radius = float(cfg.get("radius", 48.0))
    rings = int(cfg.get("rings", 14))
    segments = int(cfg.get("segments", 28))
    below_horizon = float(cfg.get("below_horizon", 0.08))

    tex_name = cfg.get("texture")
    tex = assets.load_texture(str(tex_name)) if tex_name else None

    shader_name = str(cfg.get("shader", "sky3d")).strip()
    sky_shader = assets.load_shader(shader_name) if shader_name else None

    model = SkyFactory.sky_dome(
        ModelFactory._get_or_create_mesh,
        radius=radius,
        rings=rings,
        segments=segments,
        below_horizon=below_horizon,
        texture=tex,
        shader=sky_shader,
        name=str(cfg.get("id", "sky")),
    )

    clouds_cfg = cfg.get("clouds") if isinstance(cfg.get("clouds"), dict) else {}
    weather_name = str(cfg.get("weather") or clouds_cfg.get("preset") or "").strip().lower()
    preset_vals = WEATHER_PRESETS.get(weather_name, {})

    coverage = float(clouds_cfg.get("coverage", preset_vals.get("coverage", 0.30)))
    density = float(clouds_cfg.get("density", preset_vals.get("density", 0.55)))
    raw_wind = clouds_cfg.get("wind_speed", (0.012, 0.006))
    wind_speed = (
        (float(raw_wind[0]), float(raw_wind[1]))
        if isinstance(raw_wind, (list, tuple)) and len(raw_wind) >= 2
        else (0.012, 0.006)
    )

    raw_cloud_col = clouds_cfg.get("color")
    cloud_color = (
        (
            float(raw_cloud_col[0]),
            float(raw_cloud_col[1]),
            float(raw_cloud_col[2]),
            float(raw_cloud_col[3]) if len(raw_cloud_col) >= 4 else 1.0,
        )
        if isinstance(raw_cloud_col, (list, tuple)) and len(raw_cloud_col) >= 3
        else (0.96, 0.97, 1.0, 1.0)
    )
    moon_color = resolve_moon_color(cfg.get("moon_color"))

    raw_extra = cfg.get("shader_uniforms")
    extra_uniforms = dict(raw_extra) if isinstance(raw_extra, dict) else None

    return SkyDome3D(
        entity_id=cfg.get("id"),
        entity_type=str(cfg.get("entity_type", "sky")),
        appearance=Appearance3D(
            model=model,
            cast_shadow=False,
            receive_shadow=False,
        ),
        time_of_day=cfg.get("time_of_day", "day"),
        time_scale=float(cfg.get("time_scale", 0.0)),
        transition_speed=float(cfg.get("transition_speed", 4.0)),
        follow_camera=bool(cfg.get("follow_camera", True)),
        moon_phase=float(cfg.get("moon_phase", 0.35)),
        moon_offset_deg=float(cfg.get("moon_offset_deg", 155.0)),
        moon_inclination_deg=float(cfg.get("moon_inclination_deg", 14.0)),
        moon_color=moon_color,
        moon_horizon_tint=bool(cfg.get("moon_horizon_tint", True)),
        stars_intensity=float(cfg.get("stars_intensity", 1.0)),
        cloud_coverage=coverage,
        cloud_density=density,
        wind_speed=wind_speed,
        cloud_color=cloud_color,
        extra_uniforms=extra_uniforms,
    )
