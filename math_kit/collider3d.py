from __future__ import annotations

import math
from typing import Iterable

import numpy as np

from .geometry3d import (
    broadphase_aabb3d,
    broadphase_spheres,
    collide_aabb3d,
    collide_aabb_triangle,
    collide_sphere_aabb3d,
    collide_sphere_triangle,
    collide_spheres,
    point_in_aabb3d,
    point_in_sphere,
    ray_intersects_aabb3d,
    ray_intersects_sphere,
    transform_aabb3d,
)
from .transform import Transform

AABB3D = tuple[float, float, float, float, float, float]


class Collider3D:
    """Universal 3D collision shape descriptor ('aabb', 'sphere', 'complex', or 'mesh')."""

    __slots__ = (
        'shape',
        'radius',
        'half_x',
        'half_y',
        'half_z',
        'offset_x',
        'offset_y',
        'offset_z',
        'is_trigger',
        'parts',
        'triangles',
        'normals',
        '_local_aabb',
        '_grid',
        '_cell_size',
    )

    def __init__(
        self,
        shape: str = 'aabb',
        *,
        radius: float = 0.5,
        size: tuple[float, float, float] = (1.0, 1.0, 1.0),
        offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
        is_trigger: bool = False,
        parts: Iterable[Collider3D] | None = None,
        triangles: np.ndarray | None = None,
        cell_size: float = 2.0,
    ) -> None:
        self.shape: str = str(shape).strip().lower()
        self.radius: float = max(0.0, float(radius))
        self.half_x: float = max(0.0, float(size[0]) * 0.5)
        self.half_y: float = max(0.0, float(size[1]) * 0.5)
        self.half_z: float = max(0.0, float(size[2]) * 0.5)
        self.offset_x: float = float(offset[0])
        self.offset_y: float = float(offset[1])
        self.offset_z: float = float(offset[2])
        self.is_trigger: bool = bool(is_trigger)
        self.parts: tuple[Collider3D, ...] = tuple(parts) if parts else ()
        self.triangles: np.ndarray | None = None
        self.normals: np.ndarray | None = None
        self._local_aabb: AABB3D = (
            -self.half_x, -self.half_y, -self.half_z,
            self.half_x, self.half_y, self.half_z,
        )
        self._grid: dict[tuple[int, int], list[int]] | None = None
        self._cell_size: float = max(0.25, float(cell_size))

        if triangles is not None:
            self.shape = 'mesh'
            self._init_mesh(triangles)
        elif self.parts:
            self.shape = 'complex'
            self._recompute_local_bounds_from_parts()


    def _init_mesh(self, raw_tris: np.ndarray) -> None:
        tris = np.asarray(raw_tris, dtype=np.float32).reshape(-1, 3, 3)
        if len(tris) == 0:
            self.triangles = np.empty((0, 3, 3), dtype=np.float32)
            self.normals = np.empty((0, 3), dtype=np.float32)
            self._grid = {}
            return

        e1 = tris[:, 1] - tris[:, 0]
        e2 = tris[:, 2] - tris[:, 0]
        norms = np.cross(e1, e2)
        lengths = np.linalg.norm(norms, axis=1)
        valid = lengths > 1e-7

        tris = tris[valid]
        norms = norms[valid] / lengths[valid, None]
        self.triangles = tris
        self.normals = norms

        lo = tris.reshape(-1, 3).min(axis=0)
        hi = tris.reshape(-1, 3).max(axis=0)
        self._local_aabb = (
            float(lo[0]), float(lo[1]), float(lo[2]),
            float(hi[0]), float(hi[1]), float(hi[2]),
        )
        self.offset_x = 0.5 * (self._local_aabb[0] + self._local_aabb[3])
        self.offset_y = 0.5 * (self._local_aabb[1] + self._local_aabb[4])
        self.offset_z = 0.5 * (self._local_aabb[2] + self._local_aabb[5])
        self.half_x = 0.5 * (self._local_aabb[3] - self._local_aabb[0])
        self.half_y = 0.5 * (self._local_aabb[4] - self._local_aabb[1])
        self.half_z = 0.5 * (self._local_aabb[5] - self._local_aabb[2])
        self.radius = math.sqrt(self.half_x ** 2 + self.half_y ** 2 + self.half_z ** 2)

        grid: dict[tuple[int, int], list[int]] = {}
        inv_cell = 1.0 / self._cell_size
        tri_min_x, tri_max_x = tris[:, :, 0].min(axis=1), tris[:, :, 0].max(axis=1)
        tri_min_z, tri_max_z = tris[:, :, 2].min(axis=1), tris[:, :, 2].max(axis=1)

        for idx in range(len(tris)):
            gx0 = int(math.floor(float(tri_min_x[idx]) * inv_cell))
            gx1 = int(math.floor(float(tri_max_x[idx]) * inv_cell))
            gz0 = int(math.floor(float(tri_min_z[idx]) * inv_cell))
            gz1 = int(math.floor(float(tri_max_z[idx]) * inv_cell))
            for gx in range(gx0, gx1 + 1):
                for gz in range(gz0, gz1 + 1):
                    grid.setdefault((gx, gz), []).append(idx)
        self._grid = grid

    def _recompute_local_bounds_from_parts(self) -> None:
        """Compute local bounding box and radius enclosing all child parts."""
        min_x = min_y = min_z = float('inf')
        max_x = max_y = max_z = float('-inf')

        for p in self.parts:
            if p.shape == 'sphere':
                px0, py0, pz0 = p.offset_x - p.radius, p.offset_y - p.radius, p.offset_z - p.radius
                px1, py1, pz1 = p.offset_x + p.radius, p.offset_y + p.radius, p.offset_z + p.radius
            else:
                px0, py0, pz0 = p.offset_x - p.half_x, p.offset_y - p.half_y, p.offset_z - p.half_z
                px1, py1, pz1 = p.offset_x + p.half_x, p.offset_y + p.half_y, p.offset_z + p.half_z
            min_x = min(min_x, px0)
            min_y = min(min_y, py0)
            min_z = min(min_z, pz0)
            max_x = max(max_x, px1)
            max_y = max(max_y, py1)
            max_z = max(max_z, pz1)

        if min_x <= max_x:
            self.offset_x = 0.5 * (min_x + max_x)
            self.offset_y = 0.5 * (min_y + max_y)
            self.offset_z = 0.5 * (min_z + max_z)
            self.half_x = 0.5 * (max_x - min_x)
            self.half_y = 0.5 * (max_y - min_y)
            self.half_z = 0.5 * (max_z - min_z)
            self.radius = math.sqrt(self.half_x ** 2 + self.half_y ** 2 + self.half_z ** 2)

    @classmethod
    def sphere(
        cls,
        radius: float = 0.5,
        *,
        offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
        is_trigger: bool = False,
    ) -> Collider3D:
        return cls('sphere', radius=radius, offset=offset, is_trigger=is_trigger)

    @classmethod
    def aabb(
        cls,
        size: tuple[float, float, float] = (1.0, 1.0, 1.0),
        *,
        offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
        is_trigger: bool = False,
    ) -> Collider3D:
        return cls('aabb', size=size, offset=offset, is_trigger=is_trigger)

    @classmethod
    def complex(
        cls,
        parts: Iterable[Collider3D],
        *,
        is_trigger: bool = False,
    ) -> Collider3D:
        part_list = list(parts)
        if len(part_list) == 1:
            single = part_list[0]
            if is_trigger and not single.is_trigger:
                return cls(
                    single.shape,
                    radius=single.radius,
                    size=(single.half_x * 2.0, single.half_y * 2.0, single.half_z * 2.0),
                    offset=(single.offset_x, single.offset_y, single.offset_z),
                    is_trigger=True,
                )
            return single
        return cls('complex', parts=part_list, is_trigger=is_trigger)

    @classmethod
    def from_mesh(
        cls,
        mesh_or_model: object,
        *,
        is_trigger: bool = False,
        cell_size: float = 2.0,
    ) -> Collider3D:
        """Build a stateless triangle-mesh collider directly from a `Mesh` or `Model`."""
        meshes = []
        if hasattr(mesh_or_model, 'iter_parts'):
            for part in mesh_or_model.iter_parts(recursive=True):
                if getattr(part, 'mesh', None) is not None:
                    meshes.append(part.mesh)
        else:
            meshes.append(mesh_or_model)

        tri_chunks: list[np.ndarray] = []
        for m in meshes:
            verts = getattr(m, 'vertices', None)
            if verts is None or len(verts) == 0:
                continue
            stride = int(getattr(m, 'stride', 3))
            v_arr = np.asarray(verts, dtype=np.float32).reshape(-1, stride)
            pos = v_arr[:, 0:3]
            indices = getattr(m, 'indices', None)
            if indices is not None and len(indices) >= 3:
                idx = np.asarray(indices, dtype=np.int32).reshape(-1, 3)
                tri_chunks.append(pos[idx])
            elif len(pos) >= 3:
                tri_chunks.append(pos[: (len(pos) // 3) * 3].reshape(-1, 3, 3))

        all_tris = np.concatenate(tri_chunks, axis=0) if tri_chunks else np.empty((0, 3, 3), dtype=np.float32)
        return cls('mesh', is_trigger=is_trigger, triangles=all_tris, cell_size=cell_size)




    def world_center(self, transform: Transform) -> tuple[float, float, float]:
        if self.offset_x == 0.0 and self.offset_y == 0.0 and self.offset_z == 0.0:
            return transform.tx, transform.ty, transform.tz
        m = transform.matrix
        ox, oy, oz = self.offset_x, self.offset_y, self.offset_z
        return (
            float(m[0, 0] * ox + m[0, 1] * oy + m[0, 2] * oz + m[0, 3]),
            float(m[1, 0] * ox + m[1, 1] * oy + m[1, 2] * oz + m[1, 3]),
            float(m[2, 0] * ox + m[2, 1] * oy + m[2, 2] * oz + m[2, 3]),
        )

    def bounding_radius(self, transform: Transform) -> float:
        if self.shape == 'sphere':
            return self.radius * max(abs(transform.sx), abs(transform.sy), abs(transform.sz))
        hx = self.half_x * abs(transform.sx)
        hy = self.half_y * abs(transform.sy)
        hz = self.half_z * abs(transform.sz)
        return math.sqrt(hx * hx + hy * hy + hz * hz)

    def get_world_aabb(self, transform: Transform) -> AABB3D:
        if self.shape == 'sphere':
            cx, cy, cz = self.world_center(transform)
            r = self.bounding_radius(transform)
            return cx - r, cy - r, cz - r, cx + r, cy + r, cz + r
        if self.parts:
            min_x = min_y = min_z = float('inf')
            max_x = max_y = max_z = float('-inf')
            for p in self.parts:
                bx0, by0, bz0, bx1, by1, bz1 = p.get_world_aabb(transform)
                min_x = min(min_x, bx0)
                min_y = min(min_y, by0)
                min_z = min(min_z, bz0)
                max_x = max(max_x, bx1)
                max_y = max(max_y, by1)
                max_z = max(max_z, bz1)
            if min_x <= max_x:
                return min_x, min_y, min_z, max_x, max_y, max_z
        return transform_aabb3d(
            self.offset_x - self.half_x,
            self.offset_y - self.half_y,
            self.offset_z - self.half_z,
            self.offset_x + self.half_x,
            self.offset_y + self.half_y,
            self.offset_z + self.half_z,
            transform.matrix,
        )

    def contains_point(self, px: float, py: float, pz: float, transform: Transform) -> bool:
        if self.parts:
            if not point_in_aabb3d(px, py, pz, *self.get_world_aabb(transform)):
                return False
            return any(p.contains_point(px, py, pz, transform) for p in self.parts)
        if self.shape == 'sphere':
            cx, cy, cz = self.world_center(transform)
            return point_in_sphere(px, py, pz, cx, cy, cz, self.bounding_radius(transform))
        return point_in_aabb3d(px, py, pz, *self.get_world_aabb(transform))

    def raycast(
        self,
        ox: float,
        oy: float,
        oz: float,
        dx: float,
        dy: float,
        dz: float,
        transform: Transform,
    ) -> tuple[bool, float]:
        if self.parts:
            hit_any, _ = ray_intersects_aabb3d(ox, oy, oz, dx, dy, dz, *self.get_world_aabb(transform))
            if not hit_any:
                return False, 0.0
            best_dist = float('inf')
            found = False
            for p in self.parts:
                h, d = p.raycast(ox, oy, oz, dx, dy, dz, transform)
                if h and 0.0 <= d < best_dist:
                    best_dist = d
                    found = True
            return (True, best_dist) if found else (False, 0.0)

        if self.shape == 'sphere':
            cx, cy, cz = self.world_center(transform)
            return ray_intersects_sphere(ox, oy, oz, dx, dy, dz, cx, cy, cz, self.bounding_radius(transform))
        return ray_intersects_aabb3d(ox, oy, oz, dx, dy, dz, *self.get_world_aabb(transform))

    def _query_local_triangles(
        self, min_x: float, min_y: float, min_z: float, max_x: float, max_y: float, max_z: float
    ) -> list[int]:
        if self._grid is None or self.triangles is None or len(self.triangles) == 0:
            return []
        inv_cell = 1.0 / self._cell_size
        gx0 = int(math.floor(min_x * inv_cell))
        gx1 = int(math.floor(max_x * inv_cell))
        gz0 = int(math.floor(min_z * inv_cell))
        gz1 = int(math.floor(max_z * inv_cell))

        seen: set[int] = set()
        result: list[int] = []
        tris = self.triangles
        for gx in range(gx0, gx1 + 1):
            for gz in range(gz0, gz1 + 1):
                bucket = self._grid.get((gx, gz))
                if not bucket:
                    continue
                for idx in bucket:
                    if idx in seen:
                        continue
                    seen.add(idx)
                    t = tris[idx]
                    if max(t[0, 1], t[1, 1], t[2, 1]) < min_y or min(t[0, 1], t[1, 1], t[2, 1]) > max_y:
                        continue
                    result.append(idx)
        return result

    def _collide_with_mesh(
        self,
        self_tf: Transform,
        mesh_col: Collider3D,
        mesh_tf: Transform,
    ) -> tuple[bool, float, float, float, float]:
        if mesh_col.triangles is None or len(mesh_col.triangles) == 0:
            return False, 0.0, 0.0, 0.0, 0.0

        if self.parts:
            best: tuple[bool, float, float, float, float] = (False, 0.0, 0.0, 0.0, 0.0)
            for p in self.parts:
                res = p._collide_with_mesh(self_tf, mesh_col, mesh_tf)
                if res[0] and res[4] > best[4]:
                    best = res
            return best

        world_box = self.get_world_aabb(self_tf)
        local_box = transform_aabb3d(*world_box, mesh_tf.inverted_matrix)
        if not broadphase_aabb3d(*local_box, *mesh_col._local_aabb):
            return False, 0.0, 0.0, 0.0, 0.0

        cand_indices = mesh_col._query_local_triangles(*local_box)
        if not cand_indices:
            return False, 0.0, 0.0, 0.0, 0.0

        m = mesh_tf.matrix
        tris = mesh_col.triangles
        norms = mesh_col.normals
        rot_scale = m[:3, :3]
        trans = m[:3, 3]

        best_hit = False
        best_nx = best_ny = best_nz = 0.0
        best_pen = 0.0

        is_sphere = (self.shape == 'sphere')
        if is_sphere:
            scx, scy, scz = self.world_center(self_tf)
            sr = self.bounding_radius(self_tf)

        for idx in cand_indices:
            t_world = tris[idx] @ rot_scale.T + trans
            fn = rot_scale @ norms[idx]
            fn_len = float(np.linalg.norm(fn))
            if fn_len < 1e-7:
                continue
            fnx, fny, fnz = float(fn[0] / fn_len), float(fn[1] / fn_len), float(fn[2] / fn_len)

            if is_sphere:
                hit, nx, ny, nz, pen = collide_sphere_triangle(
                    scx, scy, scz, sr,
                    float(t_world[0, 0]), float(t_world[0, 1]), float(t_world[0, 2]),
                    float(t_world[1, 0]), float(t_world[1, 1]), float(t_world[1, 2]),
                    float(t_world[2, 0]), float(t_world[2, 1]), float(t_world[2, 2]),
                    fnx, fny, fnz,
                )
            else:
                hit, nx, ny, nz, pen = collide_aabb_triangle(
                    *world_box,
                    float(t_world[0, 0]), float(t_world[0, 1]), float(t_world[0, 2]),
                    float(t_world[1, 0]), float(t_world[1, 1]), float(t_world[1, 2]),
                    float(t_world[2, 0]), float(t_world[2, 1]), float(t_world[2, 2]),
                    fnx, fny, fnz,
                )

            if hit and pen > best_pen:
                best_hit = True
                best_nx, best_ny, best_nz, best_pen = nx, ny, nz, pen

        return best_hit, best_nx, best_ny, best_nz, best_pen

    def collide_aabb(self, transform: Transform, box: AABB3D) -> tuple[bool, float, float, float, float]:
        """Test collision against a static world-space AABB."""
        if self.parts:
            outer = self.get_world_aabb(transform)
            if not broadphase_aabb3d(*outer, *box):
                return False, 0.0, 0.0, 0.0, 0.0
            best: tuple[bool, float, float, float, float] = (False, 0.0, 0.0, 0.0, 0.0)
            for p in self.parts:
                res = p.collide_aabb(transform, box)
                if res[0] and res[4] > best[4]:
                    best = res
            return best

        if self.shape == 'sphere':
            cx, cy, cz = self.world_center(transform)
            r = self.bounding_radius(transform)
            return collide_sphere_aabb3d(cx, cy, cz, r, *box)

        ent_box = self.get_world_aabb(transform)
        if not broadphase_aabb3d(*ent_box, *box):
            return False, 0.0, 0.0, 0.0, 0.0
        return collide_aabb3d(*ent_box, *box)

    def collide(
        self,
        self_tf: Transform,
        other: Collider3D,
        other_tf: Transform,
    ) -> tuple[bool, float, float, float, float]:
        c1x, c1y, c1z = self.world_center(self_tf)
        c2x, c2y, c2z = other.world_center(other_tf)
        r1, r2 = self.bounding_radius(self_tf), other.bounding_radius(other_tf)

        if not broadphase_spheres(c1x, c1y, c1z, r1, c2x, c2y, c2z, r2):
            return False, 0.0, 0.0, 0.0, 0.0

        if self.shape == 'mesh' and other.shape == 'mesh':
            return False, 0.0, 0.0, 0.0, 0.0
        if other.shape == 'mesh':
            return self._collide_with_mesh(self_tf, other, other_tf)
        if self.shape == 'mesh':
            hit, nx, ny, nz, pen = other._collide_with_mesh(other_tf, self, self_tf)
            return hit, -nx, -ny, -nz, pen

        if self.parts or other.parts:
            box1, box2 = self.get_world_aabb(self_tf), other.get_world_aabb(other_tf)
            if not broadphase_aabb3d(*box1, *box2):
                return False, 0.0, 0.0, 0.0, 0.0

            parts_a = self.parts if self.parts else (self,)
            parts_b = other.parts if other.parts else (other,)
            best: tuple[bool, float, float, float, float] = (False, 0.0, 0.0, 0.0, 0.0)
            for pa in parts_a:
                for pb in parts_b:
                    res = pa.collide(self_tf, pb, other_tf)
                    if res[0] and res[4] >= best[4]:
                        best = res
            return best

        if self.shape == 'sphere' and other.shape == 'sphere':
            return collide_spheres(c1x, c1y, c1z, r1, c2x, c2y, c2z, r2)
        if self.shape == 'sphere':
            return collide_sphere_aabb3d(c1x, c1y, c1z, r1, *other.get_world_aabb(other_tf))
        if other.shape == 'sphere':
            hit, nx, ny, nz, pen = collide_sphere_aabb3d(c2x, c2y, c2z, r2, *self.get_world_aabb(self_tf))
            return hit, -nx, -ny, -nz, pen

        box1, box2 = self.get_world_aabb(self_tf), other.get_world_aabb(other_tf)
        if not broadphase_aabb3d(*box1, *box2):
            return False, 0.0, 0.0, 0.0, 0.0
        return collide_aabb3d(*box1, *box2)
