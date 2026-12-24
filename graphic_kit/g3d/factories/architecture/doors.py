from __future__ import annotations

import math

from graphic_kit.g3d.factories.base_model_factory import BaseModelFactory, RGBA
from graphic_kit.g3d.factories.mesh_utils import MeshBuilder, build_box_mesh
from graphic_kit.g3d.m3d.mesh import Mesh
from graphic_kit.g3d.m3d.model import Model
from graphic_kit.textures.texture import Texture


def build_door_leaf(
    width: float = 1.0,
    height: float = 2.1,
    thickness: float = 0.08,
    *,
    pivot: str = 'center',
    uv_scale: float = 0.5,
    texture: Texture | None = None,
    texture_name: str | None = None,
    color: RGBA = (0.55, 0.35, 0.18, 1.0),
    name: str = 'door_leaf',
    auto_bounds: bool = True,
) -> Model:
    """Create a 3D door leaf with base at Y=0 ('center' for sliding/lifting, 'hinge' at X=0 for swinging)."""
    pv = pivot.strip().lower()
    cache_key = f'arch_door_leaf_{width}_{height}_{thickness}_{pv}_{uv_scale}'

    # Используем общую утилиту построения бокса с поддержкой pivot='hinge' / 'bottom'
    effective_pivot = 'hinge' if pv == 'hinge' else 'bottom'
    mesh = BaseModelFactory.get_or_create_mesh(
        cache_key,
        lambda: build_box_mesh(width, height, thickness, pivot=effective_pivot, uv_scale=uv_scale),
    )
    return BaseModelFactory.from_single_mesh(
        mesh,
        name=name,
        texture=texture,
        texture_name=texture_name,
        color=color,
        auto_bounds=auto_bounds,
    )


def build_revolving_door(
    radius: float = 1.4,
    height: float = 2.2,
    *,
    wings: int = 4,
    thickness: float = 0.06,
    uv_scale: float = 0.5,
    texture: Texture | None = None,
    texture_name: str | None = None,
    color: RGBA = (0.55, 0.78, 0.88, 0.75),
    name: str = 'revolving_door',
    auto_bounds: bool = True,
) -> Model:
    """Create a multi-wing revolving door rotor (mall entrance style) with base at Y=0."""
    n_wings = max(3, int(wings))
    cache_key = f'arch_revolving_{radius}_{height}_{n_wings}_{thickness}_{uv_scale}'

    def _build() -> Mesh:
        hz = thickness * 0.5
        ur, vh, ud = radius * uv_scale, height * uv_scale, thickness * uv_scale
        base_faces = [
            ([(0.0, 0.0,  hz), (radius, 0.0,  hz), (radius, height,  hz), (0.0, height,  hz)], ( 0.0,  0.0,  1.0), ur, vh),
            ([(radius, 0.0, -hz), (0.0, 0.0, -hz), (0.0, height, -hz), (radius, height, -hz)], ( 0.0,  0.0, -1.0), ur, vh),
            ([(radius, 0.0,  hz), (radius, 0.0, -hz), (radius, height, -hz), (radius, height,  hz)], ( 1.0,  0.0,  0.0), ud, vh),
            ([(0.0, height,  hz), (radius, height,  hz), (radius, height, -hz), (0.0, height, -hz)], ( 0.0,  1.0,  0.0), ur, ud),
        ]

        mb = MeshBuilder()
        # Поворачиваем базовую лопасть вокруг оси Y для каждого крыла ротора
        for w_idx in range(n_wings):
            ang = (2.0 * math.pi * w_idx) / n_wings
            ca, sa = math.cos(ang), math.sin(ang)
            for pts, n, u_max, v_max in base_faces:
                rot_pts = [(p[0] * ca - p[2] * sa, p[1], p[0] * sa + p[2] * ca) for p in pts]
                rot_n = (n[0] * ca - n[2] * sa, n[1], n[0] * sa + n[2] * ca)
                mb.add_quad(rot_pts, normal=rot_n, uv_max=(u_max, v_max))

        return mb.build()

    mesh = BaseModelFactory.get_or_create_mesh(cache_key, _build)
    return BaseModelFactory.from_single_mesh(
        mesh,
        name=name,
        texture=texture,
        texture_name=texture_name,
        color=color,
        double_sided=True,
        auto_bounds=auto_bounds,
    )
