"""24-hour time-of-day, dual Sun/Moon orbit, lunar color presets, and weather controller."""

from __future__ import annotations

import math

RGBA = tuple[float, float, float, float]

TIME_PRESETS: dict[str, float] = {
    'night': 0.0,
    'morning': 6.5,
    'day': 13.0,
    'evening': 19.0,
}

WEATHER_PRESETS: dict[str, dict[str, object]] = {
    'clear': {
        'coverage': 0.15,
        'density': 0.35,
        'color': (0.98, 0.98, 1.00, 1.0),
    },
    'partly_cloudy': {
        'coverage': 0.45,
        'density': 0.65,
        'color': (0.96, 0.97, 1.00, 1.0),
    },
    'overcast': {
        'coverage': 0.80,
        'density': 0.88,
        'color': (0.68, 0.72, 0.78, 1.0),
    },
    'storm': {
        'coverage': 0.96,
        'density': 0.98,
        'color': (0.36, 0.40, 0.48, 1.0),
    },
}

CLOUD_MODE_PRESETS: dict[str, dict[str, object]] = {
    'clouds': {
        'coverage': 0.42,
        'density': 0.62,
        'color': (0.97, 0.98, 1.00, 1.0),
    },
    'storm': {
        'coverage': 0.92,
        'density': 0.96,
        'color': (0.38, 0.42, 0.50, 1.0),
    },
}

MOON_COLOR_PRESETS: dict[str, RGBA] = {
    'blue': (0.78, 0.86, 1.00, 1.0),
    'silver': (0.95, 0.96, 0.98, 1.0),
    'warm': (1.00, 0.84, 0.58, 1.0),
    'harvest': (1.00, 0.72, 0.42, 1.0),
    'blood': (1.00, 0.34, 0.24, 1.0),
}

_SKY_KEYFRAMES: tuple[
    tuple[float, tuple[float, float, float], tuple[float, float, float], tuple[float, float, float], float],
    ...,
] = (
    (0.0,  (0.03, 0.05, 0.14), (0.08, 0.11, 0.24), (0.25, 0.35, 0.60), 0.22),
    (5.0,  (0.10, 0.14, 0.30), (0.45, 0.30, 0.42), (0.85, 0.45, 0.35), 0.42),
    (7.0,  (0.32, 0.58, 0.88), (0.95, 0.68, 0.48), (1.00, 0.82, 0.62), 0.72),
    (13.0, (0.28, 0.62, 0.95), (0.68, 0.86, 0.98), (1.00, 0.98, 0.90), 0.92),
    (18.0, (0.30, 0.48, 0.82), (0.96, 0.55, 0.32), (1.00, 0.60, 0.30), 0.72),
    (20.5, (0.08, 0.10, 0.25), (0.28, 0.18, 0.35), (0.55, 0.32, 0.45), 0.38),
    (24.0, (0.03, 0.05, 0.14), (0.08, 0.11, 0.24), (0.25, 0.35, 0.60), 0.22),
)


def _lerp3(a: tuple[float, float, float], b: tuple[float, float, float], t: float) -> tuple[float, float, float]:
    return (
        a[0] + (b[0] - a[0]) * t,
        a[1] + (b[1] - a[1]) * t,
        a[2] + (b[2] - a[2]) * t,
    )


def _lerp4(a: RGBA, b: RGBA, t: float) -> RGBA:
    return (
        a[0] + (b[0] - a[0]) * t,
        a[1] + (b[1] - a[1]) * t,
        a[2] + (b[2] - a[2]) * t,
        a[3] + (b[3] - a[3]) * t,
    )


def resolve_moon_color(
    color_or_preset: str | tuple[float, ...] | list[float] | None,
    default: RGBA = MOON_COLOR_PRESETS['blue'],
) -> RGBA:
    """Parse moon color from preset name ('blue', 'silver', 'warm', 'harvest', 'blood') or RGBA tuple."""
    if isinstance(color_or_preset, str):
        return MOON_COLOR_PRESETS.get(color_or_preset.strip().lower(), default)
    if isinstance(color_or_preset, (list, tuple)) and len(color_or_preset) >= 3:
        return (
            float(color_or_preset[0]),
            float(color_or_preset[1]),
            float(color_or_preset[2]),
            float(color_or_preset[3]) if len(color_or_preset) >= 4 else 1.0,
        )
    return default


class SkyCycle:
    """Smooth 24h time-of-day, dual Sun/Moon orbit, lunar phase, starfield, and weather controller."""

    def __init__(
        self,
        time_of_day: float = 13.0,
        *,
        time_scale: float = 0.0,
        transition_speed: float = 4.0,
        moon_phase: float = 0.35,
        moon_offset_deg: float = 155.0,
        moon_inclination_deg: float = 14.0,
        moon_color: str | tuple[float, ...] | list[float] = 'blue',
        moon_horizon_tint: bool = True,
        stars_intensity: float = 1.0,
        cloud_coverage: float = 0.30,
        cloud_density: float = 0.55,
        wind_speed: tuple[float, float] = (0.012, 0.006),
        cloud_color: RGBA = (0.96, 0.97, 1.0, 1.0),
    ) -> None:
        self.time_of_day: float = float(time_of_day) % 24.0
        self.time_scale: float = float(time_scale)
        self.transition_speed: float = float(transition_speed)
        self._target_time: float | None = None
        self.elapsed_time: float = 0.0

        self.zenith_color: RGBA = (0.28, 0.62, 0.95, 1.0)
        self.horizon_color: RGBA = (0.68, 0.86, 0.98, 1.0)
        self.sun_color: RGBA = (1.0, 0.98, 0.90, 1.0)
        self.sun_dir: tuple[float, float, float] = (0.4, 0.8, 0.5)
        self.ambient: float = 0.85

        self.moon_phase: float = max(-1.0, min(1.0, float(moon_phase)))
        self.moon_offset_deg: float = float(moon_offset_deg)
        self.moon_inclination_deg: float = float(moon_inclination_deg)
        self.base_moon_color: RGBA = resolve_moon_color(moon_color)
        self.moon_color: RGBA = self.base_moon_color
        self.moon_horizon_tint: bool = bool(moon_horizon_tint)
        self.moon_dir: tuple[float, float, float] = (-0.4, 0.7, -0.5)
        self.stars_intensity: float = float(stars_intensity)

        self.cloud_coverage: float = max(0.0, min(1.0, float(cloud_coverage)))
        self.cloud_density: float = max(0.0, min(1.0, float(cloud_density)))
        self.wind_speed: tuple[float, float] = (float(wind_speed[0]), float(wind_speed[1]))
        self.cloud_offset: tuple[float, float] = (0.0, 0.0)
        self.cloud_color: RGBA = cloud_color
        self._target_weather: tuple[float, float, RGBA] | None = None

        self._recompute()

    def set_time(self, hours_or_preset: float | str, *, smooth: bool = True) -> None:
        """Set time in hours (0..24) or preset ('morning', 'day', 'evening', 'night')."""
        if isinstance(hours_or_preset, str):
            val = TIME_PRESETS.get(hours_or_preset.strip().lower(), 13.0)
        else:
            val = float(hours_or_preset) % 24.0

        if smooth:
            self._target_time = val
        else:
            self._target_time = None
            self.time_of_day = val
            self._recompute()

    def set_moon_color(
        self,
        color_or_preset: str | tuple[float, ...] | list[float],
        *,
        phase: float | None = None,
    ) -> None:
        """Update lunar tint ('blue', 'silver', 'warm', 'harvest', 'blood', or RGBA) and optional phase."""
        self.base_moon_color = resolve_moon_color(color_or_preset, self.base_moon_color)
        if phase is not None:
            self.moon_phase = max(-1.0, min(1.0, float(phase)))
        self._recompute()

    def set_wind(self, vx: float, vz: float) -> None:
        """Update horizontal cloud drift velocity smoothly without UV jumps."""
        self.wind_speed = (float(vx), float(vz))

    def set_cloud_mode(self, mode: str, *, smooth: bool = True) -> None:
        """Switch between light white 'clouds' and dark heavy 'storm' thunderclouds."""
        cfg = CLOUD_MODE_PRESETS.get(mode.strip().lower(), CLOUD_MODE_PRESETS['clouds'])
        self.set_weather(
            float(cfg['coverage']),
            float(cfg['density']),
            cloud_color=cfg['color'],  # type: ignore[arg-type]
            smooth=smooth,
        )

    def set_weather(
        self,
        preset_or_coverage: str | float,
        density: float | None = None,
        *,
        cloud_color: RGBA | None = None,
        smooth: bool = True,
    ) -> None:
        """Switch weather preset ('clear', 'partly_cloudy', 'overcast', 'storm') or explicit values."""
        if isinstance(preset_or_coverage, str):
            cfg = WEATHER_PRESETS.get(preset_or_coverage.strip().lower(), WEATHER_PRESETS['clear'])
            cov = float(cfg['coverage'])
            den = float(cfg['density']) if density is None else float(density)
            col: RGBA = cloud_color if cloud_color is not None else cfg['color']  # type: ignore[assignment]
        else:
            cov = max(0.0, min(1.0, float(preset_or_coverage)))
            den = self.cloud_density if density is None else max(0.0, min(1.0, float(density)))
            if cloud_color is not None:
                col = cloud_color
            else:
                # Автоматически затемняем оттенок при высокой плотности/покрытии (режим туч)
                storm_t = max(0.0, min(1.0, (cov - 0.55) / 0.40))
                col = _lerp4((0.97, 0.98, 1.00, 1.0), (0.36, 0.40, 0.48, 1.0), storm_t)

        if smooth:
            self._target_weather = (cov, den, col)
        else:
            self._target_weather = None
            self.cloud_coverage = cov
            self.cloud_density = den
            self.cloud_color = col

    def update(self, dt: float) -> None:
        """Advance elapsed animation time, cloud drift, day/night cycle, and weather transitions."""
        if dt > 0.0:
            self.elapsed_time += dt
            ox, oz = self.cloud_offset
            wx, wz = self.wind_speed
            self.cloud_offset = (ox + wx * dt, oz + wz * dt)

        changed = False
        if self._target_time is not None and dt > 0.0:
            diff = (self._target_time - self.time_of_day + 12.0) % 24.0 - 12.0
            if abs(diff) < 0.02:
                self.time_of_day = self._target_time
                self._target_time = None
            else:
                step = diff * min(1.0, self.transition_speed * dt)
                self.time_of_day = (self.time_of_day + step) % 24.0
            changed = True
        elif self.time_scale != 0.0 and dt > 0.0:
            self.time_of_day = (self.time_of_day + self.time_scale * dt) % 24.0
            changed = True

        if self._target_weather is not None and dt > 0.0:
            t_cov, t_den, t_col = self._target_weather
            blend = min(1.0, self.transition_speed * 0.5 * dt)
            self.cloud_coverage += (t_cov - self.cloud_coverage) * blend
            self.cloud_density += (t_den - self.cloud_density) * blend
            self.cloud_color = _lerp4(self.cloud_color, t_col, blend)
            if (
                abs(t_cov - self.cloud_coverage) < 0.005
                and abs(t_den - self.cloud_density) < 0.005
            ):
                self.cloud_coverage = t_cov
                self.cloud_density = t_den
                self.cloud_color = t_col
                self._target_weather = None

        if changed:
            self._recompute()

    def _recompute(self) -> None:
        t_cur = self.time_of_day
        for i in range(len(_SKY_KEYFRAMES) - 1):
            t0, z0, h0, s0, a0 = _SKY_KEYFRAMES[i]
            t1, z1, h1, s1, a1 = _SKY_KEYFRAMES[i + 1]
            if t0 <= t_cur <= t1:
                alpha = (t_cur - t0) / max(1e-5, t1 - t0)
                zr, zg, zb = _lerp3(z0, z1, alpha)
                hr, hg, hb = _lerp3(h0, h1, alpha)
                sr, sg, sb = _lerp3(s0, s1, alpha)
                self.zenith_color = (zr, zg, zb, 1.0)
                self.horizon_color = (hr, hg, hb, 1.0)
                self.sun_color = (sr, sg, sb, 1.0)
                self.ambient = a0 + (a1 - a0) * alpha
                break

        # Орбита Солнца
        sun_angle = ((t_cur - 6.0) / 24.0) * 2.0 * math.pi
        sx = math.cos(sun_angle) * 0.65
        sy = math.sin(sun_angle)
        sz = -0.55
        s_len = math.hypot(sx, sy, sz) or 1.0
        self.sun_dir = (sx / s_len, sy / s_len, sz / s_len)

        # Независимая орбита Луны
        moon_angle = sun_angle + math.radians(self.moon_offset_deg)
        inc_rad = math.radians(self.moon_inclination_deg)
        mx = math.cos(moon_angle) * 0.65
        my = math.sin(moon_angle) * math.cos(inc_rad) + 0.12
        mz = -0.55 + math.sin(moon_angle) * math.sin(inc_rad)
        m_len = math.hypot(mx, my, mz) or 1.0
        self.moon_dir = (mx / m_len, my / m_len, mz / m_len)

        # Тёплый атмосферный оттенок Луны у горизонта
        if self.moon_horizon_tint:
            low_factor = max(0.0, min(1.0, 1.0 - max(0.0, self.moon_dir[1]) / 0.35))
            warm_rgb = (1.0, 0.70, 0.42)
            mr, mg, mb = _lerp3(self.base_moon_color[:3], warm_rgb, low_factor * 0.55)
            self.moon_color = (mr, mg, mb, self.base_moon_color[3])
        else:
            self.moon_color = self.base_moon_color
