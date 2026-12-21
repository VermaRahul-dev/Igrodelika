from __future__ import annotations

from typing import Callable

import numpy as np

from graphic_kit.g3d.factories.architecture_factory import ArchitectureFactory
from graphic_kit.g3d.m3d.mesh import Mesh, VertexFormat
from graphic_kit.g3d.m3d.model import Model, ModelPart
from graphic_kit.textures.texture import Texture
from .architecture_factory import ArchitectureFactory
from .foliage_factory import FoliageFactory
from .terrain_factory import TerrainFactory
from .tree_factory import TreeFactory
from .sky_factory import SkyFactory

class ModelFactory:
    """
    Facade factory for 2D and 3D procedural `Model` templates with shared `Mesh` caching.
    Delegates domain-specific construction to `ArchitectureFactory`.
    """
    _TERRAIN_KINDS = frozenset({'road', 'water', 'rock', 'boulder', 'mountain', 'cliff', 'hill'})
    _FOLIAGE_KINDS = frozenset({'tree', 'bush', 'grass'})
    _TREE_KINDS = frozenset({'atlas_tree', 'sprite_tree', 'textured_tree'})
    _SKY_KINDS = frozenset({'sky_dome', 'ground_disk', 'sky_horizon', 'horizon'})

    _mesh_cache: dict[str, Mesh] = {}

    @classmethod
    def clear_cache(cls) -> None:
        cls._mesh_cache.clear()

    @classmethod
    def _get_or_create_mesh(cls, key: str, builder: Callable[[], Mesh]) -> Mesh:
        mesh = cls._mesh_cache.get(key)
        if mesh is None:
            mesh = builder()
            cls._mesh_cache[key] = mesh
        return mesh

    # ------------------------------------------------------------------ #
    #  2D Primitives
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
        return Model.from_mesh(
            mesh,
            name=name,
            texture=texture,
            texture_name=texture_name,
            color=color,
            draw_mode='triangles' if fill_mode else 'line_loop',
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
        model = Model.from_mesh(
            mesh,
            name=name,
            texture=texture,
            texture_name=texture_name,
            color=color,
            draw_mode='triangles' if fill_mode else 'line_loop',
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
    #  3D Core Primitives
    # ------------------------------------------------------------------ #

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
        cache_key = f'3d_box_{width}_{height}_{depth}_{pivot}_{uv_scale}'

        def _build() -> Mesh:
            hx = width * 0.5
            hz = depth * 0.5
            y0, y1 = (0.0, height) if pivot == 'bottom' else (-height * 0.5, height * 0.5)
            uw, vh, ud = width * uv_scale, height * uv_scale, depth * uv_scale

            faces = [
                ([(-hx, y0,  hz), ( hx, y0,  hz), ( hx, y1,  hz), (-hx, y1,  hz)], ( 0.0,  0.0,  1.0), uw, vh),
                ([( hx, y0, -hz), (-hx, y0, -hz), (-hx, y1, -hz), ( hx, y1, -hz)], ( 0.0,  0.0, -1.0), uw, vh),
                ([(-hx, y0, -hz), (-hx, y0,  hz), (-hx, y1,  hz), (-hx, y1, -hz)], (-1.0,  0.0,  0.0), ud, vh),
                ([( hx, y0,  hz), ( hx, y0, -hz), ( hx, y1, -hz), ( hx, y1,  hz)], ( 1.0,  0.0,  0.0), ud, vh),
                ([(-hx, y1,  hz), ( hx, y1,  hz), ( hx, y1, -hz), (-hx, y1, -hz)], ( 0.0,  1.0,  0.0), uw, ud),
                ([(-hx, y0, -hz), ( hx, y0, -hz), ( hx, y0,  hz), (-hx, y0,  hz)], ( 0.0, -1.0,  0.0), uw, ud),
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

    # ------------------------------------------------------------------ #
    #  Architecture Facade -> ArchitectureFactory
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
        return ArchitectureFactory.plane(
            cls._get_or_create_mesh,
            width,
            height,
            axis=axis,
            uv_scale=uv_scale,
            texture=texture,
            texture_name=texture_name,
            color=color,
            double_sided=double_sided,
            name=name,
            auto_bounds=auto_bounds,
        )

    @classmethod
    def wall_with_door(
        cls,
        width: float = 8.0,
        height: float = 3.0,
        door_width: float = 2.4,
        door_height: float = 2.2,
        *,
        door_offset_x: float = 0.0,
        uv_scale: float = 0.5,
        texture: Texture | None = None,
        texture_name: str | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        double_sided: bool = True,
        name: str = 'wall_with_door',
        auto_bounds: bool = True,
    ) -> Model:
        return ArchitectureFactory.wall_with_door(
            cls._get_or_create_mesh,
            width,
            height,
            door_width,
            door_height,
            door_offset_x=door_offset_x,
            uv_scale=uv_scale,
            texture=texture,
            texture_name=texture_name,
            color=color,
            double_sided=double_sided,
            name=name,
            auto_bounds=auto_bounds,
        )

    @classmethod
    def wall_with_window(
        cls,
        width: float = 8.0,
        height: float = 3.0,
        window_width: float = 2.0,
        window_height: float = 1.2,
        *,
        sill_height: float = 0.9,
        window_offset_x: float = 0.0,
        uv_scale: float = 0.5,
        texture: Texture | None = None,
        texture_name: str | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        double_sided: bool = True,
        name: str = 'wall_with_window',
        auto_bounds: bool = True,
    ) -> Model:
        return ArchitectureFactory.wall_with_window(
            cls._get_or_create_mesh,
            width,
            height,
            window_width,
            window_height,
            sill_height=sill_height,
            window_offset_x=window_offset_x,
            uv_scale=uv_scale,
            texture=texture,
            texture_name=texture_name,
            color=color,
            double_sided=double_sided,
            name=name,
            auto_bounds=auto_bounds,
        )

    @classmethod
    def door(
        cls,
        width: float = 1.0,
        height: float = 2.1,
        thickness: float = 0.08,
        *,
        uv_scale: float = 0.5,
        texture: Texture | None = None,
        texture_name: str | None = None,
        color: tuple[float, float, float, float] = (0.55, 0.35, 0.18, 1.0),
        name: str = 'door',
        auto_bounds: bool = True,
    ) -> Model:
        return cls.box(
            width,
            height,
            thickness,
            pivot='bottom',
            uv_scale=uv_scale,
            texture=texture,
            texture_name=texture_name,
            color=color,
            name=name,
            auto_bounds=auto_bounds,
        )

    @classmethod
    def stairs(
        cls,
        width: float = 2.0,
        height: float = 1.5,
        depth: float = 3.0,
        steps: int = 8,
        *,
        uv_scale: float = 0.5,
        texture: Texture | None = None,
        texture_name: str | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        double_sided: bool = False,
        name: str = 'stairs',
        auto_bounds: bool = True,
    ) -> Model:
        return ArchitectureFactory.stairs(
            cls._get_or_create_mesh,
            width,
            height,
            depth,
            steps,
            uv_scale=uv_scale,
            texture=texture,
            texture_name=texture_name,
            color=color,
            double_sided=double_sided,
            name=name,
            auto_bounds=auto_bounds,
        )



    @classmethod
    def build_geometry(
        cls,
        entry: dict,
        *,
        texture: Texture | None = None,
        bark_texture: Texture | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
    ) -> tuple[Model | None, list[tuple[float, float, float, float, float, float]]]:
        """
        Dispatch a declarative geometry specification to the appropriate domain factory.

        Args:
            entry: Geometry specification dictionary from a world manifest (must include `'type'`
                such as `'box'`, `'wall'`, `'floor'`, `'stairs'`, `'road'`, `'water'`, `'rock'`,
                `'mountain'`, `'tree'`, `'bush'`, `'grass'`, or `'atlas_tree'`, plus dimension
                and UV parameters).
            texture: Optional primary `Texture` (or atlas sub-region) applied to the generated
                surface, walls, road, water, foliage, or tree crown.
            bark_texture: Optional secondary `Texture` (or atlas sub-region) applied specifically
                to the 3D trunk of textured/atlas trees (`TreeFactory`).
            color: Base RGBA tint `(r, g, b, a)` in `[0.0, 1.0]` applied to the model parts when
                not overridden by domain-specific defaults.

        Returns:
            A 2-tuple `(model, local_boxes)` where `model` is the constructed `Model` (or `None`
            if the geometry type is unrecognized) and `local_boxes` is a list of local-space AABB
            tuples `(x_min, y_min, z_min, x_max, y_max, z_max)` for static collision generation.
        """
        kind = str(entry.get('type', 'wall')).strip().lower()

        if kind == 'box':
            raw_size = entry.get('size')
            if isinstance(raw_size, (list, tuple)) and len(raw_size) >= 3:
                w, h, d = float(raw_size[0]), float(raw_size[1]), float(raw_size[2])
            else:
                w = float(entry.get('width', 1.0))
                h = float(entry.get('height', 1.0))
                d = float(entry.get('depth', 1.0))
            pivot = str(entry.get('pivot', 'center'))
            uv_scale = float(entry.get('uv_scale', 0.5))
            solid = bool(entry.get('solid', True))
            model = cls.box(w, h, d, pivot=pivot, uv_scale=uv_scale, texture=texture, color=color)
            y0, y1 = (0.0, h) if pivot == 'bottom' else (-h * 0.5, h * 0.5)
            boxes = [(-w * 0.5, y0, -d * 0.5, w * 0.5, y1, d * 0.5)] if solid else []
            return model, boxes

        if kind in cls._TREE_KINDS:
            return TreeFactory.build_entry(
                cls._get_or_create_mesh,
                entry,
                texture=texture,
                bark_texture=bark_texture,
                color=color,
            )

        if kind in cls._TERRAIN_KINDS:
            return TerrainFactory.build_entry(cls._get_or_create_mesh, entry, texture=texture, color=color)

        if kind in cls._FOLIAGE_KINDS:
            return FoliageFactory.build_entry(cls._get_or_create_mesh, entry, texture=texture, color=color)

        if kind in cls._SKY_KINDS:
            return SkyFactory.build_entry(
                cls._get_or_create_mesh,
                entry,
                texture=texture,
                ground_texture=bark_texture,
                color=color,
            )
        
        return ArchitectureFactory.build_entry(cls._get_or_create_mesh, entry, texture=texture, color=color)