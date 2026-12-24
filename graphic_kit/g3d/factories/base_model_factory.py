from __future__ import annotations

from typing import Callable

import numpy as np

from graphic_kit.g3d.factories.mesh_utils import build_box_mesh
from graphic_kit.g3d.m3d.mesh import Mesh, VertexFormat
from graphic_kit.g3d.m3d.model import Model, ModelPart
from graphic_kit.textures.texture import Texture

AABB3D = tuple[float, float, float, float, float, float]
RGBA = tuple[float, float, float, float]
MeshGetter = Callable[[str, Callable[[], Mesh]], Mesh]


class BaseModelFactory:
    """
    Base class for procedural 2D/3D model factories.
    Provides shared mesh caching, `Model`/`ModelPart` assembly, bounds computation,
    and core geometric primitives.
    """

    _mesh_cache: dict[str, Mesh] = {}

    @classmethod
    def clear_cache(cls) -> None:
        cls._mesh_cache.clear()

    @classmethod
    def get_or_create_mesh(cls, key: str, builder: Callable[[], Mesh]) -> Mesh:
        mesh = cls._mesh_cache.get(key)
        if mesh is None:
            mesh = builder()
            cls._mesh_cache[key] = mesh
        return mesh

    @classmethod
    def make_part(
        cls,
        mesh: Mesh,
        *,
        name: str = 'default',
        texture: Texture | None = None,
        texture_name: str | None = None,
        shader: object | None = None,
        color: RGBA = (1.0, 1.0, 1.0, 1.0),
        draw_mode: str = 'triangles',
        double_sided: bool = False,
    ) -> ModelPart:
        return ModelPart(
            name=name,
            mesh=mesh,
            texture=texture,
            texture_name=texture_name,
            shader=shader,
            color=color,
            draw_mode=draw_mode,
            double_sided=double_sided,
        )

    @classmethod
    def make_model(
        cls,
        parts: list[ModelPart],
        *,
        name: str = 'Model',
        auto_bounds: bool = True,
    ) -> Model:
        model = Model(name=name, parts=parts)
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
            model.compute_culling_radius()
        return model

    @classmethod
    def from_single_mesh(
        cls,
        mesh: Mesh,
        *,
        name: str = 'Model',
        texture: Texture | None = None,
        texture_name: str | None = None,
        shader: object | None = None,
        color: RGBA = (1.0, 1.0, 1.0, 1.0),
        draw_mode: str = 'triangles',
        double_sided: bool = False,
        auto_bounds: bool = True,
    ) -> Model:
        part = cls.make_part(
            mesh,
            name=name,
            texture=texture,
            texture_name=texture_name,
            shader=shader,
            color=color,
            draw_mode=draw_mode,
            double_sided=double_sided,
        )
        return cls.make_model([part], name=name, auto_bounds=auto_bounds)

    # ------------------------------------------------------------------ #
    #  Core 2D & 3D Primitives
    # ------------------------------------------------------------------ #

    @classmethod
    def rectangle(
        cls,
        width: float = 1.0,
        height: float = 1.0,
        *,
        uv_rect: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
        fill_mode: bool = True,
        texture: Texture | None = None,
        texture_name: str | None = None,
        color: RGBA = (1.0, 1.0, 1.0, 1.0),
        name: str = 'rectangle',
        auto_bounds: bool = True,
    ) -> Model:
        u0, v0, u1, v1 = uv_rect
        cache_key = f'2d_rect_{width}_{height}_{fill_mode}_{u0}_{v0}_{u1}_{v1}'

        def _build() -> Mesh:
            hw, hh = width * 0.5, height * 0.5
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

        mesh = cls.get_or_create_mesh(cache_key, _build)
        return cls.from_single_mesh(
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
        fill_mode: bool = True,
        texture: Texture | None = None,
        texture_name: str | None = None,
        color: RGBA = (1.0, 1.0, 1.0, 1.0),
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

        mesh = cls.get_or_create_mesh(cache_key, _build)
        model = cls.from_single_mesh(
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
        shader: object | None = None,
        color: RGBA = (1.0, 1.0, 1.0, 1.0),
        double_sided: bool = False,
        name: str = 'box',
        auto_bounds: bool = True,
    ) -> Model:
        cache_key = f'3d_box_{width}_{height}_{depth}_{pivot}_{uv_scale}'
        mesh = cls.get_or_create_mesh(
            cache_key,
            lambda: build_box_mesh(width, height, depth, pivot=pivot, uv_scale=uv_scale),
        )
        return cls.from_single_mesh(
            mesh,
            name=name,
            texture=texture,
            texture_name=texture_name,
            shader=shader,
            color=color,
            double_sided=double_sided,
            auto_bounds=auto_bounds,
        )

    @classmethod
    def build_entry(
        cls,
        entry: dict,
        *,
        texture: Texture | None = None,
        color: RGBA = (1.0, 1.0, 1.0, 1.0),
        **kwargs,
    ) -> tuple[Model | None, list[AABB3D]]:
        raise NotImplementedError
