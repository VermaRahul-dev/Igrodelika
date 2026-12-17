from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from ..layer.layer_rule import LayerRule
from ..layer.map_layers import TileMapLayersMixin
from .map_fog import TileMapFogMixin
from .map_navigation import TileMapNavigationMixin
from ..layer.visual_layer import VisualLayer


class TileMap(TileMapLayersMixin, TileMapNavigationMixin, TileMapFogMixin):
    """2D NumPy-backed tile map with multi-domain navigation, LOS fog, and hazard grids."""

    def __init__(
        self,
        rows: int,
        cols: int,
        *,
        fog_enabled: bool = False,
        hazards_enabled: bool = True,
        default_move_cost: float | None = 1.0,
    ) -> None:
        """Initialize a 2D map of shape ``(rows, cols)`` with optional fog, hazards, and domains."""
        if rows <= 0 or cols <= 0:
            raise ValueError(f'Map dimensions must be positive, got ({rows}, {cols})')

        self._rows = int(rows)
        self._cols = int(cols)
        self._packed_cols = (self._cols + 7) // 8

        # Visual tile layers (VisualLayer) rendered in z_index order
        self.visual_layers: dict[str, VisualLayer] = {}
        self.visual_version: int = 0

        # Bundle tileset themes & active theme name
        self.tilesets: dict[str, dict[str, Any]] = {}
        self.active_tileset: str | None = None

        # Non-rendered simulation arrays ('height', 'slope_mask', 'hazard_*')
        self.data_layers: dict[str, np.ndarray] = {}

        # Bit-packed boolean grids (8 cells per byte)
        self.bit_layers: dict[str, np.ndarray] = {}

        # Traversal cost matrices per movement domain ('ground', 'naval', 'submarine', 'air')
        self.move_cost_layers: dict[str, np.ndarray] = {}
        self._default_move_cost: float = (
            float(default_move_cost) if default_move_cost is not None else 1.0
        )
        if default_move_cost is not None:
            self.add_movement_domain('ground', default_cost=default_move_cost)

        # Core navigation & visibility bitmasks
        self.add_bit_layer('collision')
        self.add_bit_layer('air_collision')
        self.add_bit_layer('ramps')
        self.add_bit_layer('vision_block')

        # 3-state Fog of War per team (0=UNEXPLORED, 1=EXPLORED, 2=VISIBLE)
        self.fog_enabled = bool(fog_enabled)
        self.fog_layers: dict[int | str, np.ndarray] = {}
        if self.fog_enabled:
            self.fog_layers[1] = np.zeros((self._rows, self._cols), dtype=np.uint8)

        # Dynamic hazard grids (poison, fire, smoke, acid)
        self.hazards_enabled = bool(hazards_enabled)
        if self.hazards_enabled:
            self.data_layers['hazard_type'] = np.zeros((self._rows, self._cols), dtype=np.uint8)
            self.data_layers['hazard_ttl'] = np.zeros((self._rows, self._cols), dtype=np.uint8)
            self.data_layers['hazard_power'] = np.zeros((self._rows, self._cols), dtype=np.uint8)

    # ------------------------------------------------------------------ #
    #  Declarative Factory
    # ------------------------------------------------------------------ #

    @classmethod
    def from_manifest(cls, manifest: dict[str, Any], **overrides: Any) -> TileMap:
        """Build a ``TileMap`` with layers, initial grids, and tilesets from a manifest dict."""
        raw = manifest.get('world', manifest) if isinstance(manifest, dict) else {}
        cfg: dict[str, Any] = dict(raw) if isinstance(raw, dict) else {}
        cfg.update(overrides)

        rows = int(cfg.get('rows', 10))
        cols = int(cfg.get('cols', 10))

        tmap = cls(
            rows=rows,
            cols=cols,
            fog_enabled=bool(cfg.get('fog_enabled', False)),
            hazards_enabled=bool(cfg.get('hazards_enabled', False)),
            default_move_cost=cfg.get('default_move_cost', 1.0),
        )

        # 1. Сохраняем темы тайлсетов бандла
        raw_tilesets = cfg.get('tilesets')
        if isinstance(raw_tilesets, dict):
            tmap.tilesets = dict(raw_tilesets)

        # 2. Регистрируем визуальные слои и заполняем стартовые матрицы
        layers_cfg = cfg.get('layers')
        if isinstance(layers_cfg, dict):
            for layer_name, lcfg in layers_cfg.items():
                if not isinstance(lcfg, dict):
                    continue
                lname = str(layer_name)
                tmap.add_visual_layer(
                    lname,
                    z_index=int(lcfg.get('z_index', 0)),
                    default=int(lcfg.get('default', 0)),
                    visible=bool(lcfg.get('visible', True)),
                    blocks_move=bool(lcfg.get('blocks_move', False)),
                    blocks_vision=bool(lcfg.get('blocks_vision', False)),
                    move_costs=lcfg.get('move_costs'),
                    domain=str(lcfg.get('domain', 'ground')),
                    shader=lcfg.get('shader'),
                )

                grid = lcfg.get('grid') if 'grid' in lcfg else lcfg.get('data')
                if isinstance(grid, list):
                    for r, row_vals in enumerate(grid):
                        if r >= rows or not isinstance(row_vals, (list, tuple)):
                            continue
                        for c, val in enumerate(row_vals):
                            if c >= cols:
                                continue
                            tmap.set_tile(lname, r, c, val)

        # 3. Применяем основной тайлсет и точечные переопределения слоёв
        tmap.apply_tileset_spec(cfg)

        if isinstance(layers_cfg, dict):
            for layer_name, lcfg in layers_cfg.items():
                if not isinstance(lcfg, dict):
                    continue
                ts_ref = lcfg.get('tileset')
                if ts_ref is not None and str(ts_ref) in tmap.tilesets:
                    ts_spec = tmap.tilesets[str(ts_ref)]
                    layer_tiles = ts_spec.get('layers', {}).get(str(layer_name))
                    if isinstance(layer_tiles, dict):
                        tmap.set_layer_tileset(
                            str(layer_name),
                            {int(tid): val for tid, val in layer_tiles.items()},
                        )

        return tmap

    # ------------------------------------------------------------------ #
    #  Dimensions & Bounds
    # ------------------------------------------------------------------ #

    @property
    def rows(self) -> int:
        """Total number of map rows (Y axis)."""
        return self._rows

    @property
    def cols(self) -> int:
        """Total number of map columns (X axis)."""
        return self._cols

    @property
    def shape(self) -> tuple[int, int]:
        """Grid shape as ``(rows, cols)``."""
        return (self._rows, self._cols)

    def in_bounds(self, row: int, col: int) -> bool:
        """Return ``True`` if ``(row, col)`` lies inside map boundaries."""
        return 0 <= row < self._rows and 0 <= col < self._cols

    def clamp_rect(
        self,
        r0: int,
        c0: int,
        r1: int,
        c1: int,
    ) -> tuple[int, int, int, int] | None:
        """Normalize and clamp an inclusive grid rectangle, or ``None`` if empty."""
        min_r = max(0, min(r0, r1))
        max_r = min(self._rows - 1, max(r0, r1))
        min_c = max(0, min(c0, c1))
        max_c = min(self._cols - 1, max(c0, c1))
        if min_r > max_r or min_c > max_c:
            return None
        return (min_r, min_c, max_r, max_c)

    # ------------------------------------------------------------------ #
    #  Viewport Zero-Copy Slicing, Hazards & Cloning
    # ------------------------------------------------------------------ #

    def get_visible_visual_slices(
        self,
        r_min: int,
        c_min: int,
        r_max: int,
        c_max: int,
    ) -> tuple[tuple[int, int, int, int], list[tuple[str, np.ndarray]]]:
        """Return clamped bounds and z-ordered zero-copy views for visible visual layers."""
        bounds = self.clamp_rect(r_min, c_min, r_max, c_max)
        if bounds is None:
            return (0, 0, -1, -1), []
        min_r, min_c, max_r, max_c = bounds
        ordered_views = [
            (name, self.visual_layers[name].data[min_r : max_r + 1, min_c : max_c + 1])
            for name in self.get_ordered_visual_layer_names()
            if self.visual_layers[name].visible
        ]
        return bounds, ordered_views

    def get_visible_data_slices(
        self,
        r_min: int,
        c_min: int,
        r_max: int,
        c_max: int,
    ) -> tuple[tuple[int, int, int, int], dict[str, np.ndarray]]:
        """Return clamped bounds and zero-copy views for simulation data layers."""
        bounds = self.clamp_rect(r_min, c_min, r_max, c_max)
        if bounds is None:
            return (0, 0, -1, -1), {}
        min_r, min_c, max_r, max_c = bounds
        views = {
            name: arr[min_r : max_r + 1, min_c : max_c + 1]
            for name, arr in self.data_layers.items()
        }
        return bounds, views

    def apply_hazard_rect(
        self,
        r0: int,
        c0: int,
        r1: int,
        c1: int,
        *,
        hazard_type: int,
        ttl: int,
        power: int = 128,
    ) -> None:
        """Apply or reinforce a hazard zone over an inclusive rectangle."""
        if not self.hazards_enabled:
            return
        bounds = self.clamp_rect(r0, c0, r1, c1)
        if bounds is None:
            return
        min_r, min_c, max_r, max_c = bounds
        r_slice = slice(min_r, max_r + 1)
        c_slice = slice(min_c, max_c + 1)

        h_type = self.data_layers['hazard_type'][r_slice, c_slice]
        h_ttl = self.data_layers['hazard_ttl'][r_slice, c_slice]
        h_pow = self.data_layers['hazard_power'][r_slice, c_slice]

        h_type[:] = np.uint8(hazard_type)
        np.maximum(h_ttl, np.uint8(min(255, max(0, ttl))), out=h_ttl)
        np.maximum(h_pow, np.uint8(min(255, max(1, power))), out=h_pow)

    def clone_with_size(self, rows: int, cols: int) -> TileMap:
        """Создать чистую копию карты размером (rows, cols) с теми же слоями, правилами и tileset."""
        new_map = TileMap(
            rows=rows,
            cols=cols,
            fog_enabled=self.fog_enabled,
            hazards_enabled=self.hazards_enabled,
            default_move_cost=self._default_move_cost,
        )
        new_map.tilesets = dict(self.tilesets)
        new_map.active_tileset = self.active_tileset

        for domain in self.move_cost_layers:
            if domain not in new_map.move_cost_layers:
                new_map.add_movement_domain(domain, default_cost=self._default_move_cost)

        for name in self.get_ordered_visual_layer_names():
            vlayer = self.visual_layers[name]
            rule = vlayer.rule
            new_map.add_visual_layer(
                name=name,
                visible=vlayer.visible,
                z_index=vlayer.z_index,
                dtype=vlayer.data.dtype,
                default=vlayer.default,
                shader=vlayer.shader,
                blocks_move=rule.blocks_move,
                blocks_vision=rule.blocks_vision,
                move_costs=dict(rule.move_costs),
                domain=rule.domain,
                tileset=dict(rule.tileset),
            )

        for name, arr in self.data_layers.items():
            if not name.startswith('hazard_'):
                new_map.add_data_layer(name, dtype=arr.dtype, default=0)

        return new_map

    # ------------------------------------------------------------------ #
    #  Serialization (.npz)
    # ------------------------------------------------------------------ #

    def save(self, path: str | Path) -> None:
        """Save visual layers, tilesets, z-indices, data layers, bitmasks, and domain costs to ``.npz``."""
        vis_names = list(self.visual_layers.keys())
        vis_z = [self.visual_layers[name].z_index for name in vis_names]
        vis_visible = [int(self.visual_layers[name].visible) for name in vis_names]

        tilesets_serializable: dict[str, dict[str, Any]] = {}
        for name, vlayer in self.visual_layers.items():
            if vlayer.rule.tileset:
                try:
                    layer_ts = {str(k): v for k, v in vlayer.rule.tileset.items()}
                    json.dumps(layer_ts)
                    tilesets_serializable[name] = layer_ts
                except TypeError:
                    pass

        payload: dict[str, np.ndarray] = {
            '__meta_shape__': np.array([self._rows, self._cols], dtype=np.int32),
            '__meta_flags__': np.array(
                [int(self.fog_enabled), int(self.hazards_enabled)], dtype=np.uint8
            ),
            '__vis_names__': np.array(vis_names, dtype='<U64'),
            '__vis_z__': np.array(vis_z, dtype=np.int32),
            '__vis_visible__': np.array(vis_visible, dtype=np.uint8),
            '__vis_tilesets__': np.array(json.dumps(tilesets_serializable)),
        }
        for name, vlayer in self.visual_layers.items():
            payload[f'vis:{name}'] = vlayer.data
        for name, arr in self.data_layers.items():
            payload[f'data:{name}'] = arr
        for name, arr in self.bit_layers.items():
            payload[f'bit:{name}'] = arr
        for domain, arr in self.move_cost_layers.items():
            payload[f'cost:{domain}'] = arr
        np.savez_compressed(path, **payload)

    @classmethod
    def load(cls, path: str | Path) -> TileMap:
        """Restore a ``TileMap`` instance from a compressed ``.npz`` archive."""
        with np.load(path, allow_pickle=False) as data:
            rows, cols = (int(x) for x in data['__meta_shape__'])
            fog_flag, hazard_flag = (bool(x) for x in data['__meta_flags__'])

            tile_map = cls(
                rows,
                cols,
                fog_enabled=fog_flag,
                hazards_enabled=hazard_flag,
                default_move_cost=None,
            )

            vis_names = [str(x) for x in data['__vis_names__']]
            vis_z = [int(x) for x in data['__vis_z__']]
            vis_visible = (
                [bool(x) for x in data['__vis_visible__']]
                if '__vis_visible__' in data.files
                else [True] * len(vis_names)
            )
            for name, z, vis in zip(vis_names, vis_z, vis_visible):
                tile_map.visual_layers[name] = VisualLayer(
                    name=name,
                    data=data[f'vis:{name}'],
                    z_index=z,
                    visible=vis,
                    tileset_version=1,
                    rule=LayerRule(),
                )

            for key in data.files:
                if key.startswith('data:'):
                    tile_map.data_layers[key[5:]] = data[key]
                elif key.startswith('bit:'):
                    tile_map.bit_layers[key[4:]] = data[key]
                elif key.startswith('cost:'):
                    tile_map.move_cost_layers[key[5:]] = data[key].astype(np.float32)

            if '__vis_tilesets__' in data.files:
                raw_ts = json.loads(str(data['__vis_tilesets__'].item()))
                for name, ts_dict in raw_ts.items():
                    if name in tile_map.visual_layers:
                        tile_map.set_layer_tileset(
                            name, {int(k): v for k, v in ts_dict.items()}
                        )

        return tile_map
