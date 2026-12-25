from __future__ import annotations

from graphic_kit.g3d.factories.base_model_factory import BaseModelFactory, RGBA
from graphic_kit.g3d.factories.mesh_utils import build_cone_mesh
from graphic_kit.g3d.m3d.model import Model
from graphic_kit.textures.texture import Texture


def build_bush(
    radius: float = 0.75,
    height: float = 0.9,
    *,
    segments: int = 8,
    uv_scale: float = 0.5,
    texture: Texture | None = None,
    color: RGBA = (0.24, 0.54, 0.25, 1.0),
    name: str = 'bush',
    auto_bounds: bool = True,
) -> Model:
    """
    Generate a procedural low-poly 3D shrub/bush anchored at Y = 0.

    Geometry Structure:
    -------------------
    Constructed from two stacked frustum cones (`bush_lower` expanding outward
    from 70% to 100% radius up to 45% height, and `bush_upper` tapering to a
    rounded apex). Both sub-meshes are cached in `BaseModelFactory` by their
    dimensions so repeated shrubs share GPU vertex buffers.
    """
    mid_y = height * 0.45
    k1 = f'foliage_bush_low_{radius}_{height}_{segments}_{uv_scale}'
    k2 = f'foliage_bush_top_{radius}_{height}_{segments}_{uv_scale}'

    # Нижняя расширяющаяся часть куста + верхняя сужающаяся шапка
    parts = [
        BaseModelFactory.make_part(
            BaseModelFactory.get_or_create_mesh(
                k1,
                lambda: build_cone_mesh(radius * 0.7, radius, 0.0, mid_y, segments=segments, uv_scale=uv_scale),
            ),
            name='bush_lower',
            texture=texture,
            color=color,
        ),
        BaseModelFactory.make_part(
            BaseModelFactory.get_or_create_mesh(
                k2,
                lambda: build_cone_mesh(radius, 0.04, mid_y, height, segments=segments, uv_scale=uv_scale),
            ),
            name='bush_upper',
            texture=texture,
            color=color,
        ),
    ]
    return BaseModelFactory.make_model(parts, name=name, auto_bounds=auto_bounds)
