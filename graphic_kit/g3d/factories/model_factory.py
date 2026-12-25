from __future__ import annotations

from graphic_kit.g3d.factories.architecture.architecture_factory import ArchitectureFactory
from graphic_kit.g3d.factories.base_model_factory import AABB3D, BaseModelFactory, RGBA
from graphic_kit.g3d.factories.foliage.foliage_factory import FoliageFactory
from graphic_kit.g3d.factories.foliage.tree_factory import TreeFactory
from graphic_kit.g3d.factories.sky_factory import SkyFactory
from graphic_kit.g3d.factories.terrain.terrain_factory import TerrainFactory
from graphic_kit.g3d.m3d.model import Model
from graphic_kit.shaders.shader import ShaderAsset
from graphic_kit.textures.texture import Texture


class ModelFactory(BaseModelFactory):
    """
    Unified facade factory for 2D/3D procedural `Model` templates with shared `Mesh` caching.
    Delegates domain-specific construction via `**kwargs` to domain sub-factories.
    """

    _DISPATCH_TABLE: dict[str, type[BaseModelFactory]] = {
        # Ландшафт и поверхности
        'road': TerrainFactory,
        'water': TerrainFactory,
        'ground': TerrainFactory,
        'ground_disk': TerrainFactory,
        'rock': TerrainFactory,
        'boulder': TerrainFactory,
        'mountain': TerrainFactory,
        'cliff': TerrainFactory,
        'hill': TerrainFactory,
        # Растительность и трава
        'tree': FoliageFactory,
        'bush': FoliageFactory,
        'grass': FoliageFactory,
        'grass_patch': FoliageFactory,
        'meadow': FoliageFactory,
        # Изогнутые/атласные деревья
        'atlas_tree': TreeFactory,
        'sprite_tree': TreeFactory,
        'textured_tree': TreeFactory,
        # Небо
        'sky_dome': SkyFactory,
    }

    # ------------------------------------------------------------------ #
    #  2D & Core 3D Aliases
    # ------------------------------------------------------------------ #

    @classmethod
    def sprite(cls, width: float = 1.0, height: float = 1.0, **kwargs) -> Model:
        kwargs.setdefault('name', 'sprite')
        return cls.rectangle(width, height, **kwargs)

    @classmethod
    def door(
        cls,
        width: float = 1.0,
        height: float = 2.1,
        thickness: float = 0.08,
        **kwargs,
    ) -> Model:
        kwargs.setdefault('pivot', 'bottom')
        kwargs.setdefault('color', (0.55, 0.35, 0.18, 1.0))
        kwargs.setdefault('name', 'door')
        return cls.box(width, height, thickness, **kwargs)

    # ------------------------------------------------------------------ #
    #  Architecture Facade -> ArchitectureFactory
    # ------------------------------------------------------------------ #

    @classmethod
    def plane(cls, width: float = 1.0, height: float = 1.0, **kwargs) -> Model:
        return ArchitectureFactory.plane(width, height, **kwargs)

    @classmethod
    def wall_with_door(
        cls,
        width: float = 8.0,
        height: float = 3.0,
        door_width: float = 2.4,
        door_height: float = 2.2,
        **kwargs,
    ) -> Model:
        return ArchitectureFactory.wall_with_door(width, height, door_width, door_height, **kwargs)

    @classmethod
    def wall_with_window(
        cls,
        width: float = 8.0,
        height: float = 3.0,
        window_width: float = 2.0,
        window_height: float = 1.2,
        **kwargs,
    ) -> Model:
        return ArchitectureFactory.wall_with_window(width, height, window_width, window_height, **kwargs)

    @classmethod
    def stairs(
        cls,
        width: float = 2.0,
        height: float = 1.5,
        depth: float = 3.0,
        steps: int = 8,
        **kwargs,
    ) -> Model:
        return ArchitectureFactory.stairs(width, height, depth, steps, **kwargs)

    # ------------------------------------------------------------------ #
    #  Terrain, Foliage & Sky Facade
    # ------------------------------------------------------------------ #

    @classmethod
    def ground_disk(cls, radius: float = 120.0, **kwargs) -> Model:
        return TerrainFactory.ground_disk(radius, **kwargs)

    @classmethod
    def grass_patch(cls, radius: float = 3.5, count: int | None = None, **kwargs) -> Model:
        return FoliageFactory.grass_patch(radius, count, **kwargs)

    @classmethod
    def sky_dome(cls, **kwargs) -> Model:
        return SkyFactory.sky_dome(**kwargs)

    # ------------------------------------------------------------------ #
    #  Declarative Manifest Dispatcher
    # ------------------------------------------------------------------ #

    @classmethod
    def build_geometry(
        cls,
        entry: dict,
        *,
        texture: Texture | None = None,
        bark_texture: Texture | None = None,
        shader: ShaderAsset | None = None,
        surface_sampler: Any = None,
        color: RGBA = (1.0, 1.0, 1.0, 1.0),
    ) -> tuple[Model | None, list[AABB3D]]:
        """Dispatch a declarative geometry specification to the appropriate domain factory."""
        kind = str(entry.get('type', 'wall')).strip().lower()

        if kind == 'box':
            raw_size = entry.get('size')
            if isinstance(raw_size, (list, tuple)) and len(raw_size) >= 3:
                w, h, d = float(raw_size[0]), float(raw_size[1]), float(raw_size[2])
            else:
                w = float(entry.get('width', 1.0))
                h = float(entry.get('height', 1.0))
                d = float(entry.get('depth', 1.0))
            pivot = str(entry.get('pivot', 'center'))
            uv_scale = float(entry.get('uv_scale', 0.5))
            solid = bool(entry.get('solid', True))
            model = cls.box(w, h, d, pivot=pivot, uv_scale=uv_scale, texture=texture, shader=shader, color=color)
            y0, y1 = (0.0, h) if pivot == 'bottom' else (-h * 0.5, h * 0.5)
            boxes = [(-w * 0.5, y0, -d * 0.5, w * 0.5, y1, d * 0.5)] if solid else []
            return model, boxes

        factory = cls._DISPATCH_TABLE.get(kind, ArchitectureFactory)
        return factory.build_entry(
            entry,
            texture=texture,
            bark_texture=bark_texture,
            shader=shader,
            surface_sampler=surface_sampler,
            color=color,
        )

