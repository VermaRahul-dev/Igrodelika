from __future__ import annotations

import math
from array import array
from typing import Any

from kivy.graphics import Callback, InstructionGroup, PushMatrix, Rotate, Scale, Translate
from kivy.graphics.opengl import GL_CURRENT_PROGRAM, glGetIntegerv, glGetUniformLocation, glUniformMatrix4fv
from kivy.graphics.transformation import Matrix

def build_model_matrix_bytes(
    pos: tuple[float, float, float],
    rot_xyz: tuple[float, float, float],
    scale: tuple[float, float, float],
    offset: tuple[float, float, float],
) -> bytes:
    """Build column-major 4x4 float32 model matrix bytes matching Kivy node transform order."""
    m = Matrix()
    m.translate(pos[0], pos[1], pos[2])
    if rot_xyz[1] != 0.0:
        m.rotate(math.radians(rot_xyz[1]), 0.0, 1.0, 0.0)
    if rot_xyz[0] != 0.0:
        m.rotate(math.radians(rot_xyz[0]), 1.0, 0.0, 0.0)
    if rot_xyz[2] != 0.0:
        m.rotate(math.radians(rot_xyz[2]), 0.0, 0.0, 1.0)
    if scale != (1.0, 1.0, 1.0):
        m.scale(scale[0], scale[1], scale[2])
    if offset != (0.0, 0.0, 0.0):
        m.translate(offset[0], offset[1], offset[2])

    flat = [val for row in m.tolist() for val in row]
    return array('f', flat).tobytes()

class KivyNode3D:
    __slots__ = (
        'ig',
        'trans',
        'rot_y',
        'rot_x',
        'rot_z',
        'scale',
        'offset',
        'has_offset',
        'model_mat_bytes',
    )

    def __init__(
        self,
        pos: tuple[float, float, float],
        rot_xyz: tuple[float, float, float],
        scale: tuple[float, float, float],
        offset: tuple[float, float, float],
    ) -> None:
        self.ig = InstructionGroup()
        self.ig.add(PushMatrix())
        self.trans = Translate(*pos)
        self.ig.add(self.trans)
        self.rot_y = Rotate(angle=rot_xyz[1], axis=(0, 1, 0))
        self.ig.add(self.rot_y)
        self.rot_x = Rotate(angle=rot_xyz[0], axis=(1, 0, 0))
        self.ig.add(self.rot_x)
        self.rot_z = Rotate(angle=rot_xyz[2], axis=(0, 0, 1))
        self.ig.add(self.rot_z)
        self.scale = Scale(*scale)
        self.ig.add(self.scale)

        self.offset = offset
        self.has_offset = offset != (0.0, 0.0, 0.0)
        if self.has_offset:
            self.ig.add(Translate(*offset))

        self.model_mat_bytes: bytes = build_model_matrix_bytes(pos, rot_xyz, scale, offset)
        self.ig.add(Callback(self._upload_model_mat))

    def update(
        self,
        pos: tuple[float, float, float],
        rot_xyz: tuple[float, float, float],
        scale: tuple[float, float, float],
    ) -> None:
        self.trans.xyz = pos
        self.rot_x.angle = rot_xyz[0]
        self.rot_y.angle = rot_xyz[1]
        self.rot_z.angle = rot_xyz[2]
        self.scale.xyz = scale
        self.model_mat_bytes = build_model_matrix_bytes(pos, rot_xyz, scale, self.offset)

    def _upload_model_mat(self, *_args: Any) -> None:
        prog = glGetIntegerv(GL_CURRENT_PROGRAM)[0]
        if prog > 0:
            loc = glGetUniformLocation(prog, b'u_model_mat')
            if loc >= 0:
                glUniformMatrix4fv(loc, 1, False, self.model_mat_bytes)
