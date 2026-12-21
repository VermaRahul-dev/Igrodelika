from __future__ import annotations

from typing import Callable

import numpy as np

from graphic_kit.g3d.m3d.mesh import Mesh, VertexFormat
from graphic_kit.g3d.m3d.model import Model, ModelPart
from graphic_kit.textures.texture import Texture


class TerrainFactory:
    """Procedural 3D builder for outdoor terrain, roads, rocks, mountains, and water surfaces."""

    @classmethod
    def road(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
        width: float = 6.0,
        length: float = 20.0,
        *,
        curb_width: float = 0.3,
        curb_height: float = 0.12,
        uv_scale: float = 0.25,
        texture: Texture | None = None,
        curb_texture: Texture | None = None,
        color: tuple[float, float, float, float] = (0.28, 0.29, 0.31, 1.0),
        curb_color: tuple[float, float, float, float] = (0.68, 0.68, 0.70, 1.0),
        name: str = 'road',
        auto_bounds: bool = True,
    ) -> Model:
        """Create a 3D road segment along Z centered at (0, 0, 0) with optional raised side curbs."""
        hw = width * 0.5
        hl = length * 0.5
        road_key = f'terrain_road_{width}_{length}_{uv_scale}'

        def _build_road() -> Mesh:
            u_max = width * uv_scale
            v_max = length * uv_scale
            verts = [
                -hw, 0.01, -hl, 0.0, 1.0, 0.0, 0.0, 0.0,
                 hw, 0.01, -hl, 0.0, 1.0, 0.0, u_max, 0.0,
                 hw, 0.01,  hl, 0.0, 1.0, 0.0, u_max, v_max,
                -hw, 0.01,  hl, 0.0, 1.0, 0.0, 0.0, v_max,
            ]
            return Mesh(
                vertices=np.array(verts, dtype=np.float32),
                indices=np.array([0, 1, 2, 2, 3, 0], dtype=np.uint16),
                format=VertexFormat.POS3_NORM_UV,
            )

        parts: list[ModelPart] = [
            ModelPart(
                name='asphalt',
                mesh=get_mesh(road_key, _build_road),
                texture=texture,
                color=color,
                draw_mode='triangles',
                double_sided=True,
            )
        ]

        if curb_width > 0.0 and curb_height > 0.0:
            curb_key = f'terrain_curb_{width}_{curb_width}_{curb_height}_{length}_{uv_scale}'

            def _build_curbs() -> Mesh:
                hc = curb_width * 0.5
                y0, y1 = 0.0, curb_height
                uc, vh, vl = curb_width * uv_scale, curb_height * uv_scale, length * uv_scale
                verts: list[float] = []
                idxs: list[int] = []
                base = 0
                for sign in (-1.0, 1.0):
                    cx = sign * (hw + hc)
                    x0, x1 = cx - hc, cx + hc
                    faces = [
                        ([(x0, y1,  hl), (x1, y1,  hl), (x1, y1, -hl), (x0, y1, -hl)], ( 0.0, 1.0,  0.0), uc, vl),
                        ([(x0, y0, -hl), (x0, y0,  hl), (x0, y1,  hl), (x0, y1, -hl)], (-1.0, 0.0,  0.0), vl, vh),
                        ([(x1, y0,  hl), (x1, y0, -hl), (x1, y1, -hl), (x1, y1,  hl)], ( 1.0, 0.0,  0.0), vl, vh),
                        ([(x0, y0,  hl), (x1, y0,  hl), (x1, y1,  hl), (x0, y1,  hl)], ( 0.0, 0.0,  1.0), uc, vh),
                        ([(x1, y0, -hl), (x0, y0, -hl), (x0, y1, -hl), (x1, y1, -hl)], ( 0.0, 0.0, -1.0), uc, vh),
                    ]
                    for pts, n, u_m, v_m in faces:
                        uvs = ((0.0, 0.0), (u_m, 0.0), (u_m, v_m), (0.0, v_m))
                        for p, (u, v) in zip(pts, uvs):
                            verts.extend([p[0], p[1], p[2], n[0], n[1], n[2], u, v])
                        idxs.extend([base, base + 1, base + 2, base + 2, base + 3, base])
                        base += 4
                return Mesh(
                    vertices=np.array(verts, dtype=np.float32),
                    indices=np.array(idxs, dtype=np.uint16),
                    format=VertexFormat.POS3_NORM_UV,
                )

            parts.append(
                ModelPart(
                    name='curbs',
                    mesh=get_mesh(curb_key, _build_curbs),
                    texture=curb_texture or texture,
                    color=curb_color,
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
    def water(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
        width: float = 4.0,
        depth: float = 4.0,
        *,
        uv_scale: float = 0.5,
        texture: Texture | None = None,
        color: tuple[float, float, float, float] = (0.18, 0.52, 0.78, 0.85),
        name: str = 'water',
        auto_bounds: bool = True,
    ) -> Model:
        """Create a horizontal water surface quad centered at (0, 0, 0)."""
        cache_key = f'terrain_water_{width}_{depth}_{uv_scale}'

        def _build() -> Mesh:
            hw, hd = width * 0.5, depth * 0.5
            u_m, v_m = width * uv_scale, depth * uv_scale
            verts = [
                -hw, 0.0, -hd, 0.0, 1.0, 0.0, 0.0, 0.0,
                 hw, 0.0, -hd, 0.0, 1.0, 0.0, u_m, 0.0,
                 hw, 0.0,  hd, 0.0, 1.0, 0.0, u_m, v_m,
                -hw, 0.0,  hd, 0.0, 1.0, 0.0, 0.0, v_m,
            ]
            return Mesh(
                vertices=np.array(verts, dtype=np.float32),
                indices=np.array([0, 1, 2, 2, 3, 0], dtype=np.uint16),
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
    def rock(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
        radius: float = 0.8,
        *,
        subdivisions: int = 2,
        roughness: float = 0.25,
        seed: int = 42,
        uv_scale: float = 0.5,
        texture: Texture | None = None,
        color: tuple[float, float, float, float] = (0.48, 0.47, 0.45, 1.0),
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

            verts: list[float] = []
            idxs: list[int] = []
            base = 0
            for a, b, c in faces:
                p0, p1, p2 = pts[a], pts[b], pts[c]
                n = np.cross(p1 - p0, p2 - p0)
                n_len = float(np.linalg.norm(n))
                n = n / n_len if n_len > 1e-8 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
                for p in (p0, p1, p2):
                    u = (float(p[0]) + radius) * uv_scale
                    v = (float(p[2]) + radius) * uv_scale
                    verts.extend([float(p[0]), float(p[1]), float(p[2]), float(n[0]), float(n[1]), float(n[2]), u, v])
                idxs.extend([base, base + 1, base + 2])
                base += 3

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
        )
        model = Model(name=name, parts=[part])
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
            model.compute_culling_radius()
        return model

    @classmethod
    def mountain(
        cls,
        get_mesh: Callable[[str, Callable[[], Mesh]], Mesh],
        width: float = 16.0,
        height: float = 8.0,
        depth: float = 16.0,
        *,
        segments: int = 12,
        seed: int = 7,
        uv_scale: float = 0.15,
        texture: Texture | None = None,
        color: tuple[float, float, float, float] = (0.42, 0.44, 0.40, 1.0),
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

            verts: list[float] = []
            idxs: list[int] = []
            base = 0
            for iz in range(seg):
                for ix in range(seg):
                    p00 = grid[iz, ix]
                    p10 = grid[iz, ix + 1]
                    p11 = grid[iz + 1, ix + 1]
                    p01 = grid[iz + 1, ix]
                    for tri in ((p00, p01, p11), (p00, p11, p10)):
                        n = np.cross(tri[1] - tri[0], tri[2] - tri[0])
                        n_len = float(np.linalg.norm(n))
                        n = n / n_len if n_len > 1e-8 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
                        for p in tri:
                            verts.extend([
                                float(p[0]), float(p[1]), float(p[2]),
                                float(n[0]), float(n[1]), float(n[2]),
                                (float(p[0]) + hw) * uv_scale,
                                (float(p[2]) + hd) * uv_scale,
                            ])
                        idxs.extend([base, base + 1, base + 2])
                        base += 3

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
        """Build a procedural terrain/outdoor Model and its local AABB collider boxes."""
        kind = str(entry.get('type', 'rock')).strip().lower()
        uv_scale = float(entry.get('uv_scale', 0.25))
        solid = bool(entry.get('solid', kind in ('rock', 'boulder', 'mountain', 'cliff')))
        boxes: list[tuple[float, float, float, float, float, float]] = []

        if kind == 'road':
            w = float(entry.get('width', 6.0))
            length = float(entry.get('length', entry.get('depth', 20.0)))
            curb_w = float(entry.get('curb_width', 0.3))
            curb_h = float(entry.get('curb_height', 0.12))
            model = cls.road(get_mesh, w, length, curb_width=curb_w, curb_height=curb_h, uv_scale=uv_scale, texture=texture, color=color)
            return model, boxes

        if kind == 'water':
            w = float(entry.get('width', 4.0))
            d = float(entry.get('depth', 4.0))
            model = cls.water(get_mesh, w, d, uv_scale=uv_scale, texture=texture, color=color)
            if solid:
                boxes.append((-w * 0.5, -0.2, -d * 0.5, w * 0.5, 0.05, d * 0.5))
            return model, boxes

        if kind in ('rock', 'boulder'):
            r = float(entry.get('radius', 0.8))
            model = cls.rock(
                get_mesh, r,
                subdivisions=int(entry.get('subdivisions', 2)),
                roughness=float(entry.get('roughness', 0.25)),
                seed=int(entry.get('seed', 42)),
                uv_scale=uv_scale,
                texture=texture,
                color=color,
            )
            if solid:
                hr = r * 0.85
                boxes.append((-hr, -hr * 0.78, -hr, hr, hr * 0.78, hr))
            return model, boxes

        if kind in ('mountain', 'cliff', 'hill'):
            w = float(entry.get('width', 16.0))
            h = float(entry.get('height', 8.0))
            d = float(entry.get('depth', 16.0))
            model = cls.mountain(
                get_mesh, w, h, d,
                segments=int(entry.get('segments', 12)),
                seed=int(entry.get('seed', 7)),
                uv_scale=uv_scale,
                texture=texture,
                color=color,
            )
            if solid:
                boxes.append((-w * 0.35, 0.0, -d * 0.35, w * 0.35, h * 0.65, d * 0.35))
            return model, boxes

        return None, []
