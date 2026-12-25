from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import numpy as np


class VertexFormat(Enum):
    POS2_UV = ('pos2_uv', 4, False, False, False, [
        (b'vPosition', 2, 'float'),
        (b'vTexCoords0', 2, 'float'),
    ])
    POS2_UV_COLOR = ('pos2_uv_color', 8, False, False, True, [
        (b'vPosition', 2, 'float'),
        (b'vTexCoords0', 2, 'float'),
        (b'vColor', 4, 'float'),
    ])
    POS3_UV = ('pos3_uv', 5, True, False, False, [
        (b'vPosition', 3, 'float'),
        (b'vTexCoords0', 2, 'float'),
    ])
    POS3_UV_COLOR = ('pos3_uv_color', 9, True, False, True, [
        (b'vPosition', 3, 'float'),
        (b'vTexCoords0', 2, 'float'),
        (b'vColor', 4, 'float'),
    ])
    POS3_NORM_UV = ('pos3_norm_uv', 8, True, True, False, [
        (b'vPosition', 3, 'float'),
        (b'vNormal', 3, 'float'),
        (b'vTexCoords0', 2, 'float'),
    ])
    POS3_NORM_UV_COLOR = ('pos3_norm_uv_color', 12, True, True, True, [
        (b'vPosition', 3, 'float'),
        (b'vNormal', 3, 'float'),
        (b'vTexCoords0', 2, 'float'),
        (b'vColor', 4, 'float'),
    ])
    POS3_NORM_UV_SKIN = ('pos3_norm_uv_skin', 16, True, True, False, [
        (b'vPosition', 3, 'float'),
        (b'vNormal', 3, 'float'),
        (b'vTexCoords0', 2, 'float'),
        (b'vJoints', 4, 'float'),
        (b'vWeights', 4, 'float'),
    ], True)


    def __init__(self, code: str, stride: int, is_3d: bool, 
                 has_normals: bool, has_color: bool, 
                 kivy_fmt: list, has_skin: bool = False):
        self.code = code
        self.stride = stride
        self.is_3d = is_3d
        self.has_normals = has_normals
        self.has_color = has_color
        self.kivy_fmt = kivy_fmt
        self.has_skin = has_skin

    @property
    def has_uv(self) -> bool:
        return any(name == b'vTexCoords0' for name, _, _ in self.kivy_fmt)

    def uv_stride_and_offset(self) -> tuple[int, int]:
        """Return ``(stride, v_float_offset)`` for ``vTexCoords0``."""
        offset = 0
        for name, count, _ in self.kivy_fmt:
            if name == b'vTexCoords0':
                return (self.stride, offset + 1)
            offset += count
        raise ValueError(f'VertexFormat {self.name} has no UV channel')


@dataclass(slots=True, eq=False)
class Mesh:
    vertices: np.ndarray | None = None
    indices: np.ndarray | None = None
    format: VertexFormat = VertexFormat.POS2_UV

    @property
    def stride(self) -> int:
        return self.format.stride

    @property
    def is_3d(self) -> bool:
        return self.format.is_3d

    @property
    def vertices_count(self) -> int:
        if self.vertices is None or self.stride == 0:
            return 0
        return len(self.vertices) // self.stride

    def convert_to_3d(self) -> None:
        if self.is_3d or self.vertices is None:
            return

        target_fmt = {
            VertexFormat.POS2_UV: VertexFormat.POS3_UV,
            VertexFormat.POS2_UV_COLOR: VertexFormat.POS3_UV_COLOR,
        }[self.format]

        src_view = self.vertices.reshape(-1, self.stride)
        new_vertices = np.zeros(src_view.shape[0] * target_fmt.stride, dtype=np.float32)
        dst_view = new_vertices.reshape(-1, target_fmt.stride)

        dst_view[:, 0:2] = src_view[:, 0:2]
        dst_view[:, 3:] = src_view[:, 2:]

        self.vertices = new_vertices
        self.format = target_fmt

    def copy_xyz(self, dst_mesh: Mesh) -> None:
        if self.is_3d and not dst_mesh.is_3d:
            raise ValueError('Destination mesh is 2D and does not support Z coordinates!')

        src_view = self.vertices.reshape(-1, self.stride)
        dst_view = dst_mesh.vertices.reshape(-1, dst_mesh.stride)

        dst_view[:, 0:2] = src_view[:, 0:2]
        if dst_mesh.is_3d:
            dst_view[:, 2] = src_view[:, 2] if self.is_3d else 0.0

    def clone(self) -> Mesh:
        return Mesh(
            vertices=self.vertices.copy() if self.vertices is not None else None,
            indices=self.indices.copy() if self.indices is not None else None,
            format=self.format,
        )
