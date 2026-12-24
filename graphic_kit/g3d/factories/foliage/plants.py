from __future__ import annotations

import numpy as np

from graphic_kit.g3d.factories.base_model_factory import BaseModelFactory, RGBA
from graphic_kit.g3d.factories.mesh_utils import MeshBuilder
from graphic_kit.g3d.m3d.mesh import Mesh
from graphic_kit.g3d.m3d.model import Model, ModelPart
from graphic_kit.textures.texture import Texture


def build_cone_or_frustum(
    r_bottom: float,
    r_top: float,
    y0: float,
    y1: float,
    segments: int,
    uv_scale: float,
) -> Mesh:
    """Build a vertical cone or truncated cone mesh along Y from y0 to y1."""
    seg = max(5, int(segments))
    angles = np.linspace(0.0, 2.0 * np.pi, seg + 1, dtype=np.float32)
    h = y1 - y0
    slope_y = (r_bottom - r_top) / max(1e-5, h)
    circumference = 2.0 * np.pi * max(r_bottom, r_top) * uv_scale

    mb = MeshBuilder()
    for i in range(seg):
        a0, a1 = float(angles[i]), float(angles[i + 1])
        c0, s0 = float(np.cos(a0)), float(np.sin(a0))
        c1, s1 = float(np.cos(a1)), float(np.sin(a1))

        p00 = (c0 * r_bottom, y0, s0 * r_bottom)
        p10 = (c1 * r_bottom, y0, s1 * r_bottom)
        p11 = (c1 * r_top, y1, s1 * r_top)
        p01 = (c0 * r_top, y1, s0 * r_top)

        # Вычисляем сглаженные нормали вдоль образующей конуса
        n0_raw = np.array([c0, slope_y, s0], dtype=np.float32)
        n0_raw /= max(1e-8, float(np.linalg.norm(n0_raw)))
        n1_raw = np.array([c1, slope_y, s1], dtype=np.float32)
        n1_raw /= max(1e-8, float(np.linalg.norm(n1_raw)))

        n0 = (float(n0_raw[0]), float(n0_raw[1]), float(n0_raw[2]))
        n1 = (float(n1_raw[0]), float(n1_raw[1]), float(n1_raw[2]))

        u0 = (i / seg) * circumference
        u1 = ((i + 1) / seg) * circumference
        v0, v1 = 0.0, h * uv_scale

        mb.add_quad(
            [p00, p10, p11, p01],
            normals=(n0, n1, n1, n0),
            uvs=((u0, v0), (u1, v0), (u1, v1), (u0, v1)),
        )

    return mb.build()


