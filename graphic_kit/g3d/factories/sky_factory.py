from __future__ import annotations

import math
from typing import Callable

import numpy as np

from graphic_kit.g3d.m3d.mesh import Mesh, VertexFormat
from graphic_kit.g3d.m3d.model import Model, ModelPart
from graphic_kit.textures.texture import Texture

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

class SkyFactory:
    """Procedural builder for 3D sky domes and horizon ground disks."""

    @classmethod
    def sky_dome(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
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
