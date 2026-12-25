from __future__ import annotations

import math
from typing import Any

import numpy as np

from di.engine import Engine
from graphic_kit.g3d.factories.base_model_factory import BaseModelFactory, RGBA
from graphic_kit.g3d.factories.mesh_utils import MeshBuilder
from graphic_kit.g3d.m3d.mesh import Mesh, VertexFormat
from graphic_kit.g3d.m3d.model import Model, bake_instances_to_mesh
from graphic_kit.shaders.shader import ShaderAsset
from graphic_kit.textures.texture import Texture


def _attach_grass_uniforms(
    model: Model,
    *,
    mode: str,
    dryness: float,
    dry_color: RGBA,
    wind_strength: float = 0.11,
) -> None:
    """
    Populate default foliage shader parameters across all `ModelPart` instances of a grass model.

    Sets `procedural_blades = 0.0` (since geometry blades are explicitly modeled in 3D),
    clamped seasonal `dryness` (`0.0` fresh green to `1.0` dry straw), `dry_color`,
    and `wind_strength` (`0.0` disables wind sway completely).
    """
    d_val = max(0.0, min(1.0, float(dryness)))
    d_col = tuple(float(c) for c in dry_color)
    w_str = max(0.0, float(wind_strength))
    for part in model.iter_parts():
        part.shader_uniforms.update(
            procedural_blades=0.0,
            dryness=d_val,
            dry_color=d_col,  # type: ignore[arg-type]
            wind_strength=w_str,
        )


