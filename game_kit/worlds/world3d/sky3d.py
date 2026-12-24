"""3D sky dome entity with camera tracking, custom sky shader support, and smooth time/weather cycle."""

from __future__ import annotations

from typing import Any

from game_kit.worlds.world3d.object3d import GameObject3D
from game_kit.worlds.world3d.sky_cycle import SkyCycle, TIME_PRESETS


class SkyDome3D(GameObject3D):
    """
    3D sky dome entity that follows the active camera horizontally and updates
    sky gradient, Sun/Moon orbits, lunar phases, stars, and cloud uniforms smoothly.
    """

    def __init__(
        self,
        *,
        time_of_day: float | str = 'day',
        time_scale: float = 0.0,
        transition_speed: float = 4.0,
        follow_camera: bool = True,
        moon_phase: float = 0.35,
        moon_offset_deg: float = 155.0,
        moon_inclination_deg: float = 14.0,
        moon_color: str | tuple[float, ...] | list[float] = 'blue',
        moon_horizon_tint: bool = True,
        stars_intensity: float = 1.0,
        cloud_coverage: float = 0.30,
        cloud_density: float = 0.55,
        wind_speed: tuple[float, float] = (0.012, 0.006),
        cloud_color: tuple[float, float, float, float] = (0.96, 0.97, 1.0, 1.0),
        extra_uniforms: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.follow_camera: bool = bool(follow_camera)
        self.extra_uniforms: dict[str, Any] = dict(extra_uniforms) if extra_uniforms else {}

        init_hours = (
            TIME_PRESETS.get(time_of_day.strip().lower(), 13.0)
            if isinstance(time_of_day, str)
            else float(time_of_day)
        )
        self.cycle: SkyCycle = SkyCycle(
            init_hours,
            time_scale=float(time_scale),
            transition_speed=float(transition_speed),
            moon_phase=moon_phase,
            moon_offset_deg=moon_offset_deg,
            moon_inclination_deg=moon_inclination_deg,
            moon_color=moon_color,
            moon_horizon_tint=moon_horizon_tint,
            stars_intensity=stars_intensity,
            cloud_coverage=cloud_coverage,
            cloud_density=cloud_density,
            wind_speed=wind_speed,
            cloud_color=cloud_color,
        )
        self.shader_uniforms: dict[str, Any] = {}
        self._sync_uniforms()

    def set_time(self, hours_or_preset: float | str, *, smooth: bool = True) -> None:
        """Switch time of day smoothly ('morning', 'day', 'evening', 'night', or 0..24)."""
        self.cycle.set_time(hours_or_preset, smooth=smooth)
        self._sync_uniforms()

    def set_moon_color(
        self,
        color_or_preset: str | tuple[float, ...] | list[float],
        *,
        phase: float | None = None,
    ) -> None:
        """Update lunar color ('blue', 'silver', 'warm', 'harvest', 'blood', or RGBA) and optional phase."""
        self.cycle.set_moon_color(color_or_preset, phase=phase)
        self._sync_uniforms()

    def set_weather(
        self,
        preset_or_coverage: str | float,
        density: float | None = None,
        *,
        smooth: bool = True,
    ) -> None:
        """Switch cloud preset ('clear', 'partly_cloudy', 'overcast', 'storm') or explicit values."""
        self.cycle.set_weather(preset_or_coverage, density, smooth=smooth)
        self._sync_uniforms()

    def _sync_uniforms(self) -> None:
        c = self.cycle
        if self.model is not None and self.model.primary_part is not None:
            self.model.primary_part.color = c.zenith_color

        self.shader_uniforms['color'] = c.zenith_color
        self.shader_uniforms['u_horizon_color'] = c.horizon_color
        self.shader_uniforms['u_sun_dir'] = c.sun_dir
        self.shader_uniforms['u_sun_color'] = c.sun_color

        self.shader_uniforms['u_moon_dir'] = c.moon_dir
        self.shader_uniforms['u_moon_color'] = c.moon_color
        self.shader_uniforms['u_moon_phase'] = c.moon_phase
        self.shader_uniforms['u_stars_intensity'] = c.stars_intensity
        self.shader_uniforms['u_time'] = c.elapsed_time

        self.shader_uniforms['u_cloud_coverage'] = c.cloud_coverage
        self.shader_uniforms['u_cloud_density'] = c.cloud_density
        self.shader_uniforms['u_wind_speed'] = c.wind_speed
        self.shader_uniforms['u_cloud_color'] = c.cloud_color
        self.shader_uniforms['u_cloud_offset'] = c.cloud_offset

        if self.extra_uniforms:
            self.shader_uniforms.update(self.extra_uniforms)

    def update(self, dt: float, world: Any) -> None:
        """Update time-of-day, weather clouds, and keep sky dome centered around active camera."""
        self.cycle.update(dt)
        self._sync_uniforms()

        if self.follow_camera and world is not None:
            cam = getattr(world, 'active_camera', None)
            if cam is not None:
                self.x = float(cam.x)
                self.y = -3.0
                self.z = float(cam.z)



    def set_wind(self, vx: float, vz: float) -> None:
        """Update cloud drift velocity smoothly."""
        self.cycle.set_wind(vx, vz)
        self._sync_uniforms()

    def set_cloud_mode(self, mode: str, *, smooth: bool = True) -> None:
        """Switch between light 'clouds' and heavy 'storm' thunderclouds."""
        self.cycle.set_cloud_mode(mode, smooth=smooth)
        self._sync_uniforms()