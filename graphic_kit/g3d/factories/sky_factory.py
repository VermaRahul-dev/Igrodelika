from __future__ import annotations

import math
from typing import Callable

import numpy as np

from graphic_kit.g3d.m3d.mesh import Mesh, VertexFormat
from graphic_kit.g3d.m3d.model import Model, ModelPart
from graphic_kit.textures.texture import Texture


TIME_PRESETS: dict[str, float] = {
    'night': 0.0,
    'morning': 6.5,
    'day': 13.0,
    'evening': 19.0,
}

_SKY_KEYFRAMES: tuple[
    tuple[float, tuple[float, float, float], tuple[float, float, float], tuple[float, float, float], float],
    ...,
] = (
    (0.0,  (0.03, 0.05, 0.14), (0.08, 0.11, 0.24), (0.25, 0.35, 0.60), 0.35),
    (5.0,  (0.10, 0.14, 0.30), (0.45, 0.30, 0.42), (0.85, 0.45, 0.35), 0.50),
    (7.0,  (0.32, 0.58, 0.88), (0.95, 0.68, 0.48), (1.00, 0.82, 0.62), 0.78),
    (13.0, (0.28, 0.62, 0.95), (0.68, 0.86, 0.98), (1.00, 0.98, 0.90), 1.00),
    (18.0, (0.30, 0.48, 0.82), (0.96, 0.55, 0.32), (1.00, 0.60, 0.30), 0.80),
    (20.5, (0.08, 0.10, 0.25), (0.28, 0.18, 0.35), (0.55, 0.32, 0.45), 0.48),
    (24.0, (0.03, 0.05, 0.14), (0.08, 0.11, 0.24), (0.25, 0.35, 0.60), 0.35),
)


def _lerp3(a: tuple[float, float, float], b: tuple[float, float, float], t: float) -> tuple[float, float, float]:
    return (
        a[0] + (b[0] - a[0]) * t,
        a[1] + (b[1] - a[1]) * t,
        a[2] + (b[2] - a[2]) * t,
    )


def _build_sky_dome_mesh(
    radius: float,
    rings: int,
    segments: int,
    below_horizon: float = 0.05,
) -> Mesh:
    """Build an inward-facing hemisphere mesh for a 3D sky dome."""
    r_cnt = max(4, int(rings))
    s_cnt = max(8, int(segments))
    min_phi = -float(below_horizon) * (math.pi * 0.5)
    max_phi = math.pi * 0.5

    verts: list[float] = []
    idxs: list[int] = []

    for r_idx in range(r_cnt + 1):
        t_v = r_idx / r_cnt
        phi = min_phi + (max_phi - min_phi) * t_v
        cos_p = math.cos(phi)
        sin_p = math.sin(phi)
        y = radius * sin_p
        ring_r = radius * cos_p

        for s_idx in range(s_cnt + 1):
            t_u = s_idx / s_cnt
            theta = t_u * 2.0 * math.pi
            cos_t = math.cos(theta)
            sin_t = math.sin(theta)

            x = ring_r * cos_t
            z = ring_r * sin_t
            nx = -cos_p * cos_t
            ny = -sin_p
            nz = -cos_p * sin_t

            verts.extend([x, y, z, nx, ny, nz, t_u, t_v])

    stride = s_cnt + 1
    for r_idx in range(r_cnt):
        for s_idx in range(s_cnt):
            i00 = r_idx * stride + s_idx
            i10 = i00 + 1
            i01 = i00 + stride
            i11 = i01 + 1
            idxs.extend([i00, i01, i11, i11, i10, i00])

    return Mesh(
        vertices=np.array(verts, dtype=np.float32),
        indices=np.array(idxs, dtype=np.uint16),
        format=VertexFormat.POS3_NORM_UV,
    )


def _build_ground_disk_mesh(
    radius: float,
    segments: int,
    uv_scale: float,
    y_offset: float = -0.01,
) -> Mesh:
    """Build a flat circular ground plane mesh with tiled planar UV mapping."""
    s_cnt = max(8, int(segments))
    verts: list[float] = [0.0, float(y_offset), 0.0, 0.0, 1.0, 0.0, 0.0, 0.0]
    idxs: list[int] = []

    for s_idx in range(s_cnt + 1):
        theta = (s_idx / s_cnt) * 2.0 * math.pi
        x = radius * math.cos(theta)
        z = radius * math.sin(theta)
        u = x * uv_scale
        v = z * uv_scale
        verts.extend([x, float(y_offset), z, 0.0, 1.0, 0.0, u, v])

    for s_idx in range(1, s_cnt + 1):
        idxs.extend([0, s_idx + 1, s_idx])

    return Mesh(
        vertices=np.array(verts, dtype=np.float32),
        indices=np.array(idxs, dtype=np.uint16),
        format=VertexFormat.POS3_NORM_UV,
    )


class SkyCycle:
    """Smooth 24-hour time-of-day controller for sky dome colors, sun direction, and ambient level."""

    def __init__(self, time_of_day: float = 13.0, *, time_scale: float = 0.0, transition_speed: float = 4.0) -> None:
        self.time_of_day: float = float(time_of_day) % 24.0
        self.time_scale: float = float(time_scale)
        self.transition_speed: float = float(transition_speed)
        self._target_time: float | None = None

        self.zenith_color: tuple[float, float, float, float] = (0.28, 0.62, 0.95, 1.0)
        self.horizon_color: tuple[float, float, float, float] = (0.68, 0.86, 0.98, 1.0)
        self.sun_color: tuple[float, float, float, float] = (1.0, 0.98, 0.90, 1.0)
        self.sun_dir: tuple[float, float, float] = (0.4, 0.8, 0.5)
        self.ambient: float = 1.0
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

    def update(self, dt: float) -> None:
        """Advance time smoothly toward target preset or along continuous 24h cycle."""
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

        sun_angle = ((t_cur - 6.0) / 24.0) * 2.0 * math.pi
        sx = math.cos(sun_angle) * 0.65
        sy = math.sin(sun_angle)
        sz = -0.55
        s_len = math.hypot(sx, sy, sz) or 1.0
        self.sun_dir = (sx / s_len, sy / s_len, sz / s_len)

class SkyFactory:
    """Procedural builder for 3D sky domes and horizon ground disks."""

    @classmethod
    def sky_dome(
        cls,
        get_mesh: Callable[ [str, Callable[ [], Mesh ]], Mesh],
        *,
        radius: float = 48.0,
        rings: int = 12,
        segments: int = 24,
        below_horizon: float = 0.06,
        texture: Texture | None = None,
        color: tuple[float, float, float, float] = (0.53, 0.76, 0.94, 1.0),
        shader: object | None = None,
        name: str = 'sky_dome',
        auto_bounds: bool = True,
    ) -> Model:
        """Create an inward-facing 3D sky hemisphere."""
        key = f'sky_dome_{radius:.2f}_{rings}_{segments}_{below_horizon:.3f}'
        mesh = get_mesh(
            key,
            lambda: _build_sky_dome_mesh(radius, rings, segments, below_horizon=below_horizon),
        )
        part = ModelPart(
            name='dome',
            mesh=mesh,
            texture=texture,
            color=color,
            shader=shader,
            draw_mode='triangles',
            double_sided=True,
        )
        model = Model(name=name, parts=[part])
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
            model.compute_culling_radius()
        return model

    @classmethod
    def ground_disk(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
        *,
        radius: float = 48.0,
        segments: int = 32,
        uv_scale: float = 0.25,
        y_offset: float = -0.01,
        texture: Texture | None = None,
        color: tuple[float, float, float, float] = (0.28, 0.46, 0.25, 1.0),
        name: str = 'ground_disk',
        auto_bounds: bool = True,
    ) -> Model:
        """Create a circular horizon ground plane placed slightly below `y = 0`."""
        key = f'ground_disk_{radius:.2f}_{segments}_{uv_scale:.3f}_{y_offset:.3f}'
        mesh = get_mesh(
            key,
            lambda: _build_ground_disk_mesh(radius, segments, uv_scale, y_offset=y_offset),
        )
        part = ModelPart(
            name='ground',
            mesh=mesh,
            texture=texture,
            color=color,
            draw_mode='triangles',
            double_sided=True,
        )
        model = Model(name=name, parts=[part])
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
            model.compute_culling_radius()
        return model

    @classmethod
    def build_entry(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
        entry: dict,
        *,
        texture: Texture | None = None,
        ground_texture: Texture | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
    ) -> tuple[Model | None, list[tuple[float, float, float, float, float, float]]]:
        """Build a `sky_dome`, `ground_disk`, or combined `sky_horizon` Model from a manifest entry."""
        kind = str(entry.get('type', 'sky_dome')).strip().lower()
        radius = float(entry.get('radius', 48.0))
        segments = int(entry.get('segments', 24))
        rings = int(entry.get('rings', 12))
        uv_scale = float(entry.get('uv_scale', 0.25))

        if kind == 'ground_disk':
            g_col = color if 'color' in entry else (0.28, 0.46, 0.25, 1.0)
            y_off = float(entry.get('y_offset', -0.01))
            model = cls.ground_disk(
                get_mesh,
                radius=radius,
                segments=segments,
                uv_scale=uv_scale,
                y_offset=y_off,
                texture=texture,
                color=g_col,
            )
            return model, []

        sky_col = color if 'color' in entry else (0.53, 0.76, 0.94, 1.0)
        dome_model = cls.sky_dome(
            get_mesh,
            radius=radius,
            rings=rings,
            segments=segments,
            below_horizon=float(entry.get('below_horizon', 0.06)),
            texture=texture,
            color=sky_col,
        )

        if kind in ('sky_horizon', 'horizon'):
            raw_gcol = entry.get('ground_color')
            if isinstance(raw_gcol, (list, tuple)) and len(raw_gcol) >= 3:
                g_col = (
                    float(raw_gcol[0]),
                    float(raw_gcol[1]),
                    float(raw_gcol[2]),
                    float(raw_gcol[3]) if len(raw_gcol) >= 4 else 1.0,
                )
            else:
                g_col = (0.28, 0.46, 0.25, 1.0)

            disk_model = cls.ground_disk(
                get_mesh,
                radius=radius,
                segments=max(24, segments),
                uv_scale=uv_scale,
                y_offset=float(entry.get('y_offset', -0.01)),
                texture=ground_texture,
                color=g_col,
            )
            dome_model.parts.extend(disk_model.parts)
            dome_model.compute_bounds(include_parts=True)

        return dome_model, []

