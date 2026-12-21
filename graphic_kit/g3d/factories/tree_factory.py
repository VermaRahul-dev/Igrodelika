from __future__ import annotations

import math
from typing import Callable

import numpy as np

from graphic_kit.g3d.m3d.mesh import Mesh, VertexFormat
from graphic_kit.g3d.m3d.model import Model, ModelPart
from graphic_kit.textures.texture import Texture


def _extract_texture_uv_rect(
    tex: Texture | None,
    *,
    crop_x: tuple[float, float] = (0.0, 1.0),
    crop_y: tuple[float, float] = (0.0, 1.0),
) -> tuple[float, float, float, float]:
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
    verts: list[float],
    idxs: list[int],
    base_vertex: int,
    *,
    points: list[tuple[float, float, float]],
    radii: list[float],
    segments: int,
    t_uv: tuple[float, float, float, float],
) -> int:
    """Append a multi-ring curved cylinder along 3D spine `points` with outward CCW winding."""
    seg = max(5, int(segments))
    tu0, tv0, tu1, tv1 = t_uv
    dv = tv1 - tv0
    angles = np.linspace(0.0, 2.0 * np.pi, seg + 1, dtype=np.float32)

    n_rings = len(points)
    ring_verts: list[list[tuple[tuple[float, float, float], tuple[float, float, float], float, float]]] = []

    for r_idx in range(n_rings):
        cx, cy, cz = points[r_idx]
        rad = radii[r_idx]
        frac = r_idx / max(1, n_rings - 1)
        v_coord = tv0 + dv * frac

        p_prev = points[max(0, r_idx - 1)]
        p_next = points[min(n_rings - 1, r_idx + 1)]
        tx = p_next[0] - p_prev[0]
        ty = max(1e-4, p_next[1] - p_prev[1])
        tz = p_next[2] - p_prev[2]
        t_len = math.hypot(tx, ty, tz) or 1.0
        tx, ty, tz = tx / t_len, ty / t_len, tz / t_len

        row: list[tuple[tuple[float, float, float], tuple[float, float, float], float, float]] = []
        for s_idx in range(seg + 1):
            ang = float(angles[s_idx])
            ca, sa = math.cos(ang), math.sin(ang)
            rx, ry, rz = ca, -(tx * ca + tz * sa) / max(0.35, ty), sa
            r_len = math.hypot(rx, ry, rz) or 1.0
            nx, ny, nz = rx / r_len, ry / r_len, rz / r_len

            px = cx + nx * rad
            py = cy + ny * rad
            pz = cz + nz * rad
            u_coord = tu0 + (tu1 - tu0) * (s_idx / seg)
            row.append(((px, py, pz), (nx, ny, nz), u_coord, v_coord))
        ring_verts.append(row)

    for r_idx in range(n_rings - 1):
        r0 = ring_verts[r_idx]
        r1 = ring_verts[r_idx + 1]
        for s_idx in range(seg):
            quad = (r0[s_idx + 1], r0[s_idx], r1[s_idx], r1[s_idx + 1])
            for p, n, u, v in quad:
                verts.extend([p[0], p[1], p[2], n[0], n[1], n[2], float(u), float(v)])
            idxs.extend([base_vertex, base_vertex + 1, base_vertex + 2, base_vertex + 2, base_vertex + 3, base_vertex])
            base_vertex += 4

    return base_vertex


def _build_curved_trunk_mesh(
    trunk_radius: float,
    trunk_h: float,
    *,
    bend: float = 0.25,
    bend_angle: float = 0.0,
    branches: int = 2,
    rings: int = 7,
    segments: int = 8,
    t_uv: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
) -> Mesh:
    """Build a curved 3D trunk with root flare and optional upper branches."""
    n_rings = max(3, int(rings))
    yaw_rad = math.radians(bend_angle)
    bx_dir = math.cos(yaw_rad)
    bz_dir = math.sin(yaw_rad)

    spine: list[tuple[float, float, float]] = []
    radii: list[float] = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        y = trunk_h * t
        curve = bend * math.sin(t * math.pi * 1.15)
        x = bx_dir * curve
        z = bz_dir * curve
        root_flare = 0.28 * ((1.0 - t) ** 3)
        r = trunk_radius * (1.0 - 0.48 * t + root_flare)
        spine.append((x, y, z))
        radii.append(max(0.03, r))

    verts: list[float] = []
    idxs: list[int] = []
    base = _append_curved_tube(
        verts, idxs, 0,
        points=spine,
        radii=radii,
        segments=segments,
        t_uv=t_uv,
    )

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
        base = _append_curved_tube(
            verts, idxs, base,
            points=b_spine,
            radii=b_radii,
            segments=max(5, segments - 2),
            t_uv=t_uv,
        )

    return Mesh(
        vertices=np.array(verts, dtype=np.float32),
        indices=np.array(idxs, dtype=np.uint16),
        format=VertexFormat.POS3_NORM_UV,
    )


