from __future__ import annotations

from graphic_kit.g3d.factories.base_model_factory import BaseModelFactory, RGBA
from graphic_kit.g3d.factories.mesh_utils import build_cone_mesh
from graphic_kit.g3d.m3d.model import Model, ModelPart
from graphic_kit.textures.texture import Texture


def build_tree(
    height: float = 4.5,
    *,
    trunk_radius: float = 0.22,
    crown_radius: float = 1.4,
    style: str = 'deciduous',
    segments: int = 8,
    uv_scale: float = 0.5,
    trunk_texture: Texture | None = None,
    foliage_texture: Texture | None = None,
    trunk_color: RGBA = (0.38, 0.25, 0.14, 1.0),
    foliage_color: RGBA = (0.20, 0.48, 0.22, 1.0),
    name: str = 'tree',
    auto_bounds: bool = True,
) -> Model:
    """
    Generate a procedural low-poly 3D tree with its base anchored at Y = 0.

    Supported Styles:
    -----------------
    - ``'pine'``: Coniferous tree built from 3 overlapping conical foliage tiers
      tapering toward the top, with a shorter visible trunk.
    - ``'deciduous'`` (default): Broadleaf tree with a taller trunk and a two-part
      rounded crown (inverted frustum lower canopy + tapered upper canopy).

    Geometry Caching:
    -----------------
    All generated trunk and crown sub-meshes are cached in `BaseModelFactory` by
    their geometric dimensions so multiple trees of the same size share the same
    vertex/index buffers in memory.
    """
    st = style.strip().lower()
    trunk_h = height * (0.28 if st == 'pine' else 0.42)
    trunk_key = f'foliage_trunk_{trunk_radius}_{trunk_h}_{segments}_{uv_scale}'

    # Создаём ствол дерева от Y = 0 до trunk_h
    parts: list[ModelPart] = [
        BaseModelFactory.make_part(
            BaseModelFactory.get_or_create_mesh(
                trunk_key,
                lambda: build_cone_mesh(
                    trunk_radius, trunk_radius * 0.72, 0.0, trunk_h, segments=segments, uv_scale=uv_scale
                ),
            ),
            name='trunk',
            texture=trunk_texture,
            color=trunk_color,
        )
    ]

    if st == 'pine':
        # Хвойное дерево: 3 перекрывающихся конических яруса кроны
        tiers = 3
        crown_h = height - trunk_h * 0.75
        tier_h = crown_h / tiers
        for i in range(tiers):
            y0 = trunk_h * 0.75 + i * tier_h * 0.78
            y1 = y0 + tier_h * 1.25
            r_b = crown_radius * (1.0 - i * 0.24)
            key = f'foliage_pine_tier_{r_b:.3f}_{y0:.3f}_{y1:.3f}_{segments}_{uv_scale}'
            parts.append(
                BaseModelFactory.make_part(
                    BaseModelFactory.get_or_create_mesh(
                        key,
                        lambda rb=r_b, ay0=y0, ay1=y1: build_cone_mesh(
                            rb, 0.02, ay0, ay1, segments=segments, uv_scale=uv_scale
                        ),
                    ),
                    name=f'crown_{i}',
                    texture=foliage_texture,
                    color=foliage_color,
                )
            )
    else:
        # Лиственное дерево: нижняя расширяющаяся часть кроны + верхний купол
        mid_y = trunk_h + (height - trunk_h) * 0.45
        k1 = f'foliage_crown_low_{crown_radius}_{trunk_h:.3f}_{mid_y:.3f}_{segments}_{uv_scale}'
        k2 = f'foliage_crown_top_{crown_radius}_{mid_y:.3f}_{height:.3f}_{segments}_{uv_scale}'
        parts.append(
            BaseModelFactory.make_part(
                BaseModelFactory.get_or_create_mesh(
                    k1,
                    lambda: build_cone_mesh(
                        crown_radius * 0.65, crown_radius, trunk_h * 0.9, mid_y, segments=segments, uv_scale=uv_scale
                    ),
                ),
                name='crown_lower',
                texture=foliage_texture,
                color=foliage_color,
            )
        )
        parts.append(
            BaseModelFactory.make_part(
                BaseModelFactory.get_or_create_mesh(
                    k2,
                    lambda: build_cone_mesh(crown_radius, 0.05, mid_y, height, segments=segments, uv_scale=uv_scale),
                ),
                name='crown_upper',
                texture=foliage_texture,
                color=foliage_color,
            )
        )

    return BaseModelFactory.make_model(parts, name=name, auto_bounds=auto_bounds)
