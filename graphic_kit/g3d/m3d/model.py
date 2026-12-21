from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .mesh import Mesh, VertexFormat
from ...textures.texture import Texture
from ...shaders.shader import ShaderAsset

def _clone_bounding(bounding_type: str | None, bounding: Any) -> Any:
    """Safely clone bounding data depending on its type."""
    if bounding_type is None or bounding is None:
        return None
    if bounding_type == 'polygon' and isinstance(bounding, np.ndarray):
        return bounding.copy()
    if bounding_type == 'mesh' and hasattr(bounding, 'clone'):
        return bounding.clone()
    return bounding


def _compute_mesh_aabb(mesh: Mesh | None) -> tuple[str, tuple[float, ...]] | None:
    """Compute default local AABB ('aabb2d' or 'aabb3d') from a Mesh."""
    if mesh is None or mesh.vertices is None or mesh.vertices_count == 0:
        return None
    view = mesh.vertices.reshape(-1, mesh.stride)
    if mesh.is_3d:
        coords = view[:, 0:3]
        lo = coords.min(axis=0)
        hi = coords.max(axis=0)
        return (
            'aabb3d',
            (float(lo[0]), float(lo[1]), float(lo[2]), float(hi[0]), float(hi[1]), float(hi[2])),
        )
    xy = view[:, 0:2]
    lo = xy.min(axis=0)
    hi = xy.max(axis=0)
    return 'aabb2d', (float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1]))


@dataclass(slots=True)
class ModelPart:
    """
    A single sub-mesh part of a model paired with its material, texture,
    and optional part-level bounding volume (`bounding_type`, `bounding`).
    """
    name: str = 'default'
    mesh: Mesh | None = None
    texture: Texture | None = None
    texture_name: str | None = None
    shader: ShaderAsset | None = None
    shader_name: str | None = None
    color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
    draw_mode: str = 'triangles'
    double_sided: bool = False
    bounding_type: str | None = None
    bounding: Any = None

    @property
    def is_3d(self) -> bool:
        return bool(self.mesh and self.mesh.is_3d)

    def compute_bounds(self, force: bool = False) -> None:
        if not force and self.bounding_type is not None and self.bounding is not None:
            return
        res = _compute_mesh_aabb(self.mesh)
        if res is not None:
            self.bounding_type, self.bounding = res

    def clone(self, deep_mesh: bool = True) -> ModelPart:
        return ModelPart(
            name=self.name,
            mesh=self.mesh.clone() if (deep_mesh and self.mesh is not None) else self.mesh,
            texture=self.texture,
            texture_name=self.texture_name,
            shader=self.shader,
            shader_name=self.shader_name,
            color=self.color,
            draw_mode=self.draw_mode,
            double_sided=self.double_sided,
            bounding_type=self.bounding_type,
            bounding=_clone_bounding(self.bounding_type, self.bounding),
        )



