from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .mesh import Mesh
from ...shaders.shader import ShaderAsset
from ...textures.texture import Texture
from ...shaders.shader_uniforms import ShaderUniforms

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


def bake_instances_to_mesh(base_mesh: Mesh, instances: np.ndarray) -> Mesh:
    """Склеивает N копий base_mesh с учетом [x, y, z, rot_y_rad, scale] в один статический Mesh."""
    if base_mesh.vertices is None or base_mesh.indices is None or len(instances) == 0:
        return base_mesh.clone()

    stride = base_mesh.stride
    v_count = base_mesh.vertices_count
    n_inst = len(instances)

    base_v = base_mesh.vertices.reshape(v_count, stride)
    out_v = np.broadcast_to(base_v, (n_inst, v_count, stride)).copy()

    pos = instances[:, 0:3][:, None, :]      # (N, 1, 3)
    rot_y = instances[:, 3][:, None]         # (N, 1)
    scale = instances[:, 4][:, None, None]   # (N, 1, 1)

    c = np.cos(rot_y)
    s = np.sin(rot_y)

    vx = out_v[:, :, 0] * scale[:, :, 0]
    vy = out_v[:, :, 1] * scale[:, :, 0]
    vz = out_v[:, :, 2] * scale[:, :, 0]

    out_v[:, :, 0] = vx * c - vz * s + pos[:, :, 0]
    out_v[:, :, 1] = vy + pos[:, :, 1]
    out_v[:, :, 2] = vx * s + vz * c + pos[:, :, 2]

    if base_mesh.format.has_normals:
        nx = out_v[:, :, 3]
        nz = out_v[:, :, 5]
        out_v[:, :, 3] = nx * c - nz * s
        out_v[:, :, 5] = nx * s + nz * c

    offsets = (np.arange(n_inst, dtype=np.uint32) * v_count)[:, None]
    out_idx = (base_mesh.indices[None, :].astype(np.uint32) + offsets).ravel()

    return Mesh(
        vertices=out_v.ravel().astype(np.float32),
        indices=out_idx,
        format=base_mesh.format,
    )


@dataclass(slots=True, eq=False)
class ModelPart:
    """
    A single sub-mesh part of a model paired with its material, texture, shader,
    and optional part-level bounding volume (`bounding_type`, `bounding`).
    """
    name: str = 'default'
    mesh: Mesh | None = None
    texture: Texture | None = None
    texture_name: str | None = None
    shader: ShaderAsset | None = None
    shader_name: str | None = None
    shader_uniforms: ShaderUniforms = field(default_factory=ShaderUniforms)
    color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
    draw_mode: str = 'triangles'
    double_sided: bool = False
    bounding_type: str | None = None
    bounding: Any = None
    instances: np.ndarray | None = None  # shape (N, 5) float32: [x, y, z, rot_y_rad, scale]

    def __post_init__(self) -> None:
        # Автоматическая конвертация, если по старому коду передали обычный dict
        if isinstance(self.shader_uniforms, dict):
            self.shader_uniforms = ShaderUniforms().update(self.shader_uniforms)

    @property
    def is_3d(self) -> bool:
        return bool(self.mesh and self.mesh.is_3d)

    def compute_bounds(self, force: bool = False) -> None:
        if not force and self.bounding_type is not None and self.bounding is not None:
            return
        res = _compute_mesh_aabb(self.mesh)
        if res is None:
            return

        b_type, b_vals = res
        if self.instances is not None and len(self.instances) > 0 and b_type == 'aabb3d':
            # Расширяем локальный AABB на позиции и масштаб всех инстансов
            min_x, min_y, min_z, max_x, max_y, max_z = b_vals
            extent_xz = max(abs(min_x), abs(max_x), abs(min_z), abs(max_z))
            scales = self.instances[:, 4]
            max_scale = float(np.max(scales)) if len(scales) > 0 else 1.0

            ix = self.instances[:, 0]
            iy = self.instances[:, 1]
            iz = self.instances[:, 2]

            self.bounding_type = 'aabb3d'
            self.bounding = (
                float(np.min(ix) - extent_xz * max_scale),
                float(np.min(iy) + min_y * max_scale),
                float(np.min(iz) - extent_xz * max_scale),
                float(np.max(ix) + extent_xz * max_scale),
                float(np.max(iy) + max_y * max_scale),
                float(np.max(iz) + extent_xz * max_scale),
            )
            return

        self.bounding_type, self.bounding = b_type, b_vals

    def clone(self, deep_mesh: bool = True) -> ModelPart:
        cloned_uniforms = (
            self.shader_uniforms.copy()
            if isinstance(self.shader_uniforms, ShaderUniforms)
            else ShaderUniforms().update(self.shader_uniforms)
        )
        return ModelPart(
            name=self.name,
            mesh=self.mesh.clone() if (deep_mesh and self.mesh is not None) else self.mesh,
            texture=self.texture,
            texture_name=self.texture_name,
            shader=self.shader,
            shader_name=self.shader_name,
            shader_uniforms=cloned_uniforms,
            color=self.color,
            draw_mode=self.draw_mode,
            double_sided=self.double_sided,
            bounding_type=self.bounding_type,
            bounding=_clone_bounding(self.bounding_type, self.bounding),
            instances=self.instances.copy() if self.instances is not None else None,
        )



@dataclass(slots=True,  eq=False)
class Model:
    """
    Universal 2D/3D model asset storing:
      - visual `parts` (geometry + texture/color + optional part bounding);
      - optional hierarchical `children` with local transforms;
      - level-of-detail models `lods` (`(min_distance, lod_model)`) and `max_draw_distance`;
      - optional model-level `bounding_type` and `bounding` volume;
      - `culling_radius`, `skeleton`, and named `animations`.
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

    local_pos: tuple[float, float, float] = (0.0, 0.0, 0.0)
    local_rot: tuple[float, float, float] = (0.0, 0.0, 0.0)
    local_scale: tuple[float, float, float] = (1.0, 1.0, 1.0)

    skeleton: Any = None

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
            skeleton=self.skeleton,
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
