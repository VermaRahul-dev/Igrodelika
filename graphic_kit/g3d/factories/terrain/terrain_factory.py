from __future__ import annotations

from graphic_kit.g3d.factories.base_model_factory import AABB3D, BaseModelFactory, RGBA
from graphic_kit.g3d.factories.terrain.landforms import build_mountain, build_rock
from graphic_kit.g3d.factories.terrain.surfaces import build_ground_disk, build_road, build_water
from graphic_kit.g3d.m3d.model import Model
from graphic_kit.textures.texture import Texture


class TerrainFactory(BaseModelFactory):
    """Thin facade factory for outdoor terrain: roads, water, ground disks, rocks, and mountains."""

    @classmethod
    def road(cls, width: float = 6.0, length: float = 20.0, **kwargs) -> Model:
        return build_road(width, length, **kwargs)

    @classmethod
    def water(cls, width: float = 4.0, depth: float = 4.0, **kwargs) -> Model:
        return build_water(width, depth, **kwargs)

    @classmethod
    def ground_disk(cls, radius: float = 120.0, **kwargs) -> Model:
        return build_ground_disk(radius, **kwargs)

    @classmethod
    def rock(cls, radius: float = 0.8, **kwargs) -> Model:
        return build_rock(radius, **kwargs)

    @classmethod
    def mountain(cls, width: float = 16.0, height: float = 8.0, depth: float = 16.0, **kwargs) -> Model:
        return build_mountain(width, height, depth, **kwargs)

    @classmethod
    def build_entry(
        cls,
        entry: dict,
        *,
        texture: Texture | None = None,
        color: RGBA = (1.0, 1.0, 1.0, 1.0),
        **kwargs,
    ) -> tuple[Model | None, list[AABB3D]]:
        """Build a procedural terrain/outdoor Model and its local AABB collider boxes."""
        kind = str(entry.get('type', 'rock')).strip().lower()
        uv_scale = float(entry.get('uv_scale', 0.25))
        solid = bool(entry.get('solid', kind in ('rock', 'boulder', 'mountain', 'cliff')))
        boxes: list[AABB3D] = []

        if kind == 'road':
            w = float(entry.get('width', 6.0))
            length = float(entry.get('length', entry.get('depth', 20.0)))
            model = cls.road(
                w, length,
                curb_width=float(entry.get('curb_width', 0.3)),
                curb_height=float(entry.get('curb_height', 0.12)),
                uv_scale=uv_scale, texture=texture, color=color,
            )
            return model, boxes

        if kind == 'water':
            w = float(entry.get('width', 4.0))
            d = float(entry.get('depth', 4.0))
            model = cls.water(w, d, uv_scale=uv_scale, texture=texture, color=color)
            if solid:
                boxes.append((-w * 0.5, -0.2, -d * 0.5, w * 0.5, 0.05, d * 0.5))
            return model, boxes

        if kind in ('ground', 'ground_disk'):
            r = float(entry.get('radius', 120.0))
            y_off = float(entry.get('y_offset', entry.get('y', -0.01)))
            model = cls.ground_disk(
                r,
                y=y_off,
                uv_scale=float(entry.get('uv_scale', 0.05)),
                texture=texture,
                color=color,
            )
            return model, boxes

        if kind in ('rock', 'boulder'):
            r = float(entry.get('radius', 0.8))
            model = cls.rock(
                r,
                subdivisions=int(entry.get('subdivisions', 2)),
                roughness=float(entry.get('roughness', 0.25)),
                seed=int(entry.get('seed', 42)),
                uv_scale=uv_scale, texture=texture, color=color,
            )
            if solid:
                hr = r * 0.85
                boxes.append((-hr, -hr * 0.78, -hr, hr, hr * 0.78, hr))
            return model, boxes

        if kind in ('mountain', 'cliff', 'hill'):
            w = float(entry.get('width', 16.0))
            h = float(entry.get('height', 8.0))
            d = float(entry.get('depth', 16.0))
            model = cls.mountain(
                w, h, d,
                segments=int(entry.get('segments', 12)),
                seed=int(entry.get('seed', 7)),
                uv_scale=uv_scale, texture=texture, color=color,
            )
            if solid:
                boxes.append((-w * 0.35, 0.0, -d * 0.35, w * 0.35, h * 0.65, d * 0.35))
            return model, boxes

        return None, []