def _build_grass_tile_mesh(
    tile_size: float,
    *,
    density: float,
    blade_width: float,
    blade_height: float,
    seed: int,
) -> Mesh:
    """
    Vectorized NumPy generator for a dense radial grass tuft with a low ground-cover underbrush pad.

    Key Visual Fixes:
    -----------------
    1. **Ground-Cover Underbrush Pad:** Adds 2 wide, low-lying crossed ground-cover quads
       (`y = 0.015..0.053 m`) at the base of the tuft to conceal bare soil gaps when viewed
       from above or on steep mountain slopes.
    2. **Vertical Micro-Jitter (`by`):** Offsets each blade's base height slightly (`5..25 mm`)
       so overlapping blades never share exact coplanar depth values (eliminates dark
       Z-fighting striping across blades).
    """
    area = float(tile_size) * float(tile_size)
    n_blades = max(10, int(round(area * max(1.0, float(density)))))
    rng = np.random.default_rng(int(seed))

    # 1. Раскладка трапециевидных травинок по спирали Фибоначчи
    idx = np.arange(n_blades, dtype=np.float32)
    golden_angle = np.float32(2.3999632)
    angles = (idx * golden_angle + rng.uniform(-0.18, 0.18, size=n_blades)).astype(np.float32)

    max_r = float(tile_size) * 0.50
    radii = (max_r * np.sqrt((idx + 0.5) / n_blades)).astype(np.float32)

    dir_x = np.cos(angles)
    dir_z = np.sin(angles)
    bx = dir_x * radii
    bz = dir_z * radii
    # Микросдвиг по Y убирает Z-fighting («расчёски» на травинках)
    by = rng.uniform(0.005, 0.025, size=n_blades).astype(np.float32)

    side_x = -dir_z
    side_z = dir_x

    is_underbrush = (np.arange(n_blades) % 3) == 0

    bw_half = max(0.009, float(blade_width) * 0.85)
    width_mult = np.where(is_underbrush, 4.8, 1.6).astype(np.float32)
    height_mult = np.where(is_underbrush, 0.55, 1.08).astype(np.float32)
    lean_mult = np.where(is_underbrush, 1.50, 0.52).astype(np.float32)

    base_hw = (bw_half * width_mult * rng.uniform(0.85, 1.20, size=n_blades)).astype(np.float32)
    tip_hw = base_hw * np.where(is_underbrush, 0.50, 0.35).astype(np.float32)
    h = (float(blade_height) * height_mult * rng.uniform(0.80, 1.25, size=n_blades)).astype(np.float32)
    lean = (h * lean_mult * rng.uniform(0.85, 1.20, size=n_blades)).astype(np.float32)

    nx = dir_x * 0.35
    ny = np.full(n_blades, 0.93, dtype=np.float32)
    nz = dir_z * 0.35

    total_quads = n_blades + 2  # +2 широких прикорневых квада-подстилки у земли
    verts = np.zeros((total_quads, 4, 8), dtype=np.float32)

    # Основные травинки (0 .. n_blades - 1)
    verts[:n_blades, 0, 0] = bx - side_x * base_hw
    verts[:n_blades, 0, 1] = by
    verts[:n_blades, 0, 2] = bz - side_z * base_hw
    verts[:n_blades, 0, 3] = nx
    verts[:n_blades, 0, 4] = ny
    verts[:n_blades, 0, 5] = nz
    verts[:n_blades, 0, 6] = 0.0
    verts[:n_blades, 0, 7] = 0.0

    verts[:n_blades, 1, 0] = bx + side_x * base_hw
    verts[:n_blades, 1, 1] = by
    verts[:n_blades, 1, 2] = bz + side_z * base_hw
    verts[:n_blades, 1, 3] = nx
    verts[:n_blades, 1, 4] = ny
    verts[:n_blades, 1, 5] = nz
    verts[:n_blades, 1, 6] = 1.0
    verts[:n_blades, 1, 7] = 0.0

    tip_cx = bx + dir_x * lean
    tip_cz = bz + dir_z * lean
    verts[:n_blades, 2, 0] = tip_cx + side_x * tip_hw
    verts[:n_blades, 2, 1] = by + h
    verts[:n_blades, 2, 2] = tip_cz + side_z * tip_hw
    verts[:n_blades, 2, 3] = nx
    verts[:n_blades, 2, 4] = ny
    verts[:n_blades, 2, 5] = nz
    verts[:n_blades, 2, 6] = 1.0
    verts[:n_blades, 2, 7] = 1.0

    verts[:n_blades, 3, 0] = tip_cx - side_x * tip_hw
    verts[:n_blades, 3, 1] = by + h
    verts[:n_blades, 3, 2] = tip_cz - side_z * tip_hw
    verts[:n_blades, 3, 3] = nx
    verts[:n_blades, 3, 4] = ny
    verts[:n_blades, 3, 5] = nz
    verts[:n_blades, 3, 6] = 0.0
    verts[:n_blades, 3, 7] = 1.0
    # 2. Прикорневая подстилка (2 скрещенных низких листа у основания куста, закрывающих землю)
    pad_r = max_r * 0.92
    for p_idx, pad_ang in enumerate((0.35, 1.92)):
        q_i = n_blades + p_idx
        ca, sa = math.cos(pad_ang), math.sin(pad_ang)
        sx, sz = -sa * pad_r * 0.55, ca * pad_r * 0.55
        fx, fz = ca * pad_r, sa * pad_r
        y_low = 0.015 + p_idx * 0.008
        y_high = 0.045 + p_idx * 0.008

        # UV.y = 0.15..0.25 -> тёмно-зелёный оттенок корней и мха (сливается с тенью травы)
        verts[q_i, 0] = (-fx - sx, y_low, -fz - sz, 0.0, 1.0, 0.0, 0.0, 0.15)
        verts[q_i, 1] = (-fx + sx, y_low, -fz + sz, 0.0, 1.0, 0.0, 1.0, 0.15)
        verts[q_i, 2] = (fx + sx, y_high, fz + sz, 0.0, 1.0, 0.0, 1.0, 0.25)
        verts[q_i, 3] = (fx - sx, y_high, fz - sz, 0.0, 1.0, 0.0, 0.0, 0.25)

    base_idx = (np.arange(total_quads, dtype=np.uint32) * 4)[:, None]
    quad_pattern = np.array([0, 1, 2, 0, 2, 3], dtype=np.uint32)[None, :]
    indices = (base_idx + quad_pattern).ravel()

    return Mesh(
        vertices=verts.reshape(-1),
        indices=indices,
        format=VertexFormat.POS3_NORM_UV,
    )


