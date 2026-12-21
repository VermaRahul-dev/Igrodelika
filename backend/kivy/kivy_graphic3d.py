from __future__ import annotations

import math
from typing import Any

from kivy.graphics import (
    Callback,
    Color,
    InstructionGroup,
    Mesh as KivyMesh,
    PopMatrix,
    PushMatrix,
    RenderContext,
    Rotate,
    Scale,
    Translate,
)
from kivy.graphics.opengl import (
    GL_CULL_FACE,
    GL_CURRENT_PROGRAM,
    GL_DEPTH_BUFFER_BIT,
    GL_DEPTH_TEST,
    glClear,
    glDisable,
    glEnable,
    glGetIntegerv,
    glGetUniformLocation,
    glUniform1fv,
    glUniform1i,
    glUniform3fv,
    glUniform4fv,
    glUniformMatrix4fv,
)
from kivy.graphics.transformation import Matrix

from graphic_kit.g3d.graphic3d import Graphic3D
from graphic_kit.g3d.m3d.mesh import Mesh
from graphic_kit.shaders.shader import ShaderAsset
from graphic_kit.textures.texture import Texture

def _build_model_matrix_bytes(
    pos: tuple[float, float, float],
    rot_xyz: tuple[float, float, float],
    scale: tuple[float, float, float],
    offset: tuple[float, float, float],
) -> bytes:
    """Build column-major 4x4 float32 model matrix bytes matching Kivy node transform order."""
    from array import array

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


class _KivyNode3D:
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

        self.model_mat_bytes: bytes = _build_model_matrix_bytes(pos, rot_xyz, scale, offset)
        self.ig.add(Callback(self._upload_model_mat))

    def _upload_model_mat(self, *_args: Any) -> None:
        prog = glGetIntegerv(GL_CURRENT_PROGRAM)[0]
        loc = glGetUniformLocation(prog, b'u_model_mat')
        if loc >= 0:
            glUniformMatrix4fv(loc, 1, False, self.model_mat_bytes)


class _KivyShader3D:
    __slots__ = ('ctx',)

    def __init__(self, ctx: RenderContext) -> None:
        self.ctx = ctx

