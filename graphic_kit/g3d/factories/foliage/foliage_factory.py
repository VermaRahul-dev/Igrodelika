from __future__ import annotations

from graphic_kit.g3d.factories.base_model_factory import AABB3D, BaseModelFactory, RGBA
from graphic_kit.g3d.factories.foliage.plants import build_bush, build_grass, build_tree
from graphic_kit.g3d.m3d.model import Model
from graphic_kit.textures.texture import Texture


class FoliageFactory(BaseModelFactory):
    """Thin facade factory for procedural trees, bushes, and grass clusters."""

    @classmethod
    def tree(cls, height: float = 4.5, **kwargs) -> Model:
        return build_tree(height, **kwargs)

    @classmethod
    def bush(cls, radius: float = 0.75, height: float = 0.9, **kwargs) -> Model:
        return build_bush(radius, height, **kwargs)

    @classmethod
    def grass(cls, width: float = 0.8, height: float = 0.45, **kwargs) -> Model:
        return build_grass(width, height, **kwargs)

    @classmethod
    def build_entry(
        cls,
        entry: dict,
        *,
        texture: Texture | None = None,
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
                r, h,
                uv_scale=uv_scale,
                texture=texture,
                color=color if 'color' in entry else (0.24, 0.54, 0.25, 1.0),
            )
            if solid:
                hr = r * 0.75
                boxes.append((-hr, 0.0, -hr, hr, h * 0.85, hr))
            return model, boxes

        if kind == 'grass':
            w = float(entry.get('width', 0.8))
            h = float(entry.get('height', 0.45))
            model = cls.grass(
                w, h,
                texture=texture,
                color=color if 'color' in entry else (0.28, 0.62, 0.26, 1.0),
            )
            return model, boxes

        return None, []
