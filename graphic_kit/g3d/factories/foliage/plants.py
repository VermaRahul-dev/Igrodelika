from __future__ import annotations

import math
from typing import Any

import numpy as np

from graphic_kit.g3d.factories.base_model_factory import BaseModelFactory, RGBA
from graphic_kit.g3d.factories.mesh_utils import MeshBuilder, build_cone_mesh
from graphic_kit.g3d.m3d.mesh import Mesh, VertexFormat
from graphic_kit.g3d.m3d.model import Model, ModelPart
from graphic_kit.shaders.shader import ShaderAsset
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
    """Create a procedural 3D tree with base at Y=0 ('pine' tiered cones or 'deciduous' rounded crown)."""
    st = style.strip().lower()
    trunk_h = height * (0.28 if st == 'pine' else 0.42)
    trunk_key = f'foliage_trunk_{trunk_radius}_{trunk_h}_{segments}_{uv_scale}'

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
    """Create a low-poly 3D shrub/bush with base at Y=0."""
    mid_y = height * 0.45
    k1 = f'foliage_bush_low_{radius}_{height}_{segments}_{uv_scale}'
    k2 = f'foliage_bush_top_{radius}_{height}_{segments}_{uv_scale}'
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

def _attach_grass_uniforms(
    model: Model,
    *,
    mode: str,
    dryness: float,
    dry_color: RGBA,
) -> None:
    """Store grass shader parameters on all ModelParts of the grass model."""
    uniforms = {
        'u_procedural_blades': 0.0,
        'u_dryness': max(0.0, min(1.0, float(dryness))),
        'u_dry_color': tuple(float(c) for c in dry_color),
    }
    for part in model.iter_parts():
        part.shader_uniforms.update(uniforms)


def _build_grass_tile_mesh(
    tile_size: float,
    *,
    density: float,
    blade_width: float,
    blade_height: float,
    seed: int,
) -> Mesh:
    """Vectorized NumPy generator for a square grass tile with overlapping edges and low underbrush."""
    area = float(tile_size) * float(tile_size)
    n_blades = max(8, int(round(area * max(1.0, float(density)))))
    rng = np.random.default_rng(int(seed))

    # Небольшой нахлёст за границы тайла (0.68 вместо 0.50), чтобы соседние квадраты не образовывали сетку
    spread = float(tile_size) * 0.68
    bx = rng.uniform(-spread, spread, size=n_blades).astype(np.float32)
    bz = rng.uniform(-spread, spread, size=n_blades).astype(np.float32)

    yaw = rng.uniform(0.0, 2.0 * np.pi, size=n_blades).astype(np.float32)
    ca = np.cos(yaw)
    sa = np.sin(yaw)

    # Каждая 3-я травинка — широкий прикорневой лист-розетка, перекрывающий землю при взгляде сверху
    is_underbrush = (np.arange(n_blades) % 3) == 0

    bw_half = max(0.002, float(blade_width) * 0.5)
    width_mult = np.where(is_underbrush, 3.4, 1.0).astype(np.float32)
    height_mult = np.where(is_underbrush, 0.42, 1.0).astype(np.float32)
    lean_mult = np.where(is_underbrush, 1.15, 0.30).astype(np.float32)

    base_hw = (bw_half * width_mult * rng.uniform(0.80, 1.25, size=n_blades)).astype(np.float32)
    h = (float(blade_height) * height_mult * rng.uniform(0.75, 1.25, size=n_blades)).astype(np.float32)
    lean = (h * lean_mult * rng.uniform(0.80, 1.25, size=n_blades)).astype(np.float32)

    nx = -sa * 0.30
    ny = np.full(n_blades, 0.95, dtype=np.float32)
    nz = ca * 0.30

    verts = np.zeros((n_blades, 3, 8), dtype=np.float32)

    verts[:, 0, 0] = bx - ca * base_hw
    verts[:, 0, 2] = bz - sa * base_hw
    verts[:, 0, 3] = nx
    verts[:, 0, 4] = ny
    verts[:, 0, 5] = nz

    verts[:, 1, 0] = bx + ca * base_hw
    verts[:, 1, 2] = bz + sa * base_hw
    verts[:, 1, 3] = nx
    verts[:, 1, 4] = ny
    verts[:, 1, 5] = nz
    verts[:, 1, 6] = 1.0

    verts[:, 2, 0] = bx - sa * lean
    verts[:, 2, 1] = h
    verts[:, 2, 2] = bz + ca * lean
    verts[:, 2, 3] = nx
    verts[:, 2, 4] = ny
    verts[:, 2, 5] = nz
    verts[:, 2, 6] = 0.5
    verts[:, 2, 7] = 1.0

    indices = np.arange(n_blades * 3, dtype=np.uint16)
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
    blade_width: float = 0.011,
    seed: int = 13,
    mode: str = 'shader',
    dryness: float = 0.0,
    dry_color: RGBA = (0.72, 0.60, 0.26, 1.0),
    shader: ShaderAsset | None = None,
    texture: Texture | None = None,
    color: RGBA = (0.28, 0.62, 0.26, 1.0),
    name: str = 'grass',
    auto_bounds: bool = True,
) -> Model:
    """Create a 3D grass tuft using cached vectorized geometry."""
    use_3d = mode.strip().lower() != 'textured' and texture is None
    if use_3d:
        approx_density = max(4.0, float(blades) / max(0.05, float(width) * float(width)))
        cache_key = f'foliage_grass_3d_{width:.3f}_{height:.3f}_{approx_density:.1f}_{blade_width:.4f}_{seed}'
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
    _attach_grass_uniforms(model, mode=mode, dryness=dryness, dry_color=dry_color)
    return model
