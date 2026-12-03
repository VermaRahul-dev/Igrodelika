from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .mesh import Mesh, VertexFormat
from .texture import Texture


@dataclass(slots=True)
class ModelPart:
    """
    A single sub-mesh part of a model paired with its material and texture.
    A 2D primitive or simple object contains one part, whereas a multi-material
    Blender model contains one part per material (`usemtl`).
    """
    name: str = 'default'
    mesh: Mesh | None = None
    texture: Texture | None = None
    texture_name: str | None = None
    color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
    draw_mode: str = 'triangles'

    @property
    def is_3d(self) -> bool:
        return bool(self.mesh and self.mesh.is_3d)

    def clone(self, deep_mesh: bool = True) -> ModelPart:
        return ModelPart(
            name=self.name,
            mesh=self.mesh.clone() if (deep_mesh and self.mesh is not None) else self.mesh,
            texture=self.texture,
            texture_name=self.texture_name,
            color=self.color,
            draw_mode=self.draw_mode,
        )


@dataclass(slots=True)
class Model:
    """
    Universal 2D/3D model asset storing:
      - visual `parts` (geometry + texture/color);
      - optional hierarchical `children` with local transforms;
      - simplified `collider_mesh` for physics and collision detection;
      - `culling_radius` and named `animations`.
    """
    name: str = 'Model'
    parts: list[ModelPart] = field(default_factory=list)
    children: list[Model] = field(default_factory=list)
    collider_mesh: Mesh | None = None
    culling_radius: float = 100.0
    animations: dict[str, Any] = field(default_factory=dict)

    # Local transform relative to parent model (for hierarchical models)
    local_pos: tuple[float, float, float] = (0.0, 0.0, 0.0)
    local_rot: tuple[float, float, float] = (0.0, 0.0, 0.0)
    local_scale: tuple[float, float, float] = (1.0, 1.0, 1.0)

    # ------------------------------------------------------------------ #
    #  Convenience properties
    # ------------------------------------------------------------------ #

    @property
    def is_3d(self) -> bool:
        if any(p.is_3d for p in self.parts):
            return True
        return any(c.is_3d for c in self.children)

    @property
    def primary_part(self) -> ModelPart | None:
        return self.parts[0] if self.parts else None

    @property
    def primary_mesh(self) -> Mesh | None:
        part = self.primary_part
        return part.mesh if part is not None else None

    @property
    def bounding_mesh(self) -> Mesh | None:
        return self.collider_mesh if self.collider_mesh is not None else self.primary_mesh

    def iter_parts(self, recursive: bool = True):
        """Yield all parts of this model (and optionally of child models)."""
        yield from self.parts
        if recursive:
            for child in self.children:
                yield from child.iter_parts(recursive=True)

    # ------------------------------------------------------------------ #
    #  Cloning & bounds calculation
    # ------------------------------------------------------------------ #

    def clone(self, deep_mesh: bool = True) -> Model:
        return Model(
            name=self.name,
            parts=[p.clone(deep_mesh=deep_mesh) for p in self.parts],
            children=[c.clone(deep_mesh=deep_mesh) for c in self.children],
            collider_mesh=(
                self.collider_mesh.clone()
                if (deep_mesh and self.collider_mesh is not None)
                else self.collider_mesh
            ),
            culling_radius=self.culling_radius,
            animations=dict(self.animations),
            local_pos=self.local_pos,
            local_rot=self.local_rot,
            local_scale=self.local_scale,
        )

    def compute_culling_radius(self) -> float:
        """Compute the bounding sphere/circle radius across all model vertices."""
        max_dist_sq = 0.0
        for part in self.iter_parts(recursive=True):
            m = part.mesh
            if m is None or m.vertices is None or m.vertices_count == 0:
                continue
            view = m.vertices.reshape(-1, m.stride)
            coords = view[:, 0:3] if m.is_3d else view[:, 0:2]
            dist_sq = float(np.max(np.sum(coords * coords, axis=1)))
            if dist_sq > max_dist_sq:
                max_dist_sq = dist_sq
        self.culling_radius = max_dist_sq ** 0.5
        return self.culling_radius

    # ------------------------------------------------------------------ #
    #  Factory helpers
    # ------------------------------------------------------------------ #

    @classmethod
    def from_mesh(
        cls,
        mesh: Mesh,
        *,
        name: str = 'Model',
        texture: Texture | None = None,
        texture_name: str | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        draw_mode: str = 'triangles',
        collider_mesh: Mesh | None = None,
    ) -> Model:
        part = ModelPart(
            name=name,
            mesh=mesh,
            texture=texture,
            texture_name=texture_name,
            color=color,
            draw_mode=draw_mode,
        )
        model = cls(
            name=name,
            parts=[part],
            collider_mesh=collider_mesh,
        )
        model.compute_culling_radius()
        return model

    @classmethod
    def rectangle(
        cls,
        width: float = 1.0,
        height: float = 1.0,
        *,
        fill_mode: bool = True,
        texture: Texture | None = None,
        texture_name: str | None = None,
        name: str = 'rectangle',
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
    ) -> Model:
        hw = width / 2.0
        hh = height / 2.0
        vertices = np.array([
            -hw, -hh, 0.0, 0.0,
             hw, -hh, 1.0, 0.0,
             hw,  hh, 1.0, 1.0,
            -hw,  hh, 0.0, 1.0,
        ], dtype=np.float32)

        if fill_mode:
            indices = np.array([0, 1, 2, 2, 3, 0], dtype=np.uint16)
            draw_mode = 'triangles'
        else:
            indices = np.array([0, 1, 2, 3], dtype=np.uint16)
            draw_mode = 'line_loop'

        mesh = Mesh(vertices=vertices, indices=indices, format=VertexFormat.POS2_UV)
        return cls.from_mesh(
            mesh,
            name=name,
            texture=texture,
            texture_name=texture_name,
            color=color,
            draw_mode=draw_mode,
        )
