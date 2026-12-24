from __future__ import annotations

from graphic_kit.g3d.factories.base_model_factory import BaseModelFactory, RGBA
from graphic_kit.g3d.factories.mesh_utils import MeshBuilder
from graphic_kit.g3d.m3d.mesh import Mesh
from graphic_kit.g3d.m3d.model import Model, ModelPart
from graphic_kit.textures.texture import Texture


def _build_quad_wall_parts(
    width: float,
    height: float,
    segments: list[tuple[str, float, float, float, float]],
    *,
    uv_scale: float,
    texture: Texture | None,
    texture_name: str | None,
    color: RGBA,
    double_sided: bool,
) -> list[ModelPart]:
    """Build cached wall segment `ModelPart` objects in the XY plane."""
    hw = width * 0.5
    hh = height * 0.5
    parts: list[ModelPart] = []

    for seg_name, x0, y0, x1, y1 in segments:
        if x1 <= x0 or y1 <= y0:
            continue
        cache_key = f'arch_wall_seg_{x0}_{y0}_{x1}_{y1}_{uv_scale}'

        def _build_seg(ax0: float = x0, ay0: float = y0, ax1: float = x1, ay1: float = y1) -> Mesh:
            u0, u1 = (ax0 + hw) * uv_scale, (ax1 + hw) * uv_scale
            v0, v1 = (ay0 + hh) * uv_scale, (ay1 + hh) * uv_scale
            mb = MeshBuilder()
            mb.add_quad(
                [(ax0, ay0, 0.0), (ax1, ay0, 0.0), (ax1, ay1, 0.0), (ax0, ay1, 0.0)],
                normal=(0.0, 0.0, 1.0),
                uvs=((u0, v0), (u1, v0), (u1, v1), (u0, v1)),
            )
            return mb.build()

        mesh = BaseModelFactory.get_or_create_mesh(cache_key, _build_seg)
        parts.append(
            BaseModelFactory.make_part(
                mesh,
                name=seg_name,
                texture=texture,
                texture_name=texture_name,
                color=color,
                double_sided=double_sided,
            )
        )
    return parts


def build_plane(
    width: float = 1.0,
    height: float = 1.0,
    *,
    axis: str = 'xz',
    uv_scale: float = 0.5,
    texture: Texture | None = None,
    texture_name: str | None = None,
    color: RGBA = (1.0, 1.0, 1.0, 1.0),
    double_sided: bool = True,
    name: str = 'plane',
    auto_bounds: bool = True,
) -> Model:
    """Create a 3D plane centered at (0, 0, 0) for floors ('xz') or walls ('xy'/'zy')."""
    axis_norm = axis.lower()
    cache_key = f'arch_plane_{axis_norm}_{width}_{height}_{uv_scale}'

    def _build() -> Mesh:
        hw = width * 0.5
        hh = height * 0.5
        u_max = width * uv_scale
        v_max = height * uv_scale

        # Выбираем ориентацию плоскости и нормаль в зависимости от оси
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

        mb = MeshBuilder()
        mb.add_quad(pts, normal=n, uv_max=(u_max, v_max))
        return mb.build()

    mesh = BaseModelFactory.get_or_create_mesh(cache_key, _build)
    return BaseModelFactory.from_single_mesh(
        mesh,
        name=name,
        texture=texture,
        texture_name=texture_name,
        color=color,
        double_sided=double_sided,
        auto_bounds=auto_bounds,
    )


def build_wall_with_door(
    width: float = 8.0,
    height: float = 3.0,
    door_width: float = 2.4,
    door_height: float = 2.2,
    *,
    door_offset_x: float = 0.0,
    uv_scale: float = 0.5,
    texture: Texture | None = None,
    texture_name: str | None = None,
    color: RGBA = (1.0, 1.0, 1.0, 1.0),
    double_sided: bool = True,
    name: str = 'wall_with_door',
    auto_bounds: bool = True,
) -> Model:
    """Create a 3D wall in the XY plane centered at (0, 0, 0) with a doorway cutout."""
    hw = width * 0.5
    hh = height * 0.5
    dx0 = max(-hw, door_offset_x - door_width * 0.5)
    dx1 = min(hw, door_offset_x + door_width * 0.5)
    door_top_y = min(hh, -hh + door_height)

    # Разбиваем стену вокруг дверного проёма на 3 прямоугольных сегмента
    segments = [
        ('left_pillar', -hw, -hh, dx0, hh),
        ('right_pillar', dx1, -hh, hw, hh),
        ('lintel', dx0, door_top_y, dx1, hh),
    ]
    parts = _build_quad_wall_parts(
        width,
        height,
        segments,
        uv_scale=uv_scale,
        texture=texture,
        texture_name=texture_name,
        color=color,
        double_sided=double_sided,
    )
    return BaseModelFactory.make_model(parts, name=name, auto_bounds=auto_bounds)


def build_wall_with_window(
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
    color: RGBA = (1.0, 1.0, 1.0, 1.0),
    double_sided: bool = True,
    name: str = 'wall_with_window',
    auto_bounds: bool = True,
) -> Model:
    """Create a 3D wall in the XY plane centered at (0, 0, 0) with a rectangular window cutout."""
    hw = width * 0.5
    hh = height * 0.5
    wx0 = max(-hw, window_offset_x - window_width * 0.5)
    wx1 = min(hw, window_offset_x + window_width * 0.5)
    wy0 = max(-hh, -hh + sill_height)
    wy1 = min(hh, wy0 + window_height)

    # Разбиваем стену вокруг оконного проёма на 4 сегмента (стойки, подоконник, перемычка)
    segments = [
        ('left_pillar', -hw, -hh, wx0, hh),
        ('right_pillar', wx1, -hh, hw, hh),
        ('sill', wx0, -hh, wx1, wy0),
        ('lintel', wx0, wy1, wx1, hh),
    ]
    parts = _build_quad_wall_parts(
        width,
        height,
        segments,
        uv_scale=uv_scale,
        texture=texture,
        texture_name=texture_name,
        color=color,
        double_sided=double_sided,
    )
    return BaseModelFactory.make_model(parts, name=name, auto_bounds=auto_bounds)
