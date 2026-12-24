from __future__ import annotations

from graphic_kit.g3d.factories.base_model_factory import AABB3D, BaseModelFactory, RGBA
from graphic_kit.g3d.factories.foliage.curved_trees import build_curved_tree
from graphic_kit.g3d.m3d.model import Model
from graphic_kit.textures.texture import Texture


def _parse_crop(raw: object) -> tuple[float, float]:
    if isinstance(raw, (list, tuple)) and len(raw) >= 2:
        return (float(raw[0]), float(raw[1]))
    return (0.0, 1.0)


class TreeFactory(BaseModelFactory):
    """Thin facade factory for curved/branched 3D trees with crossed-card crowns."""

    @classmethod
    def build(cls, **kwargs) -> Model:
        return build_curved_tree(**kwargs)

    @classmethod
    def build_entry(
        cls,
        entry: dict,
        *,
        texture: Texture | None = None,
        bark_texture: Texture | None = None,
        color: RGBA = (1.0, 1.0, 1.0, 1.0),
        **kwargs,
    ) -> tuple[Model | None, list[AABB3D]]:
        """Build a curved/textured 3D tree Model and its trunk AABB collider from a manifest entry."""
        h = float(entry.get('height', 4.8))
        tr = float(entry.get('trunk_radius', 0.22))
        solid = bool(entry.get('solid', True))

        model = cls.build(
            crown_texture=texture,
            bark_texture=bark_texture,
            crown_crop_x=_parse_crop(entry.get('crown_crop_x')),
            crown_crop_y=_parse_crop(entry.get('crown_crop_y')),
            bark_crop_x=_parse_crop(entry.get('bark_crop_x')),
            bark_crop_y=_parse_crop(entry.get('bark_crop_y')),
            height=h,
            trunk_radius=tr,
            crown_radius=float(entry.get('crown_radius', 1.8)),
            bend=float(entry.get('bend', 0.25)),
            bend_angle=float(entry.get('bend_angle', 0.0)),
            branches=int(entry.get('branches', 2)),
            planes=int(entry.get('planes', 4)),
            trunk_color=color,
            crown_color=color,
        )
        boxes = [(-tr, 0.0, -tr, tr, h * 0.48, tr)] if solid else []
        return model, boxes
