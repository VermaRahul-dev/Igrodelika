from __future__ import annotations

import numpy as np

from graphic_kit.g3d.m3d.mesh import Mesh, VertexFormat
from graphic_kit.g3d.m3d.model import Model, ModelPart
from graphic_kit.textures.texture import Texture


class ModelFactory:
    """
    Factory for standard 2D and 3D `Model` templates with internal `Mesh` caching.
    Reuses identical geometry buffers across models that differ only in texture or color.
    """

    _mesh_cache: dict[str, Mesh] = {}

    @classmethod
    def clear_cache(cls) -> None:
        """Clear cached procedural meshes."""
        cls._mesh_cache.clear()

    @classmethod
    def _get_or_create_mesh(cls, key: str, builder) -> Mesh:
        mesh = cls._mesh_cache.get(key)
        if mesh is None:
            mesh = builder()
            cls._mesh_cache[key] = mesh
        return mesh

    # ------------------------------------------------------------------ #
    #  2D Primitives (centered at (0, 0))
    # ------------------------------------------------------------------ #

    @classmethod
    def sprite(
        cls,
        width: float = 1.0,
        height: float = 1.0,
        *,
        texture: Texture | None = None,
        texture_name: str | None = None,
        uv_rect: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        fill_mode: bool = True,
        name: str = 'sprite',
        auto_bounds: bool = True,
    ) -> Model:
        """Create a 2D quad/sprite model centered at (0, 0) with optional UV sub-rect."""
        u0, v0, u1, v1 = uv_rect
        cache_key = f'2d_sprite_{width}_{height}_{fill_mode}_{u0}_{v0}_{u1}_{v1}'

        def _build() -> Mesh:
            hw = width * 0.5
            hh = height * 0.5
            vertices = np.array([
                -hw, -hh, u0, v0,
                 hw, -hh, u1, v0,
                 hw,  hh, u1, v1,
                -hw,  hh, u0, v1,
            ], dtype=np.float32)
            indices = (
                np.array([0, 1, 2, 2, 3, 0], dtype=np.uint16)
                if fill_mode
                else np.array([0, 1, 2, 3], dtype=np.uint16)
            )
            return Mesh(vertices=vertices, indices=indices, format=VertexFormat.POS2_UV)

        mesh = cls._get_or_create_mesh(cache_key, _build)
        draw_mode = 'triangles' if fill_mode else 'line_loop'
        return Model.from_mesh(
            mesh,
            name=name,
            texture=texture,
            texture_name=texture_name,
            color=color,
            draw_mode=draw_mode,
            auto_bounds=auto_bounds,
        )

    @classmethod
    def circle(
        cls,
        radius: float = 0.5,
        segments: int = 24,
        *,
        texture: Texture | None = None,
        texture_name: str | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        fill_mode: bool = True,
        name: str = 'circle',
        auto_bounds: bool = True,
    ) -> Model:
        """Create a 2D circle model centered at (0, 0) with 'circle' bounding volume."""
        cache_key = f'2d_circle_{radius}_{segments}_{fill_mode}'

        def _build() -> Mesh:
            angles = np.linspace(0.0, 2.0 * np.pi, segments, endpoint=False, dtype=np.float32)
            xs = np.cos(angles) * radius
            ys = np.sin(angles) * radius
            us = 0.5 + 0.5 * np.cos(angles)
            vs = 0.5 + 0.5 * np.sin(angles)

            if fill_mode:
                verts = [[0.0, 0.0, 0.5, 0.5]]
                for i in range(segments):
                    verts.append([float(xs[i]), float(ys[i]), float(us[i]), float(vs[i])])
                idx_list = []
                for i in range(segments):
                    nxt = (i + 1) % segments
                    idx_list.extend([0, i + 1, nxt + 1])
                vertices = np.array(verts, dtype=np.float32).ravel()
                indices = np.array(idx_list, dtype=np.uint16)
            else:
                verts = [[float(xs[i]), float(ys[i]), float(us[i]), float(vs[i])] for i in range(segments)]
                vertices = np.array(verts, dtype=np.float32).ravel()
                indices = np.arange(segments, dtype=np.uint16)

            return Mesh(vertices=vertices, indices=indices, format=VertexFormat.POS2_UV)

        mesh = cls._get_or_create_mesh(cache_key, _build)
        draw_mode = 'triangles' if fill_mode else 'line_loop'
        model = Model.from_mesh(
            mesh,
            name=name,
            texture=texture,
            texture_name=texture_name,
            color=color,
            draw_mode=draw_mode,
            auto_bounds=False,
        )
        if auto_bounds:
            model.bounding_type = 'circle'
            model.bounding = (0.0, 0.0, float(radius))
            if model.primary_part is not None:
                model.primary_part.bounding_type = 'circle'
                model.primary_part.bounding = (0.0, 0.0, float(radius))
        return model


    # ------------------------------------------------------------------ #
    #  3D Primitives (centered at (0, 0, 0) unless pivot='bottom')
    # ------------------------------------------------------------------ #

    @classmethod
    def plane(
        cls,
        width: float = 1.0,
        height: float = 1.0,
        *,
        axis: str = 'xz',
        uv_scale: float = 0.5,
        texture: Texture | None = None,
        texture_name: str | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        double_sided: bool = True,
        name: str = 'plane',
        auto_bounds: bool = True,
    ) -> Model:
        """
        Create a 3D plane centered at (0, 0, 0) for floors ('xz'),
        front/back walls ('xy'), or side walls ('zy') with automatic UV tiling.
        """
        axis_norm = axis.lower()
        cache_key = f'3d_plane_{axis_norm}_{width}_{height}_{uv_scale}'

        def _build() -> Mesh:
            hw = width * 0.5
            hh = height * 0.5
            u_max = width * uv_scale
            v_max = height * uv_scale

            if axis_norm == 'xz':
                pts = [(-hw, 0.0, -hh), (hw, 0.0, -hh), (hw, 0.0, hh), (-hw, 0.0, hh)]
                n = (0.0, 1.0, 0.0)
            elif axis_norm == 'xy':
                pts = [(-hw, -hh, 0.0), (hw, -hh, 0.0), (hw, hh, 0.0), (-hw, hh, 0.0)]
                n = (0.0, 0.0, 1.0)
            elif axis_norm == 'zy':
                pts = [(0.0, -hh, -hw), (0.0, -hh, hw), (0.0, hh, hw), (0.0, hh, -hw)]
                n = (1.0, 0.0, 0.0)
            else:
                raise ValueError(f'Unsupported plane axis: {axis!r}. Use "xz", "xy", or "zy".')

            uvs = ((0.0, 0.0), (u_max, 0.0), (u_max, v_max), (0.0, v_max))
            verts: list[float] = []
            for p, (u, v) in zip(pts, uvs):
                verts.extend([p[0], p[1], p[2], n[0], n[1], n[2], u, v])

            return Mesh(
                vertices=np.array(verts, dtype=np.float32),
                indices=np.array([0, 1, 2, 2, 3, 0], dtype=np.uint16),
                format=VertexFormat.POS3_NORM_UV,
            )

        mesh = cls._get_or_create_mesh(cache_key, _build)
        part = ModelPart(
            name=name,
            mesh=mesh,
            texture=texture,
            texture_name=texture_name,
            color=color,
            draw_mode='triangles',
            double_sided=double_sided,
        )
        model = Model(name=name, parts=[part])
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
            model.compute_culling_radius()
        return model

    @classmethod
    def box(
        cls,
        width: float = 1.0,
        height: float = 1.0,
        depth: float = 1.0,
        *,
        pivot: str = 'center',
        uv_scale: float = 0.5,
        texture: Texture | None = None,
        texture_name: str | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        double_sided: bool = False,
        name: str = 'box',
        auto_bounds: bool = True,
    ) -> Model:
        """
        Create a 3D box with per-face normals and UV tiling.
        `pivot='center'` centers at (0, 0, 0); `pivot='bottom'` places base at Y=0.
        """
        cache_key = f'3d_box_{width}_{height}_{depth}_{pivot}_{uv_scale}'

        def _build() -> Mesh:
            hx = width * 0.5
            hz = depth * 0.5
            y0, y1 = (0.0, height) if pivot == 'bottom' else (-height * 0.5, height * 0.5)

            uw, vh, ud = width * uv_scale, height * uv_scale, depth * uv_scale
            faces = [
                # Front (+Z)
                ([( -hx, y0,  hz), ( hx, y0,  hz), ( hx, y1,  hz), (-hx, y1,  hz)], (0.0, 0.0, 1.0), uw, vh),
                # Back (-Z)
                ([(  hx, y0, -hz), (-hx, y0, -hz), (-hx, y1, -hz), ( hx, y1, -hz)], (0.0, 0.0, -1.0), uw, vh),
                # Left (-X)
                ([( -hx, y0, -hz), (-hx, y0,  hz), (-hx, y1,  hz), (-hx, y1, -hz)], (-1.0, 0.0, 0.0), ud, vh),
                # Right (+X)
                ([(  hx, y0,  hz), ( hx, y0, -hz), ( hx, y1, -hz), ( hx, y1,  hz)], (1.0, 0.0, 0.0), ud, vh),
                # Top (+Y)
                ([( -hx, y1,  hz), ( hx, y1,  hz), ( hx, y1, -hz), (-hx, y1, -hz)], (0.0, 1.0, 0.0), uw, ud),
                # Bottom (-Y)
                ([( -hx, y0, -hz), ( hx, y0, -hz), ( hx, y0,  hz), (-hx, y0,  hz)], (0.0, -1.0, 0.0), uw, ud),
            ]

            verts: list[float] = []
            idxs: list[int] = []
            base = 0
            for pts, n, u_max, v_max in faces:
                uvs = ((0.0, 0.0), (u_max, 0.0), (u_max, v_max), (0.0, v_max))
                for p, (u, v) in zip(pts, uvs):
                    verts.extend([p[0], p[1], p[2], n[0], n[1], n[2], u, v])
                idxs.extend([base, base + 1, base + 2, base + 2, base + 3, base])
                base += 4

            return Mesh(
                vertices=np.array(verts, dtype=np.float32),
                indices=np.array(idxs, dtype=np.uint16),
                format=VertexFormat.POS3_NORM_UV,
            )

        mesh = cls._get_or_create_mesh(cache_key, _build)
        part = ModelPart(
            name=name,
            mesh=mesh,
            texture=texture,
            texture_name=texture_name,
            color=color,
            draw_mode='triangles',
            double_sided=double_sided,
        )
        model = Model(name=name, parts=[part])
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
            model.compute_culling_radius()
        return model

    @classmethod
    def wall_with_door(
        cls,
        width: float = 8.0,
        height: float = 3.0,
        door_width: float = 2.4,
        door_height: float = 2.2,
        *,
        uv_scale: float = 0.5,
        texture: Texture | None = None,
        texture_name: str | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        double_sided: bool = True,
        name: str = 'wall_with_door',
        auto_bounds: bool = True,
    ) -> Model:
        """
        Create a 3D wall in the XY plane centered at (0, 0, 0) with a doorway cutout.
        Each pillar/lintel is a separate `ModelPart` so collisions pass through the doorway.
        """
        hw = width * 0.5
        hh = height * 0.5
        hdw = door_width * 0.5
        door_top_y = -hh + door_height

        segments = [
            ('left_pillar', -hw, -hh, -hdw, hh),
            ('right_pillar', hdw, -hh, hw, hh),
            ('lintel', -hdw, door_top_y, hdw, hh),
        ]

        parts: list[ModelPart] = []
        for seg_name, x0, y0, x1, y1 in segments:
            if x1 <= x0 or y1 <= y0:
                continue
            cache_key = f'3d_wall_seg_{x0}_{y0}_{x1}_{y1}_{uv_scale}'

            def _build_seg(ax0=x0, ay0=y0, ax1=x1, ay1=y1) -> Mesh:
                u0, u1 = (ax0 + hw) * uv_scale, (ax1 + hw) * uv_scale
                v0, v1 = (ay0 + hh) * uv_scale, (ay1 + hh) * uv_scale
                pts = [(ax0, ay0, 0.0), (ax1, ay0, 0.0), (ax1, ay1, 0.0), (ax0, ay1, 0.0)]
                uvs = ((u0, v0), (u1, v0), (u1, v1), (u0, v1))
                verts: list[float] = []
                for p, (u, v) in zip(pts, uvs):
                    verts.extend([p[0], p[1], p[2], 0.0, 0.0, 1.0, u, v])
                return Mesh(
                    vertices=np.array(verts, dtype=np.float32),
                    indices=np.array([0, 1, 2, 2, 3, 0], dtype=np.uint16),
                    format=VertexFormat.POS3_NORM_UV,
                )

            mesh = cls._get_or_create_mesh(cache_key, _build_seg)
            parts.append(
                ModelPart(
                    name=seg_name,
                    mesh=mesh,
                    texture=texture,
                    texture_name=texture_name,
                    color=color,
                    draw_mode='triangles',
                    double_sided=double_sided,
                )
            )

        model = Model(name=name, parts=parts)
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
            model.compute_culling_radius()
        return model
