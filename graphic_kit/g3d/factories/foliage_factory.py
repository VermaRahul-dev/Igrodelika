from __future__ import annotations

from typing import Callable

import numpy as np

from graphic_kit.g3d.m3d.mesh import Mesh, VertexFormat
from graphic_kit.g3d.m3d.model import Model, ModelPart
from graphic_kit.textures.texture import Texture




def _build_cone_or_frustum(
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

    verts: list[float] = []
    idxs: list[int] = []
    base = 0

    for i in range(seg):
        a0, a1 = float(angles[i]), float(angles[i + 1])
        c0, s0 = float(np.cos(a0)), float(np.sin(a0))
        c1, s1 = float(np.cos(a1)), float(np.sin(a1))

        p00 = (c0 * r_bottom, y0, s0 * r_bottom)
        p10 = (c1 * r_bottom, y0, s1 * r_bottom)
        p11 = (c1 * r_top, y1, s1 * r_top)
        p01 = (c0 * r_top, y1, s0 * r_top)

        n0 = np.array([c0, slope_y, s0], dtype=np.float32)
        n0 /= max(1e-8, float(np.linalg.norm(n0)))
        n1 = np.array([c1, slope_y, s1], dtype=np.float32)
        n1 /= max(1e-8, float(np.linalg.norm(n1)))

        u0 = (i / seg) * 2.0 * np.pi * max(r_bottom, r_top) * uv_scale
        u1 = ((i + 1) / seg) * 2.0 * np.pi * max(r_bottom, r_top) * uv_scale
        v0, v1 = 0.0, h * uv_scale

        quad = [
            (p00, n0, u0, v0),
            (p10, n1, u1, v0),
            (p11, n1, u1, v1),
            (p01, n0, u0, v1),
        ]
        for p, n, u, v in quad:
            verts.extend([p[0], p[1], p[2], float(n[0]), float(n[1]), float(n[2]), float(u), float(v)])
        idxs.extend([base, base + 1, base + 2, base + 2, base + 3, base])
        base += 4

    return Mesh(
        vertices=np.array(verts, dtype=np.float32),
        indices=np.array(idxs, dtype=np.uint16),
        format=VertexFormat.POS3_NORM_UV,
    )


class FoliageFactory:
    """Procedural 3D builder for trees, bushes, and grass clusters."""

    @classmethod
    def tree(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
        height: float = 4.5,
        *,
        trunk_radius: float = 0.22,
        crown_radius: float = 1.4,
        style: str = 'deciduous',
        segments: int = 8,
        uv_scale: float = 0.5,
        trunk_texture: Texture | None = None,
        foliage_texture: Texture | None = None,
        trunk_color: tuple[float, float, float, float] = (0.38, 0.25, 0.14, 1.0),
        foliage_color: tuple[float, float, float, float] = (0.20, 0.48, 0.22, 1.0),
        name: str = 'tree',
        auto_bounds: bool = True,
    ) -> Model:
        """Create a procedural 3D tree with base at Y=0 ('pine' tiered cones or 'deciduous' rounded crown)."""
        st = style.strip().lower()
        trunk_h = height * (0.28 if st == 'pine' else 0.42)
        trunk_key = f'foliage_trunk_{trunk_radius}_{trunk_h}_{segments}_{uv_scale}'

        parts: list[ModelPart] = [
            ModelPart(
                name='trunk',
                mesh=get_mesh(
                    trunk_key,
                    lambda: _build_cone_or_frustum(trunk_radius, trunk_radius * 0.72, 0.0, trunk_h, segments, uv_scale),
                ),
                texture=trunk_texture,
                color=trunk_color,
                draw_mode='triangles',
            )
        ]

        if st == 'pine':
            tiers = 3
            crown_h = height - trunk_h * 0.75
            tier_h = crown_h / tiers
            for i in range(tiers):
                y0 = trunk_h * 0.75 + i * tier_h * 0.78
                y1 = y0 + tier_h * 1.25
                r_b = crown_radius * (1.0 - i * 0.24)
                key = f'foliage_pine_tier_{r_b:.3f}_{y0:.3f}_{y1:.3f}_{segments}_{uv_scale}'
                parts.append(
                    ModelPart(
                        name=f'crown_{i}',
                        mesh=get_mesh(
                            key,
                            lambda rb=r_b, ay0=y0, ay1=y1: _build_cone_or_frustum(rb, 0.02, ay0, ay1, segments, uv_scale),
                        ),
                        texture=foliage_texture,
                        color=foliage_color,
                        draw_mode='triangles',
                    )
                )
        else:
            mid_y = trunk_h + (height - trunk_h) * 0.45
            k1 = f'foliage_crown_low_{crown_radius}_{trunk_h:.3f}_{mid_y:.3f}_{segments}_{uv_scale}'
            k2 = f'foliage_crown_top_{crown_radius}_{mid_y:.3f}_{height:.3f}_{segments}_{uv_scale}'
            parts.append(
                ModelPart(
                    name='crown_lower',
                    mesh=get_mesh(
                        k1,
                        lambda: _build_cone_or_frustum(crown_radius * 0.65, crown_radius, trunk_h * 0.9, mid_y, segments, uv_scale),
                    ),
                    texture=foliage_texture,
                    color=foliage_color,
                    draw_mode='triangles',
                )
            )
            parts.append(
                ModelPart(
                    name='crown_upper',
                    mesh=get_mesh(
                        k2,
                        lambda: _build_cone_or_frustum(crown_radius, 0.05, mid_y, height, segments, uv_scale),
                    ),
                    texture=foliage_texture,
                    color=foliage_color,
                    draw_mode='triangles',
                )
            )

        model = Model(name=name, parts=parts)
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
            model.compute_culling_radius()
        return model

    @classmethod
    def bush(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
        radius: float = 0.75,
        height: float = 0.9,
        *,
        segments: int = 8,
        uv_scale: float = 0.5,
        texture: Texture | None = None,
        color: tuple[float, float, float, float] = (0.24, 0.54, 0.25, 1.0),
        name: str = 'bush',
        auto_bounds: bool = True,
    ) -> Model:
        """Create a low-poly 3D shrub/bush with base at Y=0."""
        mid_y = height * 0.45
        k1 = f'foliage_bush_low_{radius}_{height}_{segments}_{uv_scale}'
        k2 = f'foliage_bush_top_{radius}_{height}_{segments}_{uv_scale}'
        parts = [
            ModelPart(
                name='bush_lower',
                mesh=get_mesh(k1, lambda: _build_cone_or_frustum(radius * 0.7, radius, 0.0, mid_y, segments, uv_scale)),
                texture=texture,
                color=color,
                draw_mode='triangles',
            ),
            ModelPart(
                name='bush_upper',
                mesh=get_mesh(k2, lambda: _build_cone_or_frustum(radius, 0.04, mid_y, height, segments, uv_scale)),
                texture=texture,
                color=color,
                draw_mode='triangles',
            ),
        ]
        model = Model(name=name, parts=parts)
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
            model.compute_culling_radius()
        return model

    @classmethod
    def grass(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
        width: float = 0.8,
        height: float = 0.45,
        *,
        texture: Texture | None = None,
        color: tuple[float, float, float, float] = (0.28, 0.62, 0.26, 1.0),
        name: str = 'grass',
        auto_bounds: bool = True,
    ) -> Model:
        """Create a crossed-billboard grass tuft with base at Y=0."""
        cache_key = f'foliage_grass_{width}_{height}'

        def _build() -> Mesh:
            hw = width * 0.5
            d = hw * 0.7071
            quads = [
                ([(-d, 0.0, -d), ( d, 0.0,  d), ( d, height,  d), (-d, height, -d)], (-0.7071, 0.0,  0.7071)),
                ([(-d, 0.0,  d), ( d, 0.0, -d), ( d, height, -d), (-d, height,  d)], ( 0.7071, 0.0,  0.7071)),
            ]
            verts: list[float] = []
            idxs: list[int] = []
            base = 0
            for pts, n in quads:
                uvs = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
                for p, (u, v) in zip(pts, uvs):
                    verts.extend([p[0], p[1], p[2], n[0], n[1], n[2], u, v])
                idxs.extend([base, base + 1, base + 2, base + 2, base + 3, base])
                base += 4
            return Mesh(
                vertices=np.array(verts, dtype=np.float32),
                indices=np.array(idxs, dtype=np.uint16),
                format=VertexFormat.POS3_NORM_UV,
            )

        part = ModelPart(
            name=name,
            mesh=get_mesh(cache_key, _build),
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
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
    ) -> tuple[Model | None, list[tuple[float, float, float, float, float, float]]]:
        """Build a procedural foliage Model and its local AABB collider boxes."""
        kind = str(entry.get('type', 'tree')).strip().lower()
        uv_scale = float(entry.get('uv_scale', 0.5))
        solid = bool(entry.get('solid', kind in ('tree', 'bush')))
        boxes: list[tuple[float, float, float, float, float, float]] = []

        if kind == 'tree':
            h = float(entry.get('height', 4.5))
            tr = float(entry.get('trunk_radius', 0.22))
            cr = float(entry.get('crown_radius', 1.4))
            style = str(entry.get('style', 'deciduous'))
            model = cls.tree(
                get_mesh, h,
                trunk_radius=tr,
                crown_radius=cr,
                style=style,
                uv_scale=uv_scale,
                foliage_texture=texture,
                foliage_color=color if entry.get('color') else (0.20, 0.48, 0.22, 1.0),
            )
            if solid:
                boxes.append((-tr, 0.0, -tr, tr, h * 0.45, tr))
            return model, boxes

        if kind == 'bush':
            r = float(entry.get('radius', 0.75))
            h = float(entry.get('height', 0.9))
            model = cls.bush(
                get_mesh, r, h,
                uv_scale=uv_scale,
                texture=texture,
                color=color if entry.get('color') else (0.24, 0.54, 0.25, 1.0),
            )
            if solid:
                hr = r * 0.75
                boxes.append((-hr, 0.0, -hr, hr, h * 0.85, hr))
            return model, boxes

        if kind == 'grass':
            w = float(entry.get('width', 0.8))
            h = float(entry.get('height', 0.45))
            model = cls.grass(
                get_mesh, w, h,
                texture=texture,
                color=color if entry.get('color') else (0.28, 0.62, 0.26, 1.0),
            )
            return model, boxes

        return None, []
