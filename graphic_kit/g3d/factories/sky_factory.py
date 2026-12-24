from __future__ import annotations

import math

import numpy as np

from graphic_kit.g3d.factories.base_model_factory import AABB3D, BaseModelFactory, RGBA
from graphic_kit.g3d.factories.mesh_utils import MeshBuilder
from graphic_kit.g3d.m3d.mesh import Mesh, VertexFormat
from graphic_kit.g3d.m3d.model import Model
from graphic_kit.textures.texture import Texture


class SkyFactory(BaseModelFactory):
    """Procedural sky dome factory (ground surfaces live in TerrainFactory)."""

    @classmethod
    def sky_dome(
        cls,
        *,
        radius: float = 48.0,
        rings: int = 12,
        segments: int = 24,
        below_horizon: float = 0.06,
        texture: Texture | None = None,
        color: RGBA = (0.53, 0.76, 0.94, 1.0),
        shader: object | None = None,
        name: str = 'sky_dome',
        auto_bounds: bool = True,
    ) -> Model:
        """Create an inward-facing 3D sky hemisphere."""
        r_cnt = max(4, int(rings))
        s_cnt = max(8, int(segments))
        cache_key = f'sky_dome_{radius:.2f}_{r_cnt}_{s_cnt}_{below_horizon:.3f}'

        def _build() -> Mesh:
            min_phi = -float(below_horizon) * (math.pi * 0.5)
            max_phi = math.pi * 0.5
            mb = MeshBuilder()
            grid_indices: list[list[int]] = []

            for r_idx in range(r_cnt + 1):
                t_v = r_idx / r_cnt
                phi = min_phi + (max_phi - min_phi) * t_v
                cos_p = math.cos(phi)
                sin_p = math.sin(phi)
                y = radius * sin_p
                ring_r = radius * cos_p

                row: list[int] = []
                for s_idx in range(s_cnt + 1):
                    t_u = s_idx / s_cnt
                    theta = t_u * 2.0 * math.pi
                    cos_t = math.cos(theta)
                    sin_t = math.sin(theta)

                    pos = (ring_r * cos_t, y, ring_r * sin_t)
                    norm = (-cos_p * cos_t, -sin_p, -cos_p * sin_t)
                    row.append(mb.add_vertex(pos, norm, (t_u, t_v)))
                grid_indices.append(row)

            idxs: list[int] = []
            for r_idx in range(r_cnt):
                for s_idx in range(s_cnt):
                    i00 = grid_indices[r_idx][s_idx]
                    i10 = grid_indices[r_idx][s_idx + 1]
                    i01 = grid_indices[r_idx + 1][s_idx]
                    i11 = grid_indices[r_idx + 1][s_idx + 1]
                    idxs.extend((i00, i01, i11, i11, i10, i00))

            return Mesh(
                vertices=np.array(mb._verts, dtype=np.float32),
                indices=np.array(idxs, dtype=np.uint16),
                format=VertexFormat.POS3_NORM_UV,
            )

        mesh = cls.get_or_create_mesh(cache_key, _build)
        return cls.from_single_mesh(
            mesh,
            name=name,
            texture=texture,
            shader=shader,
            color=color,
            double_sided=True,
            auto_bounds=auto_bounds,
        )

    @classmethod
    def build_entry(
        cls,
        entry: dict,
        *,
        texture: Texture | None = None,
        color: RGBA = (0.53, 0.76, 0.94, 1.0),
        **kwargs,
    ) -> tuple[Model | None, list[AABB3D]]:
        """Build a procedural sky dome Model from a manifest entry."""
        sky_col = color if 'color' in entry else (0.53, 0.76, 0.94, 1.0)
        model = cls.sky_dome(
            radius=float(entry.get('radius', 48.0)),
            rings=int(entry.get('rings', 12)),
            segments=int(entry.get('segments', 24)),
            below_horizon=float(entry.get('below_horizon', 0.06)),
            texture=texture,
            color=sky_col,
        )
        return model, []