def build_tree(
    height: float = 4.5,
    *,
    trunk_radius: float = 0.22,
    crown_radius: float = 1.4,
    style: str = 'deciduous',
    segments: int = 8,
    uv_scale: float = 0.5,
    trunk_texture: Texture | None = None,
    foliage_texture: Texture | None = None,
    trunk_color: RGBA = (0.38, 0.25, 0.14, 1.0),
    foliage_color: RGBA = (0.20, 0.48, 0.22, 1.0),
    name: str = 'tree',
    auto_bounds: bool = True,
) -> Model:
    """Create a procedural 3D tree with base at Y=0 ('pine' tiered cones or 'deciduous' rounded crown)."""
    st = style.strip().lower()
    trunk_h = height * (0.28 if st == 'pine' else 0.42)
    trunk_key = f'foliage_trunk_{trunk_radius}_{trunk_h}_{segments}_{uv_scale}'

    parts: list[ModelPart] = [
        BaseModelFactory.make_part(
            BaseModelFactory.get_or_create_mesh(
                trunk_key,
                lambda: build_cone_or_frustum(trunk_radius, trunk_radius * 0.72, 0.0, trunk_h, segments, uv_scale),
            ),
            name='trunk',
            texture=trunk_texture,
            color=trunk_color,
        )
    ]

    if st == 'pine':
        # Ярусная хвойная крона из нескольких конусов
        tiers = 3
        crown_h = height - trunk_h * 0.75
        tier_h = crown_h / tiers
        for i in range(tiers):
            y0 = trunk_h * 0.75 + i * tier_h * 0.78
            y1 = y0 + tier_h * 1.25
            r_b = crown_radius * (1.0 - i * 0.24)
            key = f'foliage_pine_tier_{r_b:.3f}_{y0:.3f}_{y1:.3f}_{segments}_{uv_scale}'
            parts.append(
                BaseModelFactory.make_part(
                    BaseModelFactory.get_or_create_mesh(
                        key,
                        lambda rb=r_b, ay0=y0, ay1=y1: build_cone_or_frustum(rb, 0.02, ay0, ay1, segments, uv_scale),
                    ),
                    name=f'crown_{i}',
                    texture=foliage_texture,
                    color=foliage_color,
                )
            )
    else:
        # Округлая лиственная крона из двух усечённых конусов
        mid_y = trunk_h + (height - trunk_h) * 0.45
        k1 = f'foliage_crown_low_{crown_radius}_{trunk_h:.3f}_{mid_y:.3f}_{segments}_{uv_scale}'
        k2 = f'foliage_crown_top_{crown_radius}_{mid_y:.3f}_{height:.3f}_{segments}_{uv_scale}'
        parts.append(
            BaseModelFactory.make_part(
                BaseModelFactory.get_or_create_mesh(
                    k1,
                    lambda: build_cone_or_frustum(crown_radius * 0.65, crown_radius, trunk_h * 0.9, mid_y, segments, uv_scale),
                ),
                name='crown_lower',
                texture=foliage_texture,
                color=foliage_color,
            )
        )
        parts.append(
            BaseModelFactory.make_part(
                BaseModelFactory.get_or_create_mesh(
                    k2,
                    lambda: build_cone_or_frustum(crown_radius, 0.05, mid_y, height, segments, uv_scale),
                ),
                name='crown_upper',
                texture=foliage_texture,
                color=foliage_color,
            )
        )

    return BaseModelFactory.make_model(parts, name=name, auto_bounds=auto_bounds)


def build_bush(
    radius: float = 0.75,
    height: float = 0.9,
    *,
    segments: int = 8,
    uv_scale: float = 0.5,
    texture: Texture | None = None,
    color: RGBA = (0.24, 0.54, 0.25, 1.0),
    name: str = 'bush',
    auto_bounds: bool = True,
) -> Model:
    """Create a low-poly 3D shrub/bush with base at Y=0."""
    mid_y = height * 0.45
    k1 = f'foliage_bush_low_{radius}_{height}_{segments}_{uv_scale}'
    k2 = f'foliage_bush_top_{radius}_{height}_{segments}_{uv_scale}'
    parts = [
        BaseModelFactory.make_part(
            BaseModelFactory.get_or_create_mesh(
                k1,
                lambda: build_cone_or_frustum(radius * 0.7, radius, 0.0, mid_y, segments, uv_scale),
            ),
            name='bush_lower',
            texture=texture,
            color=color,
        ),
        BaseModelFactory.make_part(
            BaseModelFactory.get_or_create_mesh(
                k2,
                lambda: build_cone_or_frustum(radius, 0.04, mid_y, height, segments, uv_scale),
            ),
            name='bush_upper',
            texture=texture,
            color=color,
        ),
    ]
    return BaseModelFactory.make_model(parts, name=name, auto_bounds=auto_bounds)


def build_grass(
    width: float = 0.8,
    height: float = 0.45,
    *,
    texture: Texture | None = None,
    color: RGBA = (0.28, 0.62, 0.26, 1.0),
    name: str = 'grass',
    auto_bounds: bool = True,
) -> Model:
    """Create a crossed-billboard grass tuft with base at Y=0."""
    cache_key = f'foliage_grass_{width}_{height}'

    def _build() -> Mesh:
        d = (width * 0.5) * 0.7071
        mb = MeshBuilder()
        # Две пересекающиеся плоскости под 90 градусов
        mb.add_quad([(-d, 0.0, -d), (d, 0.0, d), (d, height, d), (-d, height, -d)], normal=(-0.7071, 0.0, 0.7071))
        mb.add_quad([(-d, 0.0, d), (d, 0.0, -d), (d, height, -d), (-d, height, d)], normal=(0.7071, 0.0, 0.7071))
        return mb.build()

    mesh = BaseModelFactory.get_or_create_mesh(cache_key, _build)
    return BaseModelFactory.from_single_mesh(
        mesh,
        name=name,
        texture=texture,
        color=color,
        double_sided=True,
        auto_bounds=auto_bounds,
    )
