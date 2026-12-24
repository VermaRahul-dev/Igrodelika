from __future__ import annotations

from graphic_kit.g3d.factories.base_model_factory import BaseModelFactory, RGBA
from graphic_kit.g3d.factories.mesh_utils import MeshBuilder
from graphic_kit.g3d.m3d.mesh import Mesh
from graphic_kit.g3d.m3d.model import Model
from graphic_kit.textures.texture import Texture


def build_stairs(
    width: float = 2.0,
    height: float = 1.5,
    depth: float = 3.0,
    steps: int = 8,
    *,
    uv_scale: float = 0.5,
    texture: Texture | None = None,
    texture_name: str | None = None,
    color: RGBA = (1.0, 1.0, 1.0, 1.0),
    double_sided: bool = False,
    name: str = 'stairs',
    auto_bounds: bool = True,
) -> Model:
    """Create a 3D staircase ascending along +Z from Y=0 to Y=height, centered at X=0, Z=0."""
    n_steps = max(1, int(steps))
    cache_key = f'arch_stairs_{width}_{height}_{depth}_{n_steps}_{uv_scale}'

    def _build() -> Mesh:
        hx = width * 0.5
        hz = depth * 0.5
        step_h = height / n_steps
        step_d = depth / n_steps
        uw = width * uv_scale

        mb = MeshBuilder()
        # Строим подступенки, проступи и боковые грани каждой ступени
        for i in range(n_steps):
            y0 = i * step_h
            y1 = (i + 1) * step_h
            z0 = -hz + i * step_d
            z1 = z0 + step_d

            mb.add_quad([(hx, y0, z0), (-hx, y0, z0), (-hx, y1, z0), (hx, y1, z0)], normal=(0.0, 0.0, -1.0), uv_max=(uw, step_h * uv_scale))
            mb.add_quad([(-hx, y1, z1), (hx, y1, z1), (hx, y1, z0), (-hx, y1, z0)], normal=(0.0, 1.0, 0.0), uv_max=(uw, step_d * uv_scale))
            mb.add_quad([(-hx, 0.0, z0), (-hx, 0.0, z1), (-hx, y1, z1), (-hx, y1, z0)], normal=(-1.0, 0.0, 0.0), uv_max=(step_d * uv_scale, y1 * uv_scale))
            mb.add_quad([(hx, 0.0, z1), (hx, 0.0, z0), (hx, y1, z0), (hx, y1, z1)], normal=(1.0, 0.0, 0.0), uv_max=(step_d * uv_scale, y1 * uv_scale))

        # Задняя и нижняя закрывающие грани лестничного марша
        mb.add_quad([(-hx, 0.0, hz), (hx, 0.0, hz), (hx, height, hz), (-hx, height, hz)], normal=(0.0, 0.0, 1.0), uv_max=(uw, height * uv_scale))
        mb.add_quad([(-hx, 0.0, -hz), (hx, 0.0, -hz), (hx, 0.0, hz), (-hx, 0.0, hz)], normal=(0.0, -1.0, 0.0), uv_max=(uw, depth * uv_scale))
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