def _build_crossed_crown_mesh(
    crown_radius: float,
    crown_y0: float,
    crown_y1: float,
    n_planes: int,
    c_uv: tuple[float, float, float, float],
    *,
    offset_x: float = 0.0,
    offset_z: float = 0.0,
) -> Mesh:
    """Build multi-plane crossed and slightly tilted foliage cards centered over the curved trunk top."""
    cu0, cv0, cu1, cv1 = c_uv
    verts: list[float] = []
    idxs: list[int] = []
    base = 0
    for p_idx in range(n_planes):
        ang = (np.pi * p_idx) / n_planes
        ca, sa = float(np.cos(ang)), float(np.sin(ang))
        tilt = 0.15 * crown_radius * (1.0 if p_idx % 2 == 0 else -1.0)
        nx, nz = -sa, ca

        p00 = (offset_x - ca * crown_radius, crown_y0, offset_z - sa * crown_radius)
        p10 = (offset_x + ca * crown_radius, crown_y0, offset_z + sa * crown_radius)
        p11 = (offset_x + ca * crown_radius - sa * tilt, crown_y1, offset_z + sa * crown_radius + ca * tilt)
        p01 = (offset_x - ca * crown_radius - sa * tilt, crown_y1, offset_z - sa * crown_radius + ca * tilt)

        quad = [
            (p00, cu0, cv0),
            (p10, cu1, cv0),
            (p11, cu1, cv1),
            (p01, cu0, cv1),
        ]
        for p, u, v in quad:
            verts.extend([p[0], p[1], p[2], nx, 0.35, nz, float(u), float(v)])
        idxs.extend([base, base + 1, base + 2, base + 2, base + 3, base])
        base += 4

    return Mesh(
        vertices=np.array(verts, dtype=np.float32),
        indices=np.array(idxs, dtype=np.uint16),
        format=VertexFormat.POS3_NORM_UV,
    )

class TreeFactory:
    """Image-agnostic procedural 3D tree builder with curved trunks, branches, and alpha-card crowns."""

    @classmethod
    def build(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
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
        trunk_color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        crown_color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        name: str = 'tree',
        auto_bounds: bool = True,
    ) -> Model:
        """Build a 3D tree with a curved/branched 3D trunk (`bark_texture`) and crossed-plane crown."""
        c_uv = _extract_texture_uv_rect(crown_texture, crop_x=crown_crop_x, crop_y=crown_crop_y)
        effective_bark = bark_texture if bark_texture is not None else crown_texture
        t_uv = _extract_texture_uv_rect(effective_bark, crop_x=bark_crop_x, crop_y=bark_crop_y)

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

        trunk_mesh = get_mesh(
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
        crown_mesh = get_mesh(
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
            ModelPart(
                name='trunk',
                mesh=trunk_mesh,
                texture=effective_bark,
                color=trunk_color,
                draw_mode='triangles',
                double_sided=True,
            ),
            ModelPart(
                name='crown',
                mesh=crown_mesh,
                texture=crown_texture,
                color=crown_color,
                draw_mode='triangles',
                double_sided=True,
            ),
        ]
        model = Model(name=name, parts=parts)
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
        bark_texture: Texture | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
    ) -> tuple[Model | None, list[tuple[float, float, float, float, float, float]]]:
        """Build a curved/textured 3D tree Model and its trunk AABB collider from a manifest entry."""
        h = float(entry.get('height', 4.8))
        tr = float(entry.get('trunk_radius', 0.22))
        cr = float(entry.get('crown_radius', 1.8))
        bend = float(entry.get('bend', 0.25))
        bend_angle = float(entry.get('bend_angle', 0.0))
        branches = int(entry.get('branches', 2))
        solid = bool(entry.get('solid', True))

        raw_cx = entry.get('crown_crop_x', (0.0, 1.0))
        raw_cy = entry.get('crown_crop_y', (0.0, 1.0))
        raw_bx = entry.get('bark_crop_x', (0.0, 1.0))
        raw_by = entry.get('bark_crop_y', (0.0, 1.0))

        cx = (float(raw_cx[0]), float(raw_cx[1])) if isinstance(raw_cx, (list, tuple)) and len(raw_cx) >= 2 else (0.0, 1.0)
        cy = (float(raw_cy[0]), float(raw_cy[1])) if isinstance(raw_cy, (list, tuple)) and len(raw_cy) >= 2 else (0.0, 1.0)
        bx = (float(raw_bx[0]), float(raw_bx[1])) if isinstance(raw_bx, (list, tuple)) and len(raw_bx) >= 2 else (0.0, 1.0)
        by = (float(raw_by[0]), float(raw_by[1])) if isinstance(raw_by, (list, tuple)) and len(raw_by) >= 2 else (0.0, 1.0)

        model = cls.build(
            get_mesh,
            crown_texture=texture,
            bark_texture=bark_texture,
            crown_crop_x=cx,
            crown_crop_y=cy,
            bark_crop_x=bx,
            bark_crop_y=by,
            height=h,
            trunk_radius=tr,
            crown_radius=cr,
            bend=bend,
            bend_angle=bend_angle,
            branches=branches,
            planes=int(entry.get('planes', 4)),
            trunk_color=color,
            crown_color=color,
        )
        boxes = [(-tr, 0.0, -tr, tr, h * 0.48, tr)] if solid else []
        return model, boxes