class KivyGraphic3D(Graphic3D):
    """Kivy OpenGL implementation of Graphic3D."""

    def __init__(self) -> None:
        self._root_ctx: RenderContext | None = None
        self._proj_mat = Matrix()
        self._cam_pos: tuple[float, float, float] = (0.0, 1.6, 4.0)
        self._yaw: float = 0.0
        self._pitch: float = 0.0

        self._camera_sync_refs: list[tuple[Rotate, Rotate, Translate]] = []
        self._pass_contexts: list[RenderContext] = []
        self._active_target: Any = None
        self._active_is_sub_ctx: bool = False

        # Состояние освещения для загрузки в активные шейдеры (lit3d / skinned3d)
        self._sun_dir: tuple[float, float, float] = (0.4, 0.8, 0.5)
        self._sun_color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
        self._ambient: float = 0.65
        self._light_count: int = 0
        self._light_pos_bytes: bytes = b'\x00' * (8 * 3 * 4)
        self._light_color_bytes: bytes = b'\x00' * (8 * 4 * 4)
        self._light_radius_bytes: bytes = b'\x00' * (8 * 4)

    @property
    def native_canvas(self) -> RenderContext:
        if self._root_ctx is None:
            self._root_ctx = RenderContext(use_parent_projection=False, use_parent_modelview=False)
            self._root_ctx['projection_mat'] = self._proj_mat
        return self._root_ctx

    def set_perspective(self, fov: float, aspect: float, near: float, far: float) -> None:
        proj = Matrix()
        proj.perspective(float(fov), float(aspect), float(near), float(far))
        self._proj_mat = proj
        if self._root_ctx is not None:
            self._root_ctx['projection_mat'] = proj
        for ctx in self._pass_contexts:
            ctx['projection_mat'] = proj

    def set_camera(self, pos: tuple[float, float, float], yaw: float, pitch: float) -> None:
        self._cam_pos = (float(pos[0]), float(pos[1]), float(pos[2]))
        self._yaw = float(yaw)
        self._pitch = float(pitch)
        for rot_p, rot_y, trans in self._camera_sync_refs:
            rot_p.angle = self._pitch
            rot_y.angle = self._yaw
            trans.xyz = (-self._cam_pos[0], -self._cam_pos[1], -self._cam_pos[2])

    def set_lighting(
        self,
        *,
        sun_dir: tuple[float, float, float] = (0.4, 0.8, 0.5),
        sun_color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        ambient: float = 0.65,
        lights: list[Any] | tuple[Any, ...] = (),
    ) -> None:
        """Обновить глобальный солнечный свет и до 8 точечных источников света."""
        from array import array

        self._sun_dir = (float(sun_dir[0]), float(sun_dir[1]), float(sun_dir[2]))
        self._sun_color = (
            float(sun_color[0]),
            float(sun_color[1]),
            float(sun_color[2]),
            float(sun_color[3]) if len(sun_color) >= 4 else 1.0,
        )
        self._ambient = float(ambient)

        pos_arr = array('f', [0.0] * 24)
        col_arr = array('f', [0.0] * 32)
        rad_arr = array('f', [0.0] * 8)

        cnt = 0
        for light in lights:
            if not getattr(light, 'enabled', True):
                continue
            pos_arr[cnt * 3] = float(light.x)
            pos_arr[cnt * 3 + 1] = float(light.y)
            pos_arr[cnt * 3 + 2] = float(light.z)

            rgba = light.color_rgba
            col_arr[cnt * 4] = rgba[0]
            col_arr[cnt * 4 + 1] = rgba[1]
            col_arr[cnt * 4 + 2] = rgba[2]
            col_arr[cnt * 4 + 3] = rgba[3]

            rad_arr[cnt] = float(light.radius)
            cnt += 1
            if cnt >= 8:
                break

        self._light_count = cnt
        self._light_pos_bytes = pos_arr.tobytes()
        self._light_color_bytes = col_arr.tobytes()
        self._light_radius_bytes = rad_arr.tobytes()

    def _upload_lighting(self, *_args: Any) -> None:
        from array import array
        from kivy.graphics.opengl import glUniform1f, glUniform3f, glUniform4f

        prog = glGetIntegerv(GL_CURRENT_PROGRAM)[0]
        if prog <= 0:
            return

        loc_sd = glGetUniformLocation(prog, b'u_sun_dir')
        if loc_sd >= 0:
            glUniform3f(loc_sd, self._sun_dir[0], self._sun_dir[1], self._sun_dir[2])

        loc_sc = glGetUniformLocation(prog, b'u_sun_color')
        if loc_sc >= 0:
            glUniform4f(loc_sc, self._sun_color[0], self._sun_color[1], self._sun_color[2], self._sun_color[3])

        loc_amb = glGetUniformLocation(prog, b'u_ambient')
        if loc_amb >= 0:
            glUniform1f(loc_amb, self._ambient)

        loc_cnt = glGetUniformLocation(prog, b'u_light_count')
        if loc_cnt >= 0:
            glUniform1i(loc_cnt, self._light_count)

        if self._light_count > 0:
            loc_lp = glGetUniformLocation(prog, b'u_light_pos')
            if loc_lp >= 0:
                glUniform3fv(loc_lp, 8, self._light_pos_bytes)
            loc_lc = glGetUniformLocation(prog, b'u_light_color')
            if loc_lc >= 0:
                glUniform4fv(loc_lc, 8, self._light_color_bytes)
            loc_lr = glGetUniformLocation(prog, b'u_light_radius')
            if loc_lr >= 0:
                glUniform1fv(loc_lr, 8, self._light_radius_bytes)

    def set_shader_uniform(self, shader: Any, name: str, value: Any) -> None:
        if isinstance(shader, _KivyShader3D):
            shader.ctx[name] = value

    def create_shader(self, asset: ShaderAsset) -> _KivyShader3D | None:
        try:
            ctx = RenderContext(
                use_parent_projection=False,
                use_parent_modelview=False,
                vs=asset.vertex_source,
                fs=asset.fragment_source,
            )
        except Exception as exc:
            print(f'[KivyGraphic3D] Shader compilation error ({asset.name}): {exc}')
            return None

        if not ctx.shader.success:
            print(f'[KivyGraphic3D] Shader failed to compile ({asset.name}): {ctx.shader.log}')
            return None

        ctx['projection_mat'] = self._proj_mat
        return _KivyShader3D(ctx)

    def set_lit_shader(self, shader: Any) -> None:
        if isinstance(shader, _KivyShader3D):
            self._root_ctx = shader.ctx
            self._root_ctx['projection_mat'] = self._proj_mat

    def clear(self) -> None:
        for ctx in self._pass_contexts:
            try:
                self._root_ctx.remove(ctx)
            except Exception:
                pass
        if self._root_ctx is not None:
            self._root_ctx.clear()
        self._camera_sync_refs.clear()
        self._pass_contexts.clear()
        self._active_target = None
        self._active_is_sub_ctx = False

    def begin_pass(self, shader: Any = None, *, clear_depth: bool = True, upload_lights: bool = True) -> None:
        cb = self._begin_3d if clear_depth else self._begin_3d_no_clear
        if shader is not None and isinstance(shader, _KivyShader3D):
            ctx = shader.ctx
            ctx.clear()
            ctx['projection_mat'] = self._proj_mat
            self._pass_contexts.append(ctx)
            self._active_target = ctx
            self._active_is_sub_ctx = True
            self._active_target.add(Callback(cb))
        else:
            self._active_target = self._root_ctx
            self._active_is_sub_ctx = False
            self._active_target.add(Callback(cb))

        if upload_lights:
            self._active_target.add(Callback(self._upload_lighting))

        self._active_target.add(PushMatrix())
        rot_p = Rotate(angle=self._pitch, axis=(1, 0, 0))
        rot_y = Rotate(angle=self._yaw, axis=(0, 1, 0))
        trans = Translate(-self._cam_pos[0], -self._cam_pos[1], -self._cam_pos[2])
        self._active_target.add(rot_p)
        self._active_target.add(rot_y)
        self._active_target.add(trans)
        self._camera_sync_refs.append((rot_p, rot_y, trans))

    def end_pass(self) -> None:
        if self._active_target is None:
            return
        self._active_target.add(PopMatrix())
        self._active_target.add(Callback(self._end_3d))
        if self._active_is_sub_ctx and self._root_ctx is not None:
            self._root_ctx.add(self._active_target)
        self._active_target = None
        self._active_is_sub_ctx = False

    def request_update(self) -> None:
        for ctx in self._pass_contexts:
            ctx.ask_update()
        if self._root_ctx is not None:
            self._root_ctx.ask_update()

    def create_node(
        self,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot_xyz: tuple[float, float, float] = (0.0, 0.0, 0.0),
        scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
        offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> _KivyNode3D:
        node = _KivyNode3D(pos, rot_xyz, scale, offset)
        if self._active_target is not None:
            self._active_target.add(node.ig)
        return node

    def update_node(
        self,
        node: _KivyNode3D,
        pos: tuple[float, float, float],
        rot_xyz: tuple[float, float, float],
        scale: tuple[float, float, float],
    ) -> None:
        node.trans.xyz = pos
        node.rot_x.angle = rot_xyz[0]
        node.rot_y.angle = rot_xyz[1]
        node.rot_z.angle = rot_xyz[2]
        node.scale.xyz = scale
        node.model_mat_bytes = _build_model_matrix_bytes(pos, rot_xyz, scale, node.offset)

    def set_node_bones(self, node: _KivyNode3D, matrices: Any, max_bones: int) -> None:
        if matrices is None or max_bones <= 0:
            return
        count = int(max_bones)
        try:
            n = matrices.shape[0] if hasattr(matrices, 'shape') else len(matrices) // 16
            count = min(count, int(n))
        except Exception:
            return

        def _upload_bones(*_args: Any) -> None:
            glEnable(GL_DEPTH_TEST)
            glEnable(GL_CULL_FACE)
            prog = glGetIntegerv(GL_CURRENT_PROGRAM)[0]
            loc = glGetUniformLocation(prog, b'u_bones')
            if loc >= 0:
                glUniformMatrix4fv(loc, count, False, matrices.tobytes())

        node.ig.add(Callback(_upload_bones))

    def add_mesh(
        self,
        node: _KivyNode3D,
        mesh: Mesh,
        *,
        texture: Texture | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        mode: str = 'triangles',
        double_sided: bool = False,
        dynamic: bool = False,
    ) -> KivyMesh | None:
        if mesh.vertices is None or mesh.indices is None or len(mesh.indices) == 0:
            return None

        if double_sided:
            node.ig.add(Callback(lambda *_: glDisable(GL_CULL_FACE)))

        native_tex = getattr(texture, 'native', texture) if texture is not None else None
        node.ig.add(Color(*color))
        k_mesh = KivyMesh(
            vertices=memoryview(mesh.vertices),
            indices=memoryview(mesh.indices),
            fmt=mesh.format.kivy_fmt,
            mode=mode,
            texture=native_tex,
        )
        node.ig.add(k_mesh)

        if double_sided:
            node.ig.add(Callback(lambda *_: glEnable(GL_CULL_FACE)))

        return k_mesh

    def update_mesh_vertices(self, mesh_handle: KivyMesh, vertices: Any) -> None:
        if vertices is not None:
            mesh_handle.vertices = memoryview(vertices)
            mesh_handle.flag_update()

    def close_node(self, node: _KivyNode3D) -> None:
        """Finalize node matrix stack (called by Scene3DRenderer after adding meshes)."""
        node.ig.add(PopMatrix())

    # ------------------------------------------------------------------ #
    #  OpenGL State Callbacks
    # ------------------------------------------------------------------ #

    @staticmethod
    def _begin_3d(*_args: Any) -> None:
        glEnable(GL_DEPTH_TEST)
        glClear(GL_DEPTH_BUFFER_BIT)

    @staticmethod
    def _begin_3d_no_clear(*_args: Any) -> None:
        glEnable(GL_DEPTH_TEST)

    @staticmethod
    def _end_3d(*_args: Any) -> None:
        glDisable(GL_CULL_FACE)
        glDisable(GL_DEPTH_TEST)