@dataclass(slots=True)
class Model:
    """
    Universal 2D/3D model asset storing:
      - visual `parts` (geometry + texture/color + optional part bounding);
      - optional hierarchical `children` with local transforms;
      - level-of-detail models `lods` (`(min_distance, lod_model)`) and `max_draw_distance`;
      - optional model-level `bounding_type` and `bounding` volume;
      - `culling_radius` and named `animations`.
    """
    name: str = 'Model'
    parts: list[ModelPart] = field(default_factory=list)
    children: list[Model] = field(default_factory=list)
    lods: list[tuple[float, Model]] = field(default_factory=list)
    max_draw_distance: float | None = None

    bounding_type: str | None = None
    bounding: Any = None
    culling_radius: float = 0.0
    animations: dict[str, Any] = field(default_factory=dict)

    # Local transform relative to parent model (for hierarchical models)
    local_pos: tuple[float, float, float] = (0.0, 0.0, 0.0)
    local_rot: tuple[float, float, float] = (0.0, 0.0, 0.0)
    local_scale: tuple[float, float, float] = (1.0, 1.0, 1.0)

    skeleton: Any = None

    # ------------------------------------------------------------------ #
    #  Convenience properties & LOD selection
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

    def iter_parts(self, recursive: bool = True):
        """Yield all parts of this model (and optionally of child models)."""
        yield from self.parts
        if recursive:
            for child in self.children:
                yield from child.iter_parts(recursive=True)

    def get_lod(self, distance: float) -> Model | None:
        """Select appropriate LOD model by distance (or None if beyond max_draw_distance)."""
        if self.max_draw_distance is not None and distance > self.max_draw_distance:
            return None
        selected = self
        for min_dist, lod_model in self.lods:
            if distance >= min_dist:
                selected = lod_model
            else:
                break
        return selected

    # ------------------------------------------------------------------ #
    #  Cloning & bounds calculation
    # ------------------------------------------------------------------ #

    def clone(self, deep_mesh: bool = True) -> Model:
        return Model(
            name=self.name,
            parts=[p.clone(deep_mesh=deep_mesh) for p in self.parts],
            children=[c.clone(deep_mesh=deep_mesh) for c in self.children],
            lods=[(dist, lod.clone(deep_mesh=deep_mesh)) for dist, lod in self.lods],
            max_draw_distance=self.max_draw_distance,
            bounding_type=self.bounding_type,
            bounding=_clone_bounding(self.bounding_type, self.bounding),
            culling_radius=self.culling_radius,
            animations=dict(self.animations),
            local_pos=self.local_pos,
            local_rot=self.local_rot,
            local_scale=self.local_scale,
            skeleton= self.skeleton
        )

    def compute_culling_radius(self) -> float:
        """Compute bounding sphere/circle radius across all model vertices."""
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

    def compute_bounds(self, include_parts: bool = True, force: bool = False) -> None:
        """Compute default local AABB ('aabb2d' or 'aabb3d') and culling radius."""
        if include_parts:
            for part in self.parts:
                part.compute_bounds(force=force)

        self.compute_culling_radius()

        if not force and self.bounding_type is not None and self.bounding is not None:
            return

        mins = []
        maxs = []
        is_3d = self.is_3d

        for part in self.iter_parts(recursive=True):
            m = part.mesh
            if m is None or m.vertices is None or m.vertices_count == 0:
                continue
            view = m.vertices.reshape(-1, m.stride)
            if is_3d:
                if m.is_3d:
                    coords = view[:, 0:3]
                    mins.append(coords.min(axis=0))
                    maxs.append(coords.max(axis=0))
                else:
                    xy = view[:, 0:2]
                    mins.append(np.array([xy[:, 0].min(), xy[:, 1].min(), 0.0], dtype=np.float32))
                    maxs.append(np.array([xy[:, 0].max(), xy[:, 1].max(), 0.0], dtype=np.float32))
            else:
                xy = view[:, 0:2]
                mins.append(xy.min(axis=0))
                maxs.append(xy.max(axis=0))

        if not mins:
            return

        lo = np.min(np.vstack(mins), axis=0)
        hi = np.max(np.vstack(maxs), axis=0)
        if is_3d:
            self.bounding_type = 'aabb3d'
            self.bounding = (
                float(lo[0]), float(lo[1]), float(lo[2]),
                float(hi[0]), float(hi[1]), float(hi[2]),
            )
        else:
            self.bounding_type = 'aabb2d'
            self.bounding = (float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1]))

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
        auto_bounds: bool = True,
    ) -> Model:
        part = ModelPart(
            name=name,
            mesh=mesh,
            texture=texture,
            texture_name=texture_name,
            color=color,
            draw_mode=draw_mode,
        )
        model = cls(name=name, parts=[part])
        if auto_bounds:
            model.compute_bounds(include_parts=True)
        else:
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
        auto_bounds: bool = True,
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
            auto_bounds=auto_bounds,
        )

    @classmethod
    def circle(
        cls,
        radius: float = 0.5,
        segments: int = 24,
        *,
        fill_mode: bool = True,
        texture: Texture | None = None,
        texture_name: str | None = None,
        name: str = 'circle',
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        auto_bounds: bool = True,
    ) -> Model:
        angles = np.linspace(0.0, 2.0 * np.pi, segments, endpoint=False, dtype=np.float32)
        xs = np.cos(angles) * radius
        ys = np.sin(angles) * radius
        us = 0.5 + 0.5 * np.cos(angles)
        vs = 0.5 + 0.5 * np.sin(angles)

        if fill_mode:
            verts = [[0.0, 0.0, 0.5, 0.5]]
            for i in range(segments):
                verts.append([float(xs[i]), float(ys[i]), float(us[i]), float(vs[i])])
            indices_list = []
            for i in range(segments):
                nxt = (i + 1) % segments
                indices_list.extend([0, i + 1, nxt + 1])
            vertices = np.array(verts, dtype=np.float32).ravel()
            indices = np.array(indices_list, dtype=np.uint16)
            draw_mode = 'triangles'
        else:
            verts = [[float(xs[i]), float(ys[i]), float(us[i]), float(vs[i])] for i in range(segments)]
            vertices = np.array(verts, dtype=np.float32).ravel()
            indices = np.arange(segments, dtype=np.uint16)
            draw_mode = 'line_loop'

        mesh = Mesh(vertices=vertices, indices=indices, format=VertexFormat.POS2_UV)
        model = cls.from_mesh(
            mesh,
            name=name,
            texture=texture,
            texture_name=texture_name,
            color=color,
            draw_mode=draw_mode,
            auto_bounds=False,
        )
        if auto_bounds:
            model.bounding_type = 'circle'
            model.bounding = (0.0, 0.0, float(radius))
            if model.primary_part is not None:
                model.primary_part.bounding_type = 'circle'
                model.primary_part.bounding = (0.0, 0.0, float(radius))
        return model
