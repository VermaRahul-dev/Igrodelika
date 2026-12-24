from __future__ import annotations

import math
from typing import Sequence

import numpy as np

from graphic_kit.g3d.m3d.mesh import Mesh, VertexFormat

Vec3 = tuple[float, float, float]
Vec2 = tuple[float, float]
UVRect = tuple[float, float, float, float]


def compute_tri_normal(p0: Vec3, p1: Vec3, p2: Vec3) -> Vec3:
    """Compute unit normal for triangle (p0, p1, p2) in right-handed CCW winding."""
    ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx
    length = math.hypot(nx, ny, nz)
    if length <= 1e-8:
        return (0.0, 1.0, 0.0)
    inv = 1.0 / length
    return (nx * inv, ny * inv, nz * inv)


class MeshBuilder:
    """
    Incremental builder for 3D meshes in `VertexFormat.POS3_NORM_UV`.
    Eliminates manual vertex/index list manipulation across procedural generators.
    """

    def __init__(self) -> None:
        self._verts: list[float] = []
        self._idxs: list[int] = []
        self._vertex_count: int = 0

    @property
    def vertex_count(self) -> int:
        return self._vertex_count

    def add_vertex(self, pos: Vec3, normal: Vec3, uv: Vec2) -> int:
        idx = self._vertex_count
        self._verts.extend((
            float(pos[0]), float(pos[1]), float(pos[2]),
            float(normal[0]), float(normal[1]), float(normal[2]),
            float(uv[0]), float(uv[1]),
        ))
        self._vertex_count += 1
        return idx

    def add_triangle(
        self,
        pts: Sequence[Vec3],
        *,
        normal: Vec3 | None = None,
        uvs: Sequence[Vec2] = ((0.0, 0.0), (1.0, 0.0), (0.5, 1.0)),
    ) -> None:
        n = normal if normal is not None else compute_tri_normal(pts[0], pts[1], pts[2])
        base = self._vertex_count
        for p, uv in zip(pts, uvs):
            self.add_vertex(p, n, uv)
        self._idxs.extend((base, base + 1, base + 2))

    def add_quad(
        self,
        pts: Sequence[Vec3],
        *,
        normal: Vec3 | None = None,
        normals: Sequence[Vec3] | None = None,
        uv_max: Vec2 | None = None,
        uvs: Sequence[Vec2] | None = None,
    ) -> None:
        """
        Append a CCW quad (p0, p1, p2, p3) split into two triangles (0, 1, 2) and (2, 3, 0).
        Supports either a flat `normal`, per-vertex `normals`, `uv_max=(u_max, v_max)`, or explicit `uvs`.
        """
        if uvs is None:
            u_m, v_m = uv_max if uv_max is not None else (1.0, 1.0)
            resolved_uvs: Sequence[Vec2] = ((0.0, 0.0), (u_m, 0.0), (u_m, v_m), (0.0, v_m))
        else:
            resolved_uvs = uvs

        if normals is not None:
            resolved_normals = normals
        else:
            n = normal if normal is not None else compute_tri_normal(pts[0], pts[1], pts[2])
            resolved_normals = (n, n, n, n)

        base = self._vertex_count
        for p, n_v, uv in zip(pts, resolved_normals, resolved_uvs):
            self.add_vertex(p, n_v, uv)
        self._idxs.extend((base, base + 1, base + 2, base + 2, base + 3, base))

    def add_fan(
        self,
        center: Vec3,
        ring_pts: Sequence[Vec3],
        *,
        normal: Vec3 = (0.0, 1.0, 0.0),
        center_uv: Vec2 = (0.0, 0.0),
        ring_uvs: Sequence[Vec2] | None = None,
        flip_winding: bool = False,
    ) -> None:
        """Append a closed triangle fan around `center` connecting consecutive `ring_pts`."""
        n_ring = len(ring_pts)
        if n_ring < 3:
            return
        c_idx = self.add_vertex(center, normal, center_uv)
        uvs = ring_uvs if ring_uvs is not None else [(0.0, 0.0)] * n_ring
        ring_idxs = [self.add_vertex(p, normal, uv) for p, uv in zip(ring_pts, uvs)]

        for i in range(n_ring):
            nxt = (i + 1) % n_ring
            if flip_winding:
                self._idxs.extend((c_idx, ring_idxs[nxt], ring_idxs[i]))
            else:
                self._idxs.extend((c_idx, ring_idxs[i], ring_idxs[nxt]))

    def add_box(
        self,
        x0: float,
        y0: float,
        z0: float,
        x1: float,
        y1: float,
        z1: float,
        *,
        uv_scale: float = 0.5,
        skip_bottom: bool = False,
    ) -> None:
        """Append an axis-aligned 3D box [x0..x1, y0..y1, z0..z1] with tiled UVs."""
        w = abs(x1 - x0)
        h = abs(y1 - y0)
        d = abs(z1 - z0)
        uw, vh, ud = w * uv_scale, h * uv_scale, d * uv_scale

        # +Z (передняя грань)
        self.add_quad(
            [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
            normal=(0.0, 0.0, 1.0),
            uv_max=(uw, vh),
        )
        # -Z (задняя грань)
        self.add_quad(
            [(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)],
            normal=(0.0, 0.0, -1.0),
            uv_max=(uw, vh),
        )
        # -X (левая грань)
        self.add_quad(
            [(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)],
            normal=(-1.0, 0.0, 0.0),
            uv_max=(ud, vh),
        )
        # +X (правая грань)
        self.add_quad(
            [(x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1)],
            normal=(1.0, 0.0, 0.0),
            uv_max=(ud, vh),
        )
        # +Y (верхняя грань)
        self.add_quad(
            [(x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0)],
            normal=(0.0, 1.0, 0.0),
            uv_max=(uw, ud),
        )
        # -Y (нижняя грань)
        if not skip_bottom:
            self.add_quad(
                [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)],
                normal=(0.0, -1.0, 0.0),
                uv_max=(uw, ud),
            )

    def add_cone(
        self,
        r_bottom: float,
        r_top: float,
        y0: float,
        y1: float,
        *,
        segments: int = 8,
        uv_scale: float = 0.5,
    ) -> None:
        """Append a vertical cone or truncated cone along Y from y0 to y1 with smooth radial normals."""
        seg = max(5, int(segments))
        angles = np.linspace(0.0, 2.0 * math.pi, seg + 1, dtype=np.float32)
        h = y1 - y0
        slope_y = (r_bottom - r_top) / max(1e-5, h)
        circumference = 2.0 * math.pi * max(r_bottom, r_top) * uv_scale

        for i in range(seg):
            a0, a1 = float(angles[i]), float(angles[i + 1])
            c0, s0 = math.cos(a0), math.sin(a0)
            c1, s1 = math.cos(a1), math.sin(a1)

            p00 = (c0 * r_bottom, y0, s0 * r_bottom)
            p10 = (c1 * r_bottom, y0, s1 * r_bottom)
            p11 = (c1 * r_top, y1, s1 * r_top)
            p01 = (c0 * r_top, y1, s0 * r_top)

            # Нормализуем нормали вдоль образующей конуса
            l0 = math.hypot(c0, slope_y, s0) or 1.0
            l1 = math.hypot(c1, slope_y, s1) or 1.0
            n0 = (c0 / l0, slope_y / l0, s0 / l0)
            n1 = (c1 / l1, slope_y / l1, s1 / l1)

            u0 = (i / seg) * circumference
            u1 = ((i + 1) / seg) * circumference
            self.add_quad(
                [p00, p10, p11, p01],
                normals=(n0, n1, n1, n0),
                uvs=((u0, 0.0), (u1, 0.0), (u1, h * uv_scale), (u0, h * uv_scale)),
            )

    def build(self) -> Mesh:
        idx_dtype = np.uint32 if self._vertex_count > 65535 else np.uint16
        return Mesh(
            vertices=np.array(self._verts, dtype=np.float32),
            indices=np.array(self._idxs, dtype=idx_dtype),
            format=VertexFormat.POS3_NORM_UV,
        )


