from __future__ import annotations

from typing import Any

from graphic_kit.g3d.factories.base_model_factory import AABB3D, BaseModelFactory, RGBA
from graphic_kit.g3d.factories.foliage.bush import build_bush
from graphic_kit.g3d.factories.foliage.grass import build_grass, build_grass_patch
from graphic_kit.g3d.factories.foliage.tree import build_tree
from graphic_kit.g3d.m3d.model import Model
from graphic_kit.shaders.shader import ShaderAsset
from graphic_kit.textures.texture import Texture


class FoliageFactory(BaseModelFactory):
    """Thin facade factory for procedural trees, bushes, grass tufts, and meadow patches."""

    @classmethod
    def tree(cls, height: float = 4.5, **kwargs) -> Model:
        return build_tree(height, **kwargs)

    @classmethod
    def bush(cls, radius: float = 0.75, height: float = 0.9, **kwargs) -> Model:
        return build_bush(radius, height, **kwargs)

    @classmethod
    def grass(cls, width: float = 0.65, height: float = 0.36, **kwargs) -> Model:
        return build_grass(width, height, **kwargs)

    @classmethod
    def grass_patch(cls, radius: float = 3.5, count: int | None = None, **kwargs) -> Model:
        return build_grass_patch(radius, count, **kwargs)

    @classmethod
    def build_entry(
        cls,
        entry: dict,
        *,
        texture: Texture | None = None,
        shader: ShaderAsset | None = None,
        surface_sampler: Any = None,
        color: RGBA = (1.0, 1.0, 1.0, 1.0),
        **kwargs,
    ) -> tuple[Model | None, list[AABB3D]]:
        """Build a procedural foliage Model and its local AABB collider boxes."""
        kind = str(entry.get('type', 'tree')).strip().lower()
        uv_scale = float(entry.get('uv_scale', 0.5))
        solid = bool(entry.get('solid', kind in ('tree', 'bush')))
        boxes: list[AABB3D] = []

        if kind == 'tree':
            h = float(entry.get('height', 4.5))
            tr = float(entry.get('trunk_radius', 0.22))
            model = cls.tree(
                h,
                trunk_radius=tr,
                crown_radius=float(entry.get('crown_radius', 1.4)),
                style=str(entry.get('style', 'deciduous')),
                uv_scale=uv_scale,
                foliage_texture=texture,
                foliage_color=color if 'color' in entry else (0.20, 0.48, 0.22, 1.0),
            )
            if solid:
                boxes.append((-tr, 0.0, -tr, tr, h * 0.45, tr))
            return model, boxes

        if kind == 'bush':
            r = float(entry.get('radius', 0.75))
            h = float(entry.get('height', 0.9))
            model = cls.bush(
                r,
                h,
                uv_scale=uv_scale,
                texture=texture,
                color=color if 'color' in entry else (0.24, 0.54, 0.25, 1.0),
            )
            if solid:
                hr = r * 0.75
                boxes.append((-hr, 0.0, -hr, hr, h * 0.85, hr))
            return model, boxes

        if kind == 'grass':
            w = float(entry.get('width', 0.65))
            h = float(entry.get('height', 0.36))
            raw_dry = entry.get('dry_color', (0.72, 0.60, 0.26, 1.0))
            dry_col = (
                float(raw_dry[0]),
                float(raw_dry[1]),
                float(raw_dry[2]),
                float(raw_dry[3]) if len(raw_dry) >= 4 else 1.0,
            )
            model = cls.grass(
                w,
                h,
                blades=int(entry.get('blades', 16)),
                blade_width=float(entry.get('blade_width', 0.015)),
                seed=int(entry.get('seed', 13)),
                mode=str(entry.get('mode', 'textured' if texture is not None else 'shader')),
                dryness=float(entry.get('dryness', 0.0)),
                dry_color=dry_col,
                wind_strength=float(entry.get('wind_strength', 0.11)),
                shader=shader,
                texture=texture,
                color=color if 'color' in entry else (0.28, 0.62, 0.26, 1.0),
            )
            return model, boxes

        if kind in ('grass_patch', 'meadow'):
            r = float(entry.get('radius', 3.5))
            raw_cnt = entry.get('count')
            cnt = int(raw_cnt) if raw_cnt is not None else None
            raw_dry = entry.get('dry_color', (0.72, 0.60, 0.26, 1.0))
            dry_col = (
                float(raw_dry[0]),
                float(raw_dry[1]),
                float(raw_dry[2]),
                float(raw_dry[3]) if len(raw_dry) >= 4 else 1.0,
            )
            base_dens = float(entry.get('density', 140.0))
            base_bw = float(entry.get('blade_width', 0.015))
            tuft_w = float(entry.get('tuft_width', entry.get('width', 0.55)))
            tuft_h = float(entry.get('tuft_height', entry.get('height', 0.36)))
            n_blades = int(entry.get('blades', 14))
            seed = int(entry.get('seed', 21))
            mode = str(entry.get('mode', 'textured' if texture is not None else 'shader'))
            dryness = float(entry.get('dryness', 0.0))
            wind_str = float(entry.get('wind_strength', 0.11))
            use_inst = bool(entry.get('use_instancing', True))
            grass_col = color if 'color' in entry else (0.28, 0.62, 0.26, 1.0)

            model = cls.grass_patch(
                r,
                cnt,
                density=base_dens,
                blade_width=base_bw,
                tuft_width=tuft_w,
                tuft_height=tuft_h,
                blades=n_blades,
                seed=seed,
                mode=mode,
                dryness=dryness,
                dry_color=dry_col,
                wind_strength=wind_str,
                shader=shader,
                texture=texture,
                surface_sampler=surface_sampler,
                use_instancing=use_inst,
                color=grass_col,
            )

            # Автоматические LOD-уровни только для крупных полян (radius >= 12.0 или явный lods: true)
            if bool(entry.get('lods', r >= 12.0)):
                d1, d2 = entry.get('lod_distances', (32.0, 62.0))
                max_dist = entry.get('max_draw_distance', 105.0)

                lod1 = cls.grass_patch(
                    r,
                    cnt,
                    density=max(12.0, base_dens * 0.50),
                    blade_width=base_bw * 1.45,
                    tuft_width=tuft_w,
                    tuft_height=tuft_h,
                    blades=n_blades,
                    seed=seed,
                    mode=mode,
                    dryness=dryness,
                    dry_color=dry_col,
                    wind_strength=wind_str,
                    shader=shader,
                    texture=texture,
                    surface_sampler=surface_sampler,
                    use_instancing=use_inst,
                    color=grass_col,
                )
                lod2 = cls.grass_patch(
                    r,
                    cnt,
                    density=max(8.0, base_dens * 0.22),
                    blade_width=base_bw * 2.1,
                    tuft_width=tuft_w,
                    tuft_height=tuft_h,
                    blades=n_blades,
                    seed=seed,
                    mode=mode,
                    dryness=dryness,
                    dry_color=dry_col,
                    wind_strength=wind_str,
                    shader=shader,
                    texture=texture,
                    surface_sampler=surface_sampler,
                    use_instancing=use_inst,
                    color=grass_col,
                )
                model.lods = [(float(d1), lod1), (float(d2), lod2)]
                if max_dist is not None:
                    model.max_draw_distance = float(max_dist)

            return model, boxes

        return None, []

