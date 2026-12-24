from __future__ import annotations

import math

import numpy as np

from graphic_kit.g3d.factories.base_model_factory import BaseModelFactory, RGBA
from graphic_kit.g3d.factories.mesh_utils import MeshBuilder, UVRect, Vec2, Vec3
from graphic_kit.g3d.m3d.mesh import Mesh
from graphic_kit.g3d.m3d.model import Model
from graphic_kit.textures.texture import Texture


def extract_texture_uv_rect(
    tex: Texture | None,
    *,
    crop_x: tuple[float, float] = (0.0, 1.0),
    crop_y: tuple[float, float] = (0.0, 1.0),
) -> UVRect:
    """Read (u0, v0, u1, v1) in 3D bottom-up UV space from a Kivy Texture/sub-region."""
    u0, v_bottom, u1, v_top = 0.0, 0.0, 1.0, 1.0
    if tex is not None:
        tc = getattr(tex, 'tex_coords', None)
        if tc is None and getattr(tex, 'native', None) is not None:
            tc = getattr(tex.native, 'tex_coords', None)
        if isinstance(tc, (list, tuple)) and len(tc) >= 8:
            us = tc[0::2]
            vs = tc[1::2]
            u0, u1 = float(min(us)), float(max(us))
            v_bottom, v_top = float(max(vs)), float(min(vs))
        else:
            uv = getattr(tex, 'uv', None)
            if isinstance(uv, (list, tuple)) and len(uv) >= 4:
                u0, u1 = float(min(uv[0], uv[2])), float(max(uv[0], uv[2]))
                v_bottom, v_top = float(max(uv[1], uv[3])), float(min(uv[1], uv[3]))

    du = u1 - u0
    dv = v_top - v_bottom
    return (
        u0 + du * float(crop_x[0]),
        v_bottom + dv * float(crop_y[0]),
        u0 + du * float(crop_x[1]),
        v_bottom + dv * float(crop_y[1]),
    )


def _append_curved_tube(
    mb: MeshBuilder,
    *,
    points: list[Vec3],
    radii: list[float],
    segments: int,
    t_uv: UVRect,
) -> None:
    """Append a multi-ring curved cylinder along 3D spine `points` with outward CCW winding."""
    seg = max(5, int(segments))
    tu0, tv0, tu1, tv1 = t_uv
    dv = tv1 - tv0
    angles = np.linspace(0.0, 2.0 * np.pi, seg + 1, dtype=np.float32)

    n_rings = len(points)
    ring_verts: list[list[tuple[Vec3, Vec3, Vec2]]] = []

    for r_idx in range(n_rings):
        cx, cy, cz = points[r_idx]
        rad = radii[r_idx]
        frac = r_idx / max(1, n_rings - 1)
        v_coord = tv0 + dv * frac

        # Вычисляем касательную вдоль осевой линии ствола
        p_prev = points[max(0, r_idx - 1)]
        p_next = points[min(n_rings - 1, r_idx + 1)]
        tx = p_next[0] - p_prev[0]
        ty = max(1e-4, p_next[1] - p_prev[1])
        tz = p_next[2] - p_prev[2]
        t_len = math.hypot(tx, ty, tz) or 1.0
        tx, ty, tz = tx / t_len, ty / t_len, tz / t_len

        row: list[tuple[Vec3, Vec3, Vec2]] = []
        for s_idx in range(seg + 1):
            ang = float(angles[s_idx])
            ca, sa = math.cos(ang), math.sin(ang)
            rx, ry, rz = ca, -(tx * ca + tz * sa) / max(0.35, ty), sa
            r_len = math.hypot(rx, ry, rz) or 1.0
            nx, ny, nz = rx / r_len, ry / r_len, rz / r_len

            pos = (cx + nx * rad, cy + ny * rad, cz + nz * rad)
            u_coord = tu0 + (tu1 - tu0) * (s_idx / seg)
            row.append((pos, (nx, ny, nz), (u_coord, v_coord)))
        ring_verts.append(row)

    for r_idx in range(n_rings - 1):
        r0 = ring_verts[r_idx]
        r1 = ring_verts[r_idx + 1]
        for s_idx in range(seg):
            v00, v10, v11, v01 = r0[s_idx + 1], r0[s_idx], r1[s_idx], r1[s_idx + 1]
            mb.add_quad(
                [v00[0], v10[0], v11[0], v01[0]],
                normals=(v00[1], v10[1], v11[1], v01[1]),
                uvs=(v00[2], v10[2], v11[2], v01[2]),
            )


def _build_curved_trunk_mesh(
    trunk_radius: float,
    trunk_h: float,
    *,
    bend: float = 0.25,
    bend_angle: float = 0.0,
    branches: int = 2,
    rings: int = 7,
    segments: int = 8,
    t_uv: UVRect = (0.0, 0.0, 1.0, 1.0),
) -> Mesh:
    """Build a curved 3D trunk with root flare and optional upper branches."""
    n_rings = max(3, int(rings))
    yaw_rad = math.radians(bend_angle)
    bx_dir = math.cos(yaw_rad)
    bz_dir = math.sin(yaw_rad)

    spine: list[Vec3] = []
    radii: list[float] = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        y = trunk_h * t
        curve = bend * math.sin(t * math.pi * 1.15)
        root_flare = 0.28 * ((1.0 - t) ** 3)
        r = trunk_radius * (1.0 - 0.48 * t + root_flare)
        spine.append((bx_dir * curve, y, bz_dir * curve))
        radii.append(max(0.03, r))

    mb = MeshBuilder()
    _append_curved_tube(mb, points=spine, radii=radii, segments=segments, t_uv=t_uv)

    # Добавляем верхние ветви
    n_branches = max(0, int(branches))
    for b_idx in range(n_branches):
        start_frac = 0.62 + 0.14 * (b_idx / max(1, n_branches))
        s_idx = min(n_rings - 2, max(1, int(start_frac * (n_rings - 1))))
        sx, sy, sz = spine[s_idx]
        sr = radii[s_idx] * 0.60

        b_ang = yaw_rad + (2.0 * math.pi * b_idx) / max(1, n_branches) + 0.8
        b_len = trunk_h * 0.34
        dx = math.cos(b_ang) * b_len * 0.65
        dz = math.sin(b_ang) * b_len * 0.65
        dy = b_len * 0.72

        b_spine = [
            (sx, sy, sz),
            (sx + dx * 0.55, sy + dy * 0.45, sz + dz * 0.55),
            (sx + dx, sy + dy, sz + dz),
        ]
        b_radii = [sr, sr * 0.65, max(0.02, sr * 0.32)]
        _append_curved_tube(
            mb,
            points=b_spine,
            radii=b_radii,
            segments=max(5, segments - 2),
            t_uv=t_uv,
        )

    return mb.build()