def build_grass(
    width: float = 0.65,
    height: float = 0.36,
    *,
    blades: int = 16,
    blade_width: float = 0.015,
    seed: int = 13,
    mode: str = 'shader',
    dryness: float = 0.0,
    dry_color: RGBA = (0.72, 0.60, 0.26, 1.0),
    shader: ShaderAsset | None = None,
    texture: Texture | None = None,
    color: RGBA = (0.28, 0.62, 0.26, 1.0),
    wind_strength: float = 0.11,
    name: str = 'grass',
    auto_bounds: bool = True,
) -> Model:
    """
    Generate a single standalone 3D grass tuft (either geometric blades or crossed alpha cards).
    """
    use_3d = mode.strip().lower() != 'textured' and texture is None
    if use_3d:
        approx_density = max(4.0, float(blades) / max(0.05, float(width) * float(width)))
        cache_key = f'foliage_grass_3d_v3_{width:.3f}_{height:.3f}_{approx_density:.1f}_{blade_width:.4f}_{seed}'
        mesh = BaseModelFactory.get_or_create_mesh(
            cache_key,
            lambda: _build_grass_tile_mesh(
                width,
                density=approx_density,
                blade_width=blade_width,
                blade_height=height,
                seed=seed,
            ),
        )
    else:
        n_cards = max(2, int(blades))
        cache_key = f'foliage_grass_tex_{width:.3f}_{height:.3f}_{n_cards}_{seed}'

        def _build_cards() -> Mesh:
            rng = np.random.default_rng(int(seed))
            mb = MeshBuilder()
            hw = width * 0.5
            for i in range(n_cards):
                ang = (2.0 * np.pi * i) / n_cards + float(rng.uniform(-0.35, 0.35))
                ca, sa = float(np.cos(ang)), float(np.sin(ang))
                radial = hw * float(rng.uniform(0.25, 0.55))
                ox, oz = -sa * radial, ca * radial
                card_hw = hw * float(rng.uniform(0.55, 0.85))
                card_h = height * float(rng.uniform(0.75, 1.15))
                splay = card_h * float(rng.uniform(0.12, 0.25))
                nx, ny, nz = -sa * 0.35, 0.93, ca * 0.35
                mb.add_quad(
                    [
                        (ox - ca * card_hw, 0.0, oz - sa * card_hw),
                        (ox + ca * card_hw, 0.0, oz + sa * card_hw),
                        (ox + ca * card_hw - sa * splay, card_h, oz + sa * card_hw + ca * splay),
                        (ox - ca * card_hw - sa * splay, card_h, oz - sa * card_hw + ca * splay),
                    ],
                    normal=(nx, ny, nz),
                )
            return mb.build()

        mesh = BaseModelFactory.get_or_create_mesh(cache_key, _build_cards)

    part = BaseModelFactory.make_part(
        mesh,
        name=name,
        texture=texture,
        shader=shader,
        color=color,
        double_sided=True,
    )
    model = BaseModelFactory.make_model([part], name=name, auto_bounds=auto_bounds)
    _attach_grass_uniforms(model, mode=mode, dryness=dryness, dry_color=dry_color, wind_strength=wind_strength)
    return model