def build_box_mesh(
    width: float,
    height: float,
    depth: float,
    *,
    pivot: str = 'center',
    uv_scale: float = 0.5,
) -> Mesh:
    """Build a standalone 3D box mesh ('center', 'bottom', or 'hinge' at X=0, Y=0)."""
    pv = pivot.strip().lower()
    if pv == 'hinge':
        x0, x1 = 0.0, width
        y0, y1 = 0.0, height
    elif pv == 'bottom':
        x0, x1 = -width * 0.5, width * 0.5
        y0, y1 = 0.0, height
    else:
        x0, x1 = -width * 0.5, width * 0.5
        y0, y1 = -height * 0.5, height * 0.5

    hz = depth * 0.5
    mb = MeshBuilder()
    mb.add_box(x0, y0, -hz, x1, y1, hz, uv_scale=uv_scale)
    return mb.build()


def build_cone_mesh(
    r_bottom: float,
    r_top: float,
    y0: float,
    y1: float,
    *,
    segments: int = 8,
    uv_scale: float = 0.5,
) -> Mesh:
    """Build a standalone vertical cone or truncated cone mesh along Y."""
    mb = MeshBuilder()
    mb.add_cone(r_bottom, r_top, y0, y1, segments=segments, uv_scale=uv_scale)
    return mb.build()