def _build_crossed_crown_mesh(
    crown_radius: float,
    crown_y0: float,
    crown_y1: float,
    n_planes: int,
    c_uv: UVRect,
    *,
    offset_x: float = 0.0,
    offset_z: float = 0.0,
) -> Mesh:
    """Build multi-plane crossed and slightly tilted foliage cards centered over the curved trunk top."""
    cu0, cv0, cu1, cv1 = c_uv
    mb = MeshBuilder()
    for p_idx in range(n_planes):
        ang = (np.pi * p_idx) / n_planes
        ca, sa = float(np.cos(ang)), float(np.sin(ang))
        tilt = 0.15 * crown_radius * (1.0 if p_idx % 2 == 0 else -1.0)
        nx, nz = -sa, ca

        p00 = (offset_x - ca * crown_radius, crown_y0, offset_z - sa * crown_radius)
        p10 = (offset_x + ca * crown_radius, crown_y0, offset_z + sa * crown_radius)
        p11 = (offset_x + ca * crown_radius - sa * tilt, crown_y1, offset_z + sa * crown_radius + ca * tilt)
        p01 = (offset_x - ca * crown_radius - sa * tilt, crown_y1, offset_z - sa * crown_radius + ca * tilt)

        mb.add_quad(
            [p00, p10, p11, p01],
            normal=(nx, 0.35, nz),
            uvs=((cu0, cv0), (cu1, cv0), (cu1, cv1), (cu0, cv1)),
        )
    return mb.build()


def build_curved_tree(
    *,
    crown_texture: Texture | None = None,
    bark_texture: Texture | None = None,
    crown_crop_x: tuple[float, float] = (0.0, 1.0),
    crown_crop_y: tuple[float, float] = (0.0, 1.0),
    bark_crop_x: tuple[float, float] = (0.0, 1.0),
    bark_crop_y: tuple[float, float] = (0.0, 1.0),
    height: float = 4.8,
    trunk_radius: float = 0.22,
    crown_radius: float = 1.8,
    bend: float = 0.25,
    bend_angle: float = 0.0,
    branches: int = 2,
    planes: int = 4,
    segments: int = 8,
    trunk_color: RGBA = (1.0, 1.0, 1.0, 1.0),
    crown_color: RGBA = (1.0, 1.0, 1.0, 1.0),
    name: str = 'tree',
    auto_bounds: bool = True,
) -> Model:
    """Build a 3D tree with a curved/branched 3D trunk (`bark_texture`) and crossed-plane crown."""
    c_uv = extract_texture_uv_rect(crown_texture, crop_x=crown_crop_x, crop_y=crown_crop_y)
    effective_bark = bark_texture if bark_texture is not None else crown_texture
    t_uv = extract_texture_uv_rect(effective_bark, crop_x=bark_crop_x, crop_y=bark_crop_y)

    trunk_h = height * 0.48
    crown_y0 = trunk_h * 0.62
    crown_y1 = height
    n_planes = max(2, int(planes))

    top_curve = float(bend) * math.sin(math.pi * 1.15)
    yaw_rad = math.radians(float(bend_angle))
    top_x = math.cos(yaw_rad) * top_curve * 0.85
    top_z = math.sin(yaw_rad) * top_curve * 0.85

    trunk_key = f'tree_curved_trunk_{trunk_radius}_{trunk_h:.3f}_{bend}_{bend_angle}_{branches}_{segments}_{t_uv}'
    crown_key = f'tree_curved_crown_{crown_radius}_{crown_y0:.3f}_{crown_y1:.3f}_{n_planes}_{top_x:.2f}_{top_z:.2f}_{c_uv}'

    trunk_mesh = BaseModelFactory.get_or_create_mesh(
        trunk_key,
        lambda: _build_curved_trunk_mesh(
            trunk_radius,
            trunk_h,
            bend=float(bend),
            bend_angle=float(bend_angle),
            branches=int(branches),
            segments=segments,
            t_uv=t_uv,
        ),
    )
    crown_mesh = BaseModelFactory.get_or_create_mesh(
        crown_key,
        lambda: _build_crossed_crown_mesh(
            crown_radius,
            crown_y0,
            crown_y1,
            n_planes,
            c_uv,
            offset_x=top_x,
            offset_z=top_z,
        ),
    )

    parts = [
        BaseModelFactory.make_part(
            trunk_mesh,
            name='trunk',
            texture=effective_bark,
            color=trunk_color,
            double_sided=True,
        ),
        BaseModelFactory.make_part(
            crown_mesh,
            name='crown',
            texture=crown_texture,
            color=crown_color,
            double_sided=True,
        ),
    ]
    return BaseModelFactory.make_model(parts, name=name, auto_bounds=auto_bounds)