def build_grass_patch(
    radius: float = 3.5,
    count: int | None = None,
    *,
    density: float = 100.0,
    blade_width: float = 0.018,
    tuft_width: float = 0.55,
    tuft_height: float = 0.36,
    blades: int = 16,
    seed: int = 21,
    mode: str = 'shader',
    dryness: float = 0.0,
    dry_color: RGBA = (0.72, 0.60, 0.26, 1.0),
    shader: ShaderAsset | None = None,
    texture: Texture | None = None,
    surface_sampler: Any = None,
    use_instancing: bool = True,
    color: RGBA = (0.28, 0.62, 0.26, 1.0),
    name: str = 'grass_patch',
    wind_strength: float = 0.11,
    auto_bounds: bool = True,
) -> Model:
    """
    Generate a circular meadow patch using hardware GPU instancing (with static batching fallback).
    """
    r_val = max(0.25, float(radius))
    tuft_area = max(0.05, float(tuft_width) * float(tuft_width))

    if count is not None:
        area = math.pi * r_val * r_val
        n_tufts_target = max(1, int(count))
        blades_per_tuft = max(6, int(blades))
    else:
        blades_per_tuft = max(10, int(round(tuft_area * float(density))))
        area = math.pi * r_val * r_val
        n_tufts_target = max(1, int(round(area / tuft_area)))

    # 1. Эталонный компактный куст (ключ v7 с прикорневой подстилкой)
    tuft_density = blades_per_tuft / tuft_area
    tuft_key = f'foliage_grass_tuft_v7_{tuft_width:.3f}_{tuft_height:.3f}_{tuft_density:.1f}_{blade_width:.4f}_{seed}'

    def _make_tuft() -> Mesh:
        m = _build_grass_tile_mesh(
            tuft_width,
            density=tuft_density,
            blade_width=blade_width,
            blade_height=tuft_height,
            seed=seed,
        )
        # Заглубляем корни на 3.5 см, чтобы на склонах края пучков не висели в воздухе
        v = m.vertices.reshape(-1, 8)
        v[:, 1] -= 0.035
        return m

    base_tuft = BaseModelFactory.get_or_create_mesh(tuft_key, _make_tuft)

    # 2. Равномерная сетка с плотным перекрытием (0.58) и случайным сдвигом — убирает дыры между пучками
    rng = np.random.default_rng(int(seed) + 101)
    cell_size = math.sqrt((math.pi * r_val * r_val) / max(1, n_tufts_target)) * 0.58
    steps = int(math.ceil(r_val / cell_size))

    grid_coords = np.arange(-steps, steps + 1, dtype=np.float32) * cell_size
    gx, gz = np.meshgrid(grid_coords, grid_coords)
    xs = gx.ravel() + rng.uniform(-0.42 * cell_size, 0.42 * cell_size, size=gx.size).astype(np.float32)
    zs = gz.ravel() + rng.uniform(-0.42 * cell_size, 0.42 * cell_size, size=gz.size).astype(np.float32)

    in_circle = (xs * xs + zs * zs) <= (r_val * r_val)
    xs = xs[in_circle]
    zs = zs[in_circle]
    ys = np.zeros(len(xs), dtype=np.float32)

    if surface_sampler is not None and len(xs) > 0:
        sampled_ys, valid = surface_sampler(xs, zs)
        if not np.any(valid):
            return BaseModelFactory.make_model([], name=name, auto_bounds=False)
        xs = xs[valid]
        zs = zs[valid]
        ys = sampled_ys[valid].astype(np.float32)

        # Компенсируем растяжение площади на крутых склонах: sqrt(1 + slope^2)
        eps = 0.25
        y_dx, _ = surface_sampler(xs + eps, zs)
        y_dz, _ = surface_sampler(xs, zs + eps)
        slope = np.hypot((y_dx - ys) / eps, (y_dz - ys) / eps)
        area_stretch = np.sqrt(1.0 + np.clip(slope, 0.0, 3.0) ** 2)

        extra_prob = np.clip(area_stretch - 1.0, 0.0, 2.0)
        extra_count = np.floor(extra_prob).astype(np.int32) + (
            rng.random(len(xs)) < (extra_prob % 1.0)
        ).astype(np.int32)

        if np.any(extra_count > 0):
            rep_idx = np.repeat(np.arange(len(xs)), extra_count)
            ex = xs[rep_idx] + rng.uniform(-0.45 * cell_size, 0.45 * cell_size, size=len(rep_idx)).astype(np.float32)
            ez = zs[rep_idx] + rng.uniform(-0.45 * cell_size, 0.45 * cell_size, size=len(rep_idx)).astype(np.float32)
            ey, e_valid = surface_sampler(ex, ez)
            if np.any(e_valid):
                xs = np.concatenate([xs, ex[e_valid]])
                zs = np.concatenate([zs, ez[e_valid]])
                ys = np.concatenate([ys, ey[e_valid].astype(np.float32)])

        # Заглубляем корни пропорционально крутизне склона
        y_dx2, _ = surface_sampler(xs + eps, zs)
        y_dz2, _ = surface_sampler(xs, zs + eps)
        final_slope = np.clip(np.hypot((y_dx2 - ys) / eps, (y_dz2 - ys) / eps), 0.0, 2.5).astype(np.float32)
        ys -= final_slope * 0.045

    actual_count = len(xs)
    instances = np.empty((actual_count, 5), dtype=np.float32)
    instances[:, 0] = xs
    instances[:, 1] = ys
    instances[:, 2] = zs
    instances[:, 3] = rng.uniform(0.0, 2.0 * np.pi, size=actual_count).astype(np.float32)  # rot_y
    instances[:, 4] = rng.uniform(0.90, 1.25, size=actual_count).astype(np.float32)         # scale

    if use_instancing and Engine.gl.supports_instancing and actual_count > 0:
        part = BaseModelFactory.make_part(
            base_tuft,
            name=f'{name}_instanced',
            texture=texture,
            shader=shader,
            color=color,
            double_sided=True,
        )
        part.instances = instances
        parts = [part]
    else:
        baked = bake_instances_to_mesh(base_tuft, instances)
        parts = [
            BaseModelFactory.make_part(
                baked,
                name=f'{name}_baked',
                texture=texture,
                shader=shader,
                color=color,
                double_sided=True,
            )
        ]

    model = BaseModelFactory.make_model(parts, name=name, auto_bounds=(auto_bounds and surface_sampler is None))
    if surface_sampler is None:
        max_h = float(tuft_height) * 1.3
        model.bounding_type = 'aabb3d'
        model.bounding = (-r_val, -0.05, -r_val, r_val, max_h, r_val)
        model.culling_radius = math.hypot(r_val, max_h)

    _attach_grass_uniforms(model, mode=mode, dryness=dryness, dry_color=dry_color, wind_strength=wind_strength)
    return model