def build_grass_patch(
    radius: float = 3.5,
    count: int | None = None,
    *,
    density: float = 100.0,
    blade_width: float = 0.012,
    tuft_width: float = 0.65,
    tuft_height: float = 0.36,
    blades: int = 14,
    seed: int = 21,
    mode: str = 'shader',
    dryness: float = 0.0,
    dry_color: RGBA = (0.72, 0.60, 0.26, 1.0),
    shader: ShaderAsset | None = None,
    texture: Texture | None = None,
    surface_sampler: Any = None,
    color: RGBA = (0.28, 0.62, 0.26, 1.0),
    name: str = 'grass_patch',
    auto_bounds: bool = True,
) -> Model:
    """Create a meadow patch by tiling a 1x1m vectorized grass tile across `radius`, optionally conforming to terrain."""
    r_val = max(0.25, float(radius))
    eff_density = float(density)
    if count is not None:
        area = math.pi * r_val * r_val
        eff_density = max(4.0, (int(count) * int(blades)) / max(0.25, area))

    patch_key = f'foliage_grass_patch_v3_{r_val:.2f}_{eff_density:.1f}_{blade_width:.4f}_{tuft_height:.3f}_{seed}'

    def _build_chunks() -> list[Mesh]:
        tile_size = 1.0
        tile_key = f'foliage_grass_tile1m_v2_{eff_density:.1f}_{blade_width:.4f}_{tuft_height:.3f}_{seed}'
        tile_mesh = BaseModelFactory.get_or_create_mesh(
            tile_key,
            lambda: _build_grass_tile_mesh(
                tile_size,
                density=eff_density,
                blade_width=blade_width,
                blade_height=tuft_height,
                seed=seed,
            ),
        )

        tile_verts = tile_mesh.vertices.reshape(-1, 8)
        rng = np.random.default_rng(int(seed) + 101)
        steps = int(math.ceil(r_val))
        rot_mats = ((1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0))

        chunk_verts: list[np.ndarray] = []
        chunk_vert_count = 0
        built_meshes: list[Mesh] = []
        max_verts_per_mesh = 60000

        def _flush() -> None:
            nonlocal chunk_verts, chunk_vert_count
            if not chunk_verts:
                return
            merged_v = np.concatenate(chunk_verts, axis=0)

            # Вызываем surface_sampler ОДИН РАЗ на весь чанк из десятков тысяч травинок
            if surface_sampler is not None and merged_v.shape[0] > 0:
                blades_view = merged_v.reshape(-1, 3, 8)
                bx = blades_view[:, 0, 0]
                bz = blades_view[:, 0, 2]
                ys, valid = surface_sampler(bx, bz)
                if not np.any(valid):
                    chunk_verts = []
                    chunk_vert_count = 0
                    return
                blades_view = blades_view[valid]
                blades_view[:, :, 1] += ys[valid, None]
                merged_v = blades_view.reshape(-1, 8)

            built_meshes.append(
                Mesh(
                    vertices=merged_v.reshape(-1),
                    indices=np.arange(merged_v.shape[0], dtype=np.uint16),
                    format=VertexFormat.POS3_NORM_UV,
                )
            )
            chunk_verts = []
            chunk_vert_count = 0

        r_sq = r_val * r_val
        for gx in range(-steps, steps + 1):
            for gz in range(-steps, steps + 1):
                cx = float(gx) * tile_size
                cz = float(gz) * tile_size
                dist = math.hypot(cx, cz)
                if dist > r_val + 0.35:
                    continue

                t_copy = tile_verts.copy()
                cos_r, sin_r = rot_mats[int(rng.integers(0, 4))]
                lx = t_copy[:, 0]
                lz = t_copy[:, 2]
                t_copy[:, 0] = lx * cos_r - lz * sin_r + cx
                t_copy[:, 2] = lx * sin_r + lz * cos_r + cz

                if dist > r_val - 0.75:
                    in_circle = (t_copy[0::3, 0] ** 2 + t_copy[0::3, 2] ** 2) <= r_sq
                    if not np.any(in_circle):
                        continue
                    t_copy = t_copy.reshape(-1, 3, 8)[in_circle].reshape(-1, 8)

                if chunk_vert_count + t_copy.shape[0] > max_verts_per_mesh:
                    _flush()

                chunk_verts.append(t_copy)
                chunk_vert_count += t_copy.shape[0]

        _flush()
        return built_meshes

    if surface_sampler is None:
        cached_chunks = BaseModelFactory._mesh_cache.get(patch_key)
        if not isinstance(cached_chunks, list):
            cached_chunks = _build_chunks()
            BaseModelFactory._mesh_cache[patch_key] = cached_chunks  # type: ignore[assignment]
    else:
        cached_chunks = _build_chunks()

    parts = [
        BaseModelFactory.make_part(
            m,
            name=f'{name}_{idx}',
            texture=texture,
            shader=shader,
            color=color,
            double_sided=True,
        )
        for idx, m in enumerate(cached_chunks)
    ]

    model = BaseModelFactory.make_model(parts, name=name, auto_bounds=(auto_bounds and surface_sampler is None))
    if surface_sampler is None:
        max_h = float(tuft_height) * 1.3
        model.bounding_type = 'aabb3d'
        model.bounding = (-r_val, 0.0, -r_val, r_val, max_h, r_val)
        model.culling_radius = math.hypot(r_val, max_h)

    _attach_grass_uniforms(model, mode=mode, dryness=dryness, dry_color=dry_color)
    return model
