from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .layer_rule import LayerRule


@dataclass(slots=True)
class VisualLayer:
    """A single renderable tile layer of a ``TileMap``.

    A ``VisualLayer`` bundles the tile grid, its render metadata (z-order,
    visibility, tileset revision) and the gameplay rules that belong to it.
    It is a pure engine-level abstraction: game-specific layer names
    (``board``, ``icons``, ``terrain``, …) are supplied by the world config
    and are not known to this class.

    Composition note: gameplay rules live in ``rule: LayerRule`` and are
    *owned* by the layer, not inherited from it. Rendering concerns (``data``,
    ``z_index``, ``visible``) and simulation concerns (``rule``) stay in
    separate objects so a hidden layer still blocks movement/vision unless
    its rule says otherwise.
    """

    #: Unique identifier of the layer inside ``TileMap.visual_layers``.
    #: Used by API calls such as ``get_tile(name, r, c)``,
    #: ``set_layer_visible(name, ...)`` and ``get_ordered_visual_layer_names()``.
    #: Comes from the ``layers`` section of the world JSON (e.g. ``"board"``,
    #: ``"icons"``, ``"terrain"``). Stored explicitly even though it equals the
    #: dict key, so the layer can be passed around without the ``(name, layer)``
    #: pair. Must be unique within a single map.
    name: str

    #: Dense 2D tile array of shape ``(rows, cols)``, dtype usually ``np.uint16``.
    #: This is the actual payload that is rendered and mutated by
    #: ``set_tile`` / ``set_cells`` / ``fill_rect`` / ``clear_layer``.
    #: Validated in ``__post_init__`` to be a 2D ``np.ndarray``.
    data: np.ndarray

    #: Render order. Higher values draw on top of lower ones.
    #: ``get_ordered_visual_layer_names`` sorts by ``(z_index, name)`` so the
    #: order is deterministic even when two layers share the same ``z_index``.
    z_index: int = 0

    #: Default fill value used when resetting the layer via ``clear()``.
    default: int = 0

    #: Whether the layer is rendered at all. Per-layer flag (NOT per-cell —
    #: per-cell visibility is the fog-of-war subsystem, which lives in
    #: ``TileMap.fog_layers``). Does not affect gameplay: a hidden layer still
    #: blocks movement/vision if its ``rule`` says so. Toggled via
    #: ``set_layer_visible`` with ``visual_version += 1`` to invalidate caches.
    visible: bool = True

    #: Revision counter of the layer's tileset. Incremented by
    #: ``set_tileset`` and consumed by the renderer to invalidate its
    #: tile cache. Replaces the old ``_tileset_version[name]`` dict entry.
    tileset_version: int = 1

    #: Gameplay rules attached to the layer: ``blocks_move``, ``blocks_vision``,
    #: ``move_costs``, ``domain`` and ``tileset``. Kept as a separate
    #: ``LayerRule`` object (composition, not inheritance) so simulation rules
    #: and render metadata never mix. May be an empty ``LayerRule`` for purely
    #: visual layers such as ``decorations`` or ``roads`` without collisions.
    #:
    #: Note: ``rule.domain`` (``ground`` / ``air`` / ``water`` / …) is a
    #: *movement domain* — a gameplay category — and is unrelated to ``name``,
    #: which identifies the layer itself. A single layer may contribute rules
    #: to several domains at once via multi-domain ``move_costs`` in its tileset.
    rule: LayerRule = field(default_factory=LayerRule)

    shader: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.data, np.ndarray):
            raise TypeError('VisualLayer.data must be a numpy array')
        if self.data.ndim != 2:
            raise ValueError('VisualLayer.data must be 2D (rows, cols)')
        self.z_index = int(self.z_index)
        self.default = int(self.default)
        self.visible = bool(self.visible)
        self.tileset_version = int(self.tileset_version)

    @property
    def shape(self) -> tuple[int, int]:
        return (int(self.data.shape[0]), int(self.data.shape[1]))

    @property
    def rows(self) -> int:
        return int(self.data.shape[0])

    @property
    def cols(self) -> int:
        return int(self.data.shape[1])

    def set_tileset(self, tiles: dict[int, Any]) -> None:
        """Replace layer tileset mapping and bump ``tileset_version``."""
        self.rule.tileset = dict(tiles)
        self.tileset_version += 1

    def clear(self, value: int | None = None) -> None:
        """Fill the entire layer grid with ``value`` (or ``self.default``)."""
        fill_val = self.default if value is None else int(value)
        self.data.fill(fill_val)
