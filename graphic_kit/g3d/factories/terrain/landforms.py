from __future__ import annotations

import numpy as np

from graphic_kit.g3d.factories.base_model_factory import BaseModelFactory, RGBA
from graphic_kit.g3d.factories.mesh_utils import MeshBuilder
from graphic_kit.g3d.m3d.mesh import Mesh
from graphic_kit.g3d.m3d.model import Model
from graphic_kit.textures.texture import Texture


def build_rock(
    radius: float = 0.8,
    *,
    subdivisions: int = 2,
    roughness: float = 0.25,
    seed: int = 42,
    uv_scale: float = 0.5,
    texture: Texture | None = None,
    color: RGBA = (0.48, 0.47, 0.45, 1.0),
    name: str = 'rock',
    auto_bounds: bool = True,
) -> Model:
    """Create a faceted low-poly procedural boulder/rock centered at (0, 0, 0)."""
    sub = max(1, min(3, int(subdivisions)))
    cache_key = f'terrain_rock_{radius}_{sub}_{roughness}_{seed}_{uv_scale}'

    def _build() -> Mesh:
        rng = np.random.default_rng(int(seed))
        t = (1.0 + np.sqrt(5.0)) * 0.5
        raw_verts = np.array([
            [-1,  t,  0], [ 1,  t,  0], [-1, -t,  0], [ 1, -t,  0],
            [ 0, -1,  t], [ 0,  1,  t], [ 0, -1, -t], [ 0,  1, -t],
            [ t,  0, -1], [ t,  0,  1], [-t,  0, -1], [-t,  0,  1],
        ], dtype=np.float32)
        raw_verts /= np.linalg.norm(raw_verts, axis=1, keepdims=True)

        faces = [
            (0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
            (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
            (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
            (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1),
        ]

        v_list = raw_verts.tolist()
        # Подразделяем грани икосаэдра для более естественного силуэта
        for _ in range(sub - 1):
            mid_cache: dict[tuple[int, int], int] = {}
            new_faces: list[tuple[int, int, int]] = []

            def _mid(a: int, b: int) -> int:
                key = (a, b) if b > a else (b, a)
                idx = mid_cache.get(key)
                if idx is None:
                    p = (np.array(v_list[a]) + np.array(v_list[b])) * 0.5
                    p /= np.linalg.norm(p)
                    idx = len(v_list)
                    v_list.append(p.tolist())
                    mid_cache[key] = idx
                return idx

            for a, b, c in faces:
                ab, bc, ca = _mid(a, b), _mid(b, c), _mid(c, a)
                new_faces.extend([(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)])
            faces = new_faces

        pts = np.array(v_list, dtype=np.float32)
        disp = 1.0 + rng.uniform(-roughness, roughness, size=(len(pts), 1)).astype(np.float32)
        pts = pts * disp * float(radius)
        pts[:, 1] *= 0.78

        mb = MeshBuilder()
        for a, b, c in faces:
            p0, p1, p2 = pts[a], pts[b], pts[c]
            tri_pts = [
                (float(p0[0]), float(p0[1]), float(p0[2])),
                (float(p1[0]), float(p1[1]), float(p1[2])),
                (float(p2[0]), float(p2[1]), float(p2[2])),
            ]
            uvs = [
                ((p[0] + radius) * uv_scale, (p[2] + radius) * uv_scale)
                for p in tri_pts
            ]
            mb.add_triangle(tri_pts, uvs=uvs)
        return mb.build()

    mesh = BaseModelFactory.get_or_create_mesh(cache_key, _build)
    return BaseModelFactory.from_single_mesh(
        mesh,
        name=name,
        texture=texture,
        color=color,
        auto_bounds=auto_bounds,
    )


def build_mountain(
    width: float = 16.0,
    height: float = 8.0,
    depth: float = 16.0,
    *,
    segments: int = 12,
    seed: int = 7,
    uv_scale: float = 0.15,
    texture: Texture | None = None,
    color: RGBA = (0.42, 0.44, 0.40, 1.0),
    name: str = 'mountain',
    auto_bounds: bool = True,
) -> Model:
    """Create a procedural ridged mountain/hill mesh with base at Y=0 centered on X and Z."""
    seg = max(4, int(segments))
    cache_key = f'terrain_mountain_{width}_{height}_{depth}_{seg}_{seed}_{uv_scale}'

    def _build() -> Mesh:
        rng = np.random.default_rng(int(seed))
        hw, hd = width * 0.5, depth * 0.5
        xs = np.linspace(-hw, hw, seg + 1, dtype=np.float32)
        zs = np.linspace(-hd, hd, seg + 1, dtype=np.float32)

        grid = np.zeros((seg + 1, seg + 1, 3), dtype=np.float32)
        for iz, z in enumerate(zs):
            nz = float(z) / hd
            for ix, x in enumerate(xs):
                nx = float(x) / hw
                dist2 = nx * nx + nz * nz
                falloff = max(0.0, 1.0 - dist2)
                ridge = 0.82 + 0.36 * float(rng.random()) if falloff > 0.05 else 1.0
                y = float(height) * (falloff ** 1.35) * ridge
                grid[iz, ix] = (x, y, z)

        mb = MeshBuilder()
        for iz in range(seg):
            for ix in range(seg):
                p00 = grid[iz, ix]
                p10 = grid[iz, ix + 1]
                p11 = grid[iz + 1, ix + 1]
                p01 = grid[iz + 1, ix]
                for tri in ((p00, p01, p11), (p00, p11, p10)):
                    pts = [
                        (float(p[0]), float(p[1]), float(p[2]))
                        for p in tri
                    ]
                    uvs = [
                        ((p[0] + hw) * uv_scale, (p[2] + hd) * uv_scale)
                        for p in pts
                    ]
                    mb.add_triangle(pts, uvs=uvs)
        return mb.build()

    mesh = BaseModelFactory.get_or_create_mesh(cache_key, _build)
    return BaseModelFactory.from_single_mesh(
        mesh,
        name=name,
        texture=texture,
        color=color,
        auto_bounds=auto_bounds,
    )
