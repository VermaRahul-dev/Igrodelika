from __future__ import annotations

from typing import Any

from kivy.graphics import (
    Callback,
    Color,
    Mesh as KivyMesh,
    PopMatrix,
    PushMatrix,
    RenderContext,
    Rotate,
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
    glUniformMatrix4fv,
)
from kivy.graphics.transformation import Matrix

from backend.kivy.g3d._kivy_shader3d import _KivyShader3D
from backend.kivy.g3d.instanced_batch import KivyInstancedBatch
from backend.kivy.g3d.lighting import KivyLightingState
from backend.kivy.g3d.node3d import KivyNode3D
from di.engine import Engine
from graphic_kit.g3d.graphic3d import Graphic3D
from graphic_kit.g3d.m3d.mesh import Mesh
from graphic_kit.shaders.shader import ShaderAsset
from graphic_kit.textures.texture import Texture


class KivyGraphic3D(Graphic3D):
    """
    Kivy OpenGL implementation of the abstract `Graphic3D` rendering pipeline.

    Architecture Overview for 3D Rendering in Kivy:
    -----------------------------------------------
    Kivy is fundamentally a 2D UI framework built on top of OpenGL. To render 3D
    worlds inside it cleanly, `KivyGraphic3D` orchestrates:
      1. **Projection & View Matrices:** Replaces Kivy's default 2D orthographic
         projection with a 3D perspective frustum (`set_perspective`) and applies
         inverse camera transforms (`set_camera`) before drawing scene nodes.
      2. **Depth Testing:** Explicitly enables `GL_DEPTH_TEST` at the start of a 3D
         pass and disables it at the end (`_begin_3d` / `_end_3d`) so 2D UI widgets
         drawn afterward are not clipped by the 3D depth buffer.
      3. **Render Passes:** Supports multiple shader passes per frame (e.g. standard
         lit geometry, GPU-skinned characters, and custom animated foliage/sky shaders).
      4. **Dual Batching / Instancing:** Uses hardware GPU instancing (`KivyInstancedBatch`)
         when supported by the driver (`Engine.gl.supports_instancing`), and seamlessly
         falls back to CPU-baked static batching on older hardware.
    """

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

        # Вынесенное состояние солнечного и точечного освещения
        self._lighting = KivyLightingState()

    @property
    def native_canvas(self) -> RenderContext:
        """Return (and lazily initialize) the root Kivy `RenderContext` for 3D drawing."""
        if self._root_ctx is None:
            from backend.kivy.kivy_gl_caps import detect_and_store_kivy_gl

            self._root_ctx = RenderContext(use_parent_projection=False, use_parent_modelview=False)
            self._root_ctx['projection_mat'] = self._proj_mat
            # Гарантируем определение возможностей OpenGL при создании контекста
            detect_and_store_kivy_gl()
        return self._root_ctx

    # ------------------------------------------------------------------ #
    #  Camera & Projection
    # ------------------------------------------------------------------ #

    def set_perspective(self, fov: float, aspect: float, near: float, far: float) -> None:
        """Configure the 3D perspective projection matrix across all active shader passes."""
        proj = Matrix()
        proj.perspective(float(fov), float(aspect), float(near), float(far))
        self._proj_mat = proj
        if self._root_ctx is not None:
            self._root_ctx['projection_mat'] = proj
        for ctx in self._pass_contexts:
            ctx['projection_mat'] = proj

    def set_camera(self, pos: tuple[float, float, float], yaw: float, pitch: float) -> None:
        """Update the 3D camera position and Euler angles (in degrees) across all passes."""
        self._cam_pos = (float(pos[0]), float(pos[1]), float(pos[2]))
        self._yaw = float(yaw)
        self._pitch = float(pitch)
        for rot_p, rot_y, trans in self._camera_sync_refs:
            rot_p.angle = self._pitch
            rot_y.angle = self._yaw
            trans.xyz = (-self._cam_pos[0], -self._cam_pos[1], -self._cam_pos[2])

    # ------------------------------------------------------------------ #
    #  Lighting
    # ------------------------------------------------------------------ #

    def set_lighting(
        self,
        *,
        sun_dir: tuple[float, float, float] = (0.4, 0.8, 0.5),
        sun_color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        ambient: float = 0.65,
        lights: list[Any] | tuple[Any, ...] = (),
    ) -> None:
        """Update directional sunlight and up to 8 dynamic point lights."""
        self._lighting.update(
            sun_dir=sun_dir,
            sun_color=sun_color,
            ambient=ambient,
            lights=lights,
        )

    # ------------------------------------------------------------------ #
    #  Shaders & Render Passes
    # ------------------------------------------------------------------ #

    def set_shader_uniform(self, shader: Any, name: str, value: Any) -> None:
        """Upload a named uniform value into a custom 3D shader context."""
        if isinstance(shader, _KivyShader3D):
            shader.set_uniform(name, value)

    def create_shader(self, asset: ShaderAsset) -> _KivyShader3D | None:
        """Compile a vertex/fragment `ShaderAsset` into an isolated Kivy `RenderContext`."""
        return _KivyShader3D.from_asset(asset, self._proj_mat)

    def set_lit_shader(self, shader: Any) -> None:
        """Assign the primary lit shader context as the root 3D canvas."""
        if isinstance(shader, _KivyShader3D):
            self._root_ctx = shader.ctx
            self._root_ctx['projection_mat'] = self._proj_mat

    def clear(self) -> None:
        """Clear all recorded draw instructions and reset active render passes."""
        for ctx in self._pass_contexts:
            try:
                if self._root_ctx is not None:
                    self._root_ctx.remove(ctx)
            except Exception:
                pass
        if self._root_ctx is not None:
            self._root_ctx.clear()
        self._camera_sync_refs.clear()
        self._pass_contexts.clear()
        self._active_target = None
        self._active_is_sub_ctx = False

    def begin_pass(
        self,
        shader: Any = None,
        *,
        clear_depth: bool = True,
        upload_lights: bool = True,
    ) -> None:
        """
        Begin recording 3D geometry instructions for a specific shader pass.

        Parameters
        ----------
        shader : _KivyShader3D | None
            Custom shader pass to target, or `None` to draw into the default lit pass.
        clear_depth : bool
            Whether to clear the OpenGL depth buffer at the start of this pass.
            Usually `True` for the first pass and `False` for subsequent overlay passes.
        upload_lights : bool
            Whether to bind scene sunlight and point light uniforms for this pass.
        """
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
            self._active_target.add(Callback(self._lighting.upload))

        # Применяем матрицу вида камеры (обратный порядок: поворот X -> поворот Y -> сдвиг)
        self._active_target.add(PushMatrix())
        rot_p = Rotate(angle=self._pitch, axis=(1, 0, 0))
        rot_y = Rotate(angle=self._yaw, axis=(0, 1, 0))
        trans = Translate(-self._cam_pos[0], -self._cam_pos[1], -self._cam_pos[2])
        self._active_target.add(rot_p)
        self._active_target.add(rot_y)
        self._active_target.add(trans)
        self._camera_sync_refs.append((rot_p, rot_y, trans))

    def end_pass(self) -> None:
        """Finalize the current 3D pass, restore matrix stack, and disable 3D depth test."""
        if self._active_target is None:
            return
        self._active_target.add(PopMatrix())
        self._active_target.add(Callback(self._end_3d))
        if self._active_is_sub_ctx and self._root_ctx is not None:
            self._root_ctx.add(self._active_target)
        self._active_target = None
        self._active_is_sub_ctx = False


    def request_update(self) -> None:
        """Trigger a Kivy canvas redraw across all active 3D contexts."""
        for ctx in self._pass_contexts:
            ctx.ask_update()
        if self._root_ctx is not None:
            self._root_ctx.ask_update()

    # ------------------------------------------------------------------ #
    #  Scene Nodes & Meshes
    # ------------------------------------------------------------------ #

    def create_node(
        self,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot_xyz: tuple[float, float, float] = (0.0, 0.0, 0.0),
        scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
        offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> KivyNode3D:
        """Create a transformable 3D scene node inside the active render pass."""
        node = KivyNode3D(pos, rot_xyz, scale, offset)
        if self._active_target is not None:
            self._active_target.add(node.ig)
        return node

    def update_node(
        self,
        node: KivyNode3D,
        pos: tuple[float, float, float],
        rot_xyz: tuple[float, float, float],
        scale: tuple[float, float, float],
    ) -> None:
        """Update an existing 3D node's position, Euler rotation, and scale."""
        node.update(pos, rot_xyz, scale)

    def set_node_bones(self, node: KivyNode3D, matrices: Any, max_bones: int) -> None:
        """Upload skeletal bone transform matrices (`u_bones`) for GPU skinning."""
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
            if prog > 0:
                loc = glGetUniformLocation(prog, b'u_bones')
                if loc >= 0:
                    glUniformMatrix4fv(loc, count, False, matrices.tobytes())

        node.ig.add(Callback(_upload_bones))

    def add_mesh(
        self,
        node: KivyNode3D,
        mesh: Mesh,
        *,
        texture: Texture | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        mode: str = 'triangles',
        double_sided: bool = False,
        dynamic: bool = False,
    ) -> KivyMesh | None:
        """Attach a standard indexed 3D mesh instruction to a scene node."""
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

    def add_instanced_mesh(
        self,
        node: KivyNode3D,
        mesh: Mesh,
        instances: Any,
        *,
        texture: Texture | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        mode: str = 'triangles',
        double_sided: bool = False,
    ) -> Any:
        """
        Attach an instanced 3D mesh batch to a scene node.

        Uses hardware GPU instancing (`KivyInstancedBatch`) when supported by the
        active OpenGL context (`Engine.gl.supports_instancing`), otherwise falls
        back transparently to CPU-baked static batching via `super().add_instanced_mesh`.
        """
        if mesh.vertices is None or mesh.indices is None or instances is None or len(instances) == 0:
            return None

        if not Engine.gl.supports_instancing or mode != 'triangles':
            return super().add_instanced_mesh(
                node,
                mesh,
                instances,
                texture=texture,
                color=color,
                mode=mode,
                double_sided=double_sided,
            )

        if double_sided:
            node.ig.add(Callback(lambda *_: glDisable(GL_CULL_FACE)))

        native_tex = getattr(texture, 'native', texture) if texture is not None else None
        node.ig.add(Color(*color))

        batch = KivyInstancedBatch(mesh, instances, texture=native_tex)
        node.ig.add(Callback(batch.draw))

        if double_sided:
            node.ig.add(Callback(lambda *_: glEnable(GL_CULL_FACE)))

        return batch


    def update_mesh_vertices(self, mesh_handle: KivyMesh, vertices: Any) -> None:
        """Upload updated vertex buffer data for a CPU-animated dynamic mesh."""
        if vertices is not None:
            mesh_handle.vertices = memoryview(vertices)
            mesh_handle.flag_update()

    def close_node(self, node: KivyNode3D) -> None:
        """Finalize the node's matrix stack after all child meshes have been attached."""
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

