from __future__ import annotations

import ctypes
from typing import Any

import numpy as np
from kivy.graphics.opengl import (
    GL_ARRAY_BUFFER,
    GL_CURRENT_PROGRAM,
    GL_ELEMENT_ARRAY_BUFFER,
    GL_FLOAT,
    GL_STATIC_DRAW,
    GL_TEXTURE0,
    GL_TEXTURE_2D,
    GL_TRIANGLES,
    GL_UNSIGNED_INT,
    GL_UNSIGNED_SHORT,
    glActiveTexture,
    glBindBuffer,
    glBindTexture,
    glBufferData,
    glDeleteBuffers,
    glEnableVertexAttribArray,
    glGenBuffers,
    glGetAttribLocation,
    glGetIntegerv,
    glGetUniformLocation,
    glUniform1i,
    glVertexAttribPointer,
)

from backend.kivy.kivy_gl_caps import get_gl_instancing_funcs, get_gl_vao_funcs
from graphic_kit.g3d.m3d.mesh import Mesh


class KivyInstancedBatch:
    """
    Hardware GPU Instancing renderer isolated inside its own OpenGL VAO.

    What is GPU Instancing & why isolate it in a VAO?
    ------------------------------------------------
    GPU Instancing draws `N` copies of a single prototype 3D mesh in a single
    draw call (`glDrawElementsInstanced`), reading per-instance transforms
    (position, Y-rotation, uniform scale) from a dedicated vertex buffer via
    `glVertexAttribDivisor(loc, 1)`.

    Kivy's internal 2D UI renderer operates on the default Vertex Array Object
    (`VAO = 0`). Recording all attribute bindings and instance divisors inside
    our own private `VAO` ensures that binding it during `draw()` and restoring
    `glBindVertexArray(0)` afterward leaves Kivy's internal state completely
    untouched.
    """

    __slots__ = (
        '_draw_instanced',
        '_attrib_divisor',
        '_gen_vao',
        '_bind_vao',
        '_del_vao',
        'mesh',
        'texture',
        'instance_count',
        'vao',
        'vbo',
        'ebo',
        'inst_vbo',
        'idx_type',
        'index_count',
        '_configured',
    )

    def __init__(self, mesh: Mesh, instances: np.ndarray, texture: Any = None) -> None:
        """
        Allocate and upload prototype mesh buffers and per-instance transform data.

        Parameters
        ----------
        mesh : Mesh
            Single prototype 3D mesh (e.g., one grass tuft) to be instanced.
        instances : np.ndarray
            Float32 array of shape ``(N, 5)`` with columns ``[x, y, z, rot_y_rad, scale]``.
        texture : Any, optional
            Native Kivy OpenGL texture object to bind to ``texture0`` before drawing.
        """
        self._draw_instanced, self._attrib_divisor = get_gl_instancing_funcs()
        self._gen_vao, self._bind_vao, self._del_vao = get_gl_vao_funcs()
        self.mesh = mesh
        self.texture = texture
        self.instance_count = int(len(instances))
        self._configured = False

        # 1. Создаем собственный VAO для полной изоляции атрибутов от Kivy
        vao_id = ctypes.c_uint(0)
        if self._gen_vao:
            self._gen_vao(1, ctypes.byref(vao_id))
        self.vao = int(vao_id.value)

        # 2. Загружаем вершины эталонного меша в VBO
        v_bytes = np.ascontiguousarray(mesh.vertices, dtype=np.float32).tobytes()
        self.vbo = glGenBuffers(1)[0]
        glBindBuffer(GL_ARRAY_BUFFER, self.vbo)
        glBufferData(GL_ARRAY_BUFFER, len(v_bytes), v_bytes, GL_STATIC_DRAW)

        # 3. Загружаем индексы треугольников в EBO
        idx_arr = mesh.indices
        if idx_arr.dtype == np.uint32:
            self.idx_type = GL_UNSIGNED_INT
            i_bytes = np.ascontiguousarray(idx_arr).tobytes()
        else:
            self.idx_type = GL_UNSIGNED_SHORT
            i_bytes = np.ascontiguousarray(idx_arr, dtype=np.uint16).tobytes()

        self.index_count = int(len(idx_arr))
        self.ebo = glGenBuffers(1)[0]
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, self.ebo)
        glBufferData(GL_ELEMENT_ARRAY_BUFFER, len(i_bytes), i_bytes, GL_STATIC_DRAW)

        # 4. Упаковываем данные инстансов: [x, y, z, scale, rot_y] (20 байт на объект)
        inst_f32 = np.empty((self.instance_count, 5), dtype=np.float32)
        inst_f32[:, 0:3] = instances[:, 0:3]  # x, y, z
        inst_f32[:, 3] = instances[:, 4]     # uniform scale
        inst_f32[:, 4] = instances[:, 3]     # rot_y in radians
        inst_bytes = inst_f32.tobytes()

        self.inst_vbo = glGenBuffers(1)[0]
        glBindBuffer(GL_ARRAY_BUFFER, self.inst_vbo)
        glBufferData(GL_ARRAY_BUFFER, len(inst_bytes), inst_bytes, GL_STATIC_DRAW)

        # Отвязываем буферы после загрузки
        glBindBuffer(GL_ARRAY_BUFFER, 0)
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, 0)

    def _setup_vao(self, prog: int) -> None:
        """Record vertex attribute pointers and instance divisors into our private VAO once."""
        glBindBuffer(GL_ARRAY_BUFFER, self.vbo)
        stride_bytes = self.mesh.stride * 4
        offset_bytes = 0
        for attr_name, count, _ in self.mesh.format.kivy_fmt:
            loc = glGetAttribLocation(prog, attr_name)
            if loc >= 0:
                glEnableVertexAttribArray(loc)
                glVertexAttribPointer(loc, count, GL_FLOAT, False, stride_bytes, offset_bytes)
            offset_bytes += count * 4

        glBindBuffer(GL_ARRAY_BUFFER, self.inst_vbo)
        loc_ps = glGetAttribLocation(prog, b'i_pos_scale')
        if loc_ps >= 0:
            glEnableVertexAttribArray(loc_ps)
            glVertexAttribPointer(loc_ps, 4, GL_FLOAT, False, 20, 0)
            self._attrib_divisor(loc_ps, 1)

        loc_ry = glGetAttribLocation(prog, b'i_rot_y')
        if loc_ry >= 0:
            glEnableVertexAttribArray(loc_ry)
            glVertexAttribPointer(loc_ry, 1, GL_FLOAT, False, 20, 16)
            self._attrib_divisor(loc_ry, 1)

        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, self.ebo)
        self._configured = True

    def __del__(self) -> None:
        """Release allocated OpenGL VAO and VBO/EBO handles when garbage collected."""
        try:
            if self.vao and self._del_vao:
                vao_id = ctypes.c_uint(self.vao)
                self._del_vao(1, ctypes.byref(vao_id))
            bufs = [b for b in (self.vbo, self.ebo, self.inst_vbo) if b]
            if bufs:
                glDeleteBuffers(len(bufs), bufs)
        except Exception:
            pass

    def draw(self, *_args: Any) -> None:
        """Bind private VAO, execute `glDrawElementsInstanced`, and restore Kivy's VAO 0."""
        if not self._draw_instanced or not self._attrib_divisor or not self._bind_vao or self.instance_count <= 0:
            return

        prog = glGetIntegerv(GL_CURRENT_PROGRAM)[0]
        if prog <= 0:
            return

        if self.texture is not None:
            glActiveTexture(GL_TEXTURE0)
            glBindTexture(GL_TEXTURE_2D, self.texture.id)
            loc_tex = glGetUniformLocation(prog, b'texture0')
            if loc_tex >= 0:
                glUniform1i(loc_tex, 0)

        # Переключаемся на наш изолированный VAO (у Kivy по умолчанию активен VAO 0)
        self._bind_vao(self.vao)

        if not self._configured:
            self._setup_vao(prog)

        self._draw_instanced(
            GL_TRIANGLES, self.index_count, self.idx_type, ctypes.c_void_p(0), self.instance_count
        )

        # Возвращаем VAO обратно в 0 для Kivy
        self._bind_vao(0)
