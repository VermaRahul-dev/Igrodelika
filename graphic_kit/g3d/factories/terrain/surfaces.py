from __future__ import annotations

import math

import numpy as np

from graphic_kit.g3d.factories.base_model_factory import BaseModelFactory, RGBA
from graphic_kit.g3d.factories.mesh_utils import MeshBuilder
from graphic_kit.g3d.m3d.mesh import Mesh
from graphic_kit.g3d.m3d.model import Model, ModelPart
from graphic_kit.textures.texture import Texture


def build_road(
    width: float = 6.0,
    length: float = 20.0,
    *,
    curb_width: float = 0.3,
    curb_height: float = 0.12,
    uv_scale: float = 0.25,
    texture: Texture | None = None,
    curb_texture: Texture | None = None,
    color: RGBA = (0.28, 0.29, 0.31, 1.0),
    curb_color: RGBA = (0.68, 0.68, 0.70, 1.0),
    name: str = 'road',
    auto_bounds: bool = True,
) -> Model:
    """Create a 3D road segment along Z centered at (0, 0, 0) with optional raised side curbs."""
    hw = width * 0.5
    hl = length * 0.5
    road_key = f'terrain_road_{width}_{length}_{uv_scale}'

    def _build_road() -> Mesh:
        mb = MeshBuilder()
        # Небольшой подъём Y=0.01 защищает от z-fighting с базовым грунтом
        mb.add_quad(
            [(-hw, 0.01, -hl), (hw, 0.01, -hl), (hw, 0.01, hl), (-hw, 0.01, hl)],
            normal=(0.0, 1.0, 0.0),
            uv_max=(width * uv_scale, length * uv_scale),
        )
        return mb.build()

    parts: list[ModelPart] = [
        BaseModelFactory.make_part(
            BaseModelFactory.get_or_create_mesh(road_key, _build_road),
            name='asphalt',
            texture=texture,
            color=color,
            double_sided=True,
        )
    ]

    if curb_width > 0.0 and curb_height > 0.0:
        curb_key = f'terrain_curb_{width}_{curb_width}_{curb_height}_{length}_{uv_scale}'

        def _build_curbs() -> Mesh:
            hc = curb_width * 0.5
            y0, y1 = 0.0, curb_height
            uc, vh, vl = curb_width * uv_scale, curb_height * uv_scale, length * uv_scale
            mb = MeshBuilder()

            # Строим левый и правый бордюры вдоль полотна
            for sign in (-1.0, 1.0):
                cx = sign * (hw + hc)
                x0, x1 = cx - hc, cx + hc
                mb.add_quad([(x0, y1, hl), (x1, y1, hl), (x1, y1, -hl), (x0, y1, -hl)], normal=(0.0, 1.0, 0.0), uv_max=(uc, vl))
                mb.add_quad([(x0, y0, -hl), (x0, y0, hl), (x0, y1, hl), (x0, y1, -hl)], normal=(-1.0, 0.0, 0.0), uv_max=(vl, vh))
                mb.add_quad([(x1, y0, hl), (x1, y0, -hl), (x1, y1, -hl), (x1, y1, hl)], normal=(1.0, 0.0, 0.0), uv_max=(vl, vh))
                mb.add_quad([(x0, y0, hl), (x1, y0, hl), (x1, y1, hl), (x0, y1, hl)], normal=(0.0, 0.0, 1.0), uv_max=(uc, vh))
                mb.add_quad([(x1, y0, -hl), (x0, y0, -hl), (x0, y1, -hl), (x1, y1, -hl)], normal=(0.0, 0.0, -1.0), uv_max=(uc, vh))
            return mb.build()

        parts.append(
            BaseModelFactory.make_part(
                BaseModelFactory.get_or_create_mesh(curb_key, _build_curbs),
                name='curbs',
                texture=curb_texture or texture,
                color=curb_color,
            )
        )

    return BaseModelFactory.make_model(parts, name=name, auto_bounds=auto_bounds)


def build_water(
    width: float = 4.0,
    depth: float = 4.0,
    *,
    uv_scale: float = 0.5,
    texture: Texture | None = None,
    color: RGBA = (0.18, 0.52, 0.78, 0.85),
    name: str = 'water',
    auto_bounds: bool = True,
) -> Model:
    """Create a horizontal water surface quad centered at (0, 0, 0)."""
    cache_key = f'terrain_water_{width}_{depth}_{uv_scale}'

    def _build() -> Mesh:
        hw, hd = width * 0.5, depth * 0.5
        mb = MeshBuilder()
        mb.add_quad(
            [(-hw, 0.0, -hd), (hw, 0.0, -hd), (hw, 0.0, hd), (-hw, 0.0, hd)],
            normal=(0.0, 1.0, 0.0),
            uv_max=(width * uv_scale, depth * uv_scale),
        )
        return mb.build()

    mesh = BaseModelFactory.get_or_create_mesh(cache_key, _build)
    return BaseModelFactory.from_single_mesh(
        mesh,
        name=name,
        texture=texture,
        color=color,
        double_sided=True,
        auto_bounds=auto_bounds,
    )


def build_ground_disk(
    radius: float = 120.0,
    *,
    segments: int = 36,
    y: float = -0.01,  # Опускаем чуть ниже Y=0, чтобы не перекрывать пол в помещениях
    uv_scale: float = 0.05,
    texture: Texture | None = None,
    color: RGBA = (0.24, 0.42, 0.22, 1.0),
    name: str = 'ground_disk',
    auto_bounds: bool = False,
) -> Model:
    """Create a large horizontal ground disk centered at (0, y, 0) for outdoor scenes."""
    segs = max(12, int(segments))
    cache_key = f'terrain_ground_disk_{radius}_{segs}_{y}_{uv_scale}'

    def _build() -> Mesh:
        angles = np.linspace(0.0, 2.0 * math.pi, segs, endpoint=False, dtype=np.float32)
        mb = MeshBuilder()
        center_idx = mb.add_vertex((0.0, y, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0))

        ring_idxs: list[int] = []
        for ang in angles:
            x = float(math.cos(float(ang))) * radius
            z = float(math.sin(float(ang))) * radius
            ring_idxs.append(mb.add_vertex((x, y, z), (0.0, 1.0, 0.0), (x * uv_scale, z * uv_scale)))

        # Собираем треугольный веер с нормалью вверх (+Y)
        idxs: list[int] = []
        for i in range(segs):
            nxt = (i + 1) % segs
            idxs.extend((center_idx, ring_idxs[nxt], ring_idxs[i]))

        from graphic_kit.g3d.m3d.mesh import VertexFormat
        return Mesh(
            vertices=np.array(mb._verts, dtype=np.float32),
            indices=np.array(idxs, dtype=np.uint16),
            format=VertexFormat.POS3_NORM_UV,
        )

    mesh = BaseModelFactory.get_or_create_mesh(cache_key, _build)
    return BaseModelFactory.from_single_mesh(
        mesh,
        name=name,
        texture=texture,
        color=color,
        double_sided=True,
        auto_bounds=auto_bounds,
    )
