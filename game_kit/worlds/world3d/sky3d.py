"""3D sky dome entity with camera tracking, custom sky shader support, and smooth time-of-day cycle."""

from __future__ import annotations

from typing import Any

from game_kit.worlds.world3d.object3d import GameObject3D


class SkyDome3D(GameObject3D):
    """
    3D sky dome entity that follows the active camera horizontally and updates
    sky gradient & sun uniforms smoothly across morning, day, evening, and night.
    """

    def __init__(
        self,
        *,
        time_of_day: float | str = 'day',
        time_scale: float = 0.0,
        transition_speed: float = 4.0,
        follow_camera: bool = True,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.follow_camera: bool = bool(follow_camera)

        from graphic_kit.g3d.factories.sky_factory import SkyCycle, TIME_PRESETS

        init_hours = (
            TIME_PRESETS.get(time_of_day.strip().lower(), 13.0)
            if isinstance(time_of_day, str)
            else float(time_of_day)
        )
        self.cycle: SkyCycle = SkyCycle(
            init_hours,
            time_scale=float(time_scale),
            transition_speed=float(transition_speed),
        )
        self.shader_uniforms: dict[str, Any] = {}
        self._sync_uniforms()

    def set_time(self, hours_or_preset: float | str, *, smooth: bool = True) -> None:
        """Switch time of day smoothly ('morning', 'day', 'evening', 'night', or 0..24)."""
        self.cycle.set_time(hours_or_preset, smooth=smooth)
        self._sync_uniforms()

    def _sync_uniforms(self) -> None:
        if self.model is not None and self.model.primary_part is not None:
            self.model.primary_part.color = self.cycle.zenith_color
        self.shader_uniforms['color'] = self.cycle.zenith_color
        self.shader_uniforms['u_horizon_color'] = self.cycle.horizon_color
        self.shader_uniforms['u_sun_dir'] = self.cycle.sun_dir
        self.shader_uniforms['u_sun_color'] = self.cycle.sun_color

    def update(self, dt: float, world: Any) -> None:
        """Update time-of-day colors and keep sky dome centered around active camera."""
        self.cycle.update(dt)
        self._sync_uniforms()

        if self.follow_camera and world is not None:
            cam = getattr(world, 'active_camera', None)
            if cam is not None:
                self.x = float(cam.x)
                self.y = -3.0
                self.z = float(cam.z)


    @classmethod
    def from_spec(cls, spec: dict[str, Any]) -> SkyDome3D:
        """Instantiate `SkyDome3D` from a manifest `spawn` entry."""
        from asset_kit.manager.asset_manager import AssetManager
        from graphic_kit.g3d.factories.model_factory import ModelFactory
        from graphic_kit.g3d.factories.sky_factory import SkyFactory

        assets = AssetManager.default()
        radius = float(spec.get('radius', 48.0))
        rings = int(spec.get('rings', 14))
        segments = int(spec.get('segments', 28))
        below_horizon = float(spec.get('below_horizon', 0.08))

        tex_name = spec.get('texture')
        tex = assets.load_texture(str(tex_name)) if tex_name else None

        shader_name = str(spec.get('shader', 'sky3d')).strip()
        sky_shader = assets.load_shader(shader_name) if shader_name else None

        model = SkyFactory.sky_dome(
            ModelFactory._get_or_create_mesh,
            radius=radius,
            rings=rings,
            segments=segments,
            below_horizon=below_horizon,
            texture=tex,
            shader=sky_shader,
            name=str(spec.get('id', 'sky')),
        )

        return cls(
            entity_id=spec.get('id'),
            entity_type=str(spec.get('entity_type', 'sky')),
            model=model,
            time_of_day=spec.get('time_of_day', 'day'),
            time_scale=float(spec.get('time_scale', 0.0)),
            transition_speed=float(spec.get('transition_speed', 4.0)),
            follow_camera=bool(spec.get('follow_camera', True)),
        )
