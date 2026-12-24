from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from ..graphic3d import Graphic3D, Node3DHandle


@dataclass(slots=True)
class _LodVariant:
    model: Any
    nodes: list[Node3DHandle] = field(default_factory=list)


@dataclass(slots=True)
class _LodGroup:
    base_model: Any
    pos: tuple[float, float, float]
    rot_y: float
    scale: float
    offset: tuple[float, float, float]
    variants: list[_LodVariant]
    active_model: Any = None


class SceneLodManager:
    """Switches static model LODs in-place via node scale without rebuilding OpenGL meshes."""

    def __init__(self, update_threshold: float = 1.5) -> None:
        self._groups: list[_LodGroup] = []
        self._last_cam: tuple[float, float, float] | None = None
        self._threshold_sq: float = float(update_threshold) ** 2

    def clear(self) -> None:
        self._groups.clear()
        self._last_cam = None

    @staticmethod
    def _effective_dist(
        model: Any,
        pos: tuple[float, float, float],
        cam_pos: tuple[float, float, float],
    ) -> float:
        raw_dist = math.dist(pos, cam_pos)
        radius = float(getattr(model, 'culling_radius', 0.0) or 0.0)
        return max(0.0, raw_dist - radius * 0.75)

    def register_group(
        self,
        base_model: Any,
        pos: tuple[float, float, float],
        scale: float,
        rot_y: float,
        offset: tuple[float, float, float],
        cam_pos: tuple[float, float, float],
    ) -> list[tuple[Any, bool]]:
        """Return list of (lod_model, is_initially_active) to emit into Graphic3D once."""
        lods_list = getattr(base_model, 'lods', None) or []
        max_dist = getattr(base_model, 'max_draw_distance', None)
        if not lods_list and max_dist is None:
            return [(base_model, True)]

        unique_models: list[Any] = [base_model]
        for _, m in lods_list:
            if m is not None and m not in unique_models:
                unique_models.append(m)

        dist = self._effective_dist(base_model, pos, cam_pos)
        active = base_model.get_lod(dist)

        variants = [_LodVariant(model=m) for m in unique_models]
        self._groups.append(
            _LodGroup(
                base_model=base_model,
                pos=pos,
                rot_y=rot_y,
                scale=scale,
                offset=offset,
                variants=variants,
                active_model=active,
            )
        )
        return [(m, m is active) for m in unique_models]

    def attach_node(self, base_model: Any, variant_model: Any, node: Node3DHandle) -> None:
        """Bind an emitted Graphic3D node to its LOD variant."""
        for grp in reversed(self._groups):
            if grp.base_model is base_model:
                for var in grp.variants:
                    if var.model is variant_model:
                        var.nodes.append(node)
                        return

    def update(self, g3d: Graphic3D, cam_pos: tuple[float, float, float]) -> None:
        """Toggle LOD node visibility in-place when camera moves."""
        if not self._groups:
            return

        if self._last_cam is not None:
            dx = cam_pos[0] - self._last_cam[0]
            dy = cam_pos[1] - self._last_cam[1]
            dz = cam_pos[2] - self._last_cam[2]
            if (dx * dx + dy * dy + dz * dz) < self._threshold_sq:
                return

        self._last_cam = (cam_pos[0], cam_pos[1], cam_pos[2])
        for grp in self._groups:
            dist = self._effective_dist(grp.base_model, grp.pos, cam_pos)
            new_active = grp.base_model.get_lod(dist)
            if new_active is grp.active_model:
                continue
            grp.active_model = new_active
            for var in grp.variants:
                sc = grp.scale if var.model is new_active else 0.0
                for node in var.nodes:
                    g3d.update_node(node, grp.pos, (0.0, grp.rot_y, 0.0), (sc, sc, sc))
