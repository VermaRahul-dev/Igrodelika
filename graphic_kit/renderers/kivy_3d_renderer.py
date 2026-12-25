# """Platform-isolated Kivy OpenGL 3D renderer for World3D and GameObject3D."""

# from __future__ import annotations

# from dataclasses import dataclass, field
# from typing import Any

# from kivy.graphics import (
#     Callback,
#     Color,
#     Mesh,
#     PopMatrix,
#     PushMatrix,
#     RenderContext,
#     Rotate,
#     Scale,
#     Translate,
# )
# from kivy.graphics.opengl import (
#     GL_CULL_FACE,
#     GL_CURRENT_PROGRAM,
#     GL_DEPTH_BUFFER_BIT,
#     GL_DEPTH_TEST,
#     glClear,
#     glDisable,
#     glEnable,
#     glGetIntegerv,
#     glGetUniformLocation,
#     glUniformMatrix4fv,
# )
# from kivy.graphics.transformation import Matrix

# from asset_kit.manager.asset_manager import AssetManager


# @dataclass
# class _EntityRenderNode:
#     entity: Any
#     trans: Translate
#     rot_y: Rotate
#     rot_x: Rotate
#     rot_z: Rotate
#     scale: Scale
#     meshes: list[tuple[Mesh, Any]] = field(default_factory=list)


# class Kivy3DRenderer:
#     """Decoupled Kivy 3D rendering backend synchronizing `World3D` entities with OpenGL meshes."""

#     def __init__(
#         self,
#         assets: AssetManager | None = None,
#         *,
#         lit_shader: str = "lit3d",
#         skinned_shader: str = "skinned3d",
#         fov: float = 60.0,
#         near: float = 0.1,
#         far: float = 100.0,
#     ) -> None:
#         self.assets = assets or AssetManager.default()
#         self.fov: float = float(fov)
#         self.near: float = float(near)
#         self.far: float = float(far)

#         self.cam_pos: list[float] = [0.0, 1.6, 4.0]
#         self.yaw: float = 0.0
#         self.pitch: float = 0.0

#         shader_lit = self.assets.load_shader(lit_shader)
#         self.canvas = RenderContext(
#             use_parent_projection=False,
#             use_parent_modelview=False,
#             vs=shader_lit.vertex_source,
#             fs=shader_lit.fragment_source,
#         )

#         self._skinned_shader_name: str = skinned_shader
#         self.skinned_canvas: RenderContext | None = None
#         self._active_skinned_animator: Any = None

#         self._world: Any = None
#         self._static_models: list[tuple[Any, tuple[float, float, float], float, float, tuple[float, float, float]]] = []
#         self._regular_nodes: list[_EntityRenderNode] = []
#         self._skinned_nodes: list[_EntityRenderNode] = []

#         self._rot_pitch: Rotate | None = None
#         self._rot_yaw: Rotate | None = None
#         self._trans_cam: Translate | None = None
#         self._sk_rot_pitch: Rotate | None = None
#         self._sk_rot_yaw: Rotate | None = None
#         self._sk_trans_cam: Translate | None = None

#     def set_viewport(self, width: float, height: float) -> None:
#         """Update perspective projection matrix on main and skinned contexts."""
#         aspect = float(width) / float(height or 1.0)
#         proj = Matrix()
#         proj.perspective(self.fov, aspect, self.near, self.far)
#         self.canvas["projection_mat"] = proj
#         if self.skinned_canvas is not None:
#             self.skinned_canvas["projection_mat"] = proj

#     def add_static_model(
#         self,
#         model: Any,
#         *,
#         pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
#         scale: float = 1.0,
#         rot_y: float = 0.0,
#         offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
#     ) -> None:
#         """Register static scene geometry (walls, floors, rooms) drawn before dynamic entities."""
#         self._static_models.append((model, pos, float(scale), float(rot_y), offset))

#     def clear_static_models(self) -> None:
#         self._static_models.clear()

#     def attach_world(self, world: Any) -> None:
#         """Bind a `World3D` instance, apply its camera settings, and build render instructions."""
#         self._world = world
#         cam_cfg = getattr(world, "camera_config", None)
#         if isinstance(cam_cfg, dict):
#             pos = cam_cfg.get("position") or cam_cfg.get("pos")
#             if isinstance(pos, (list, tuple)) and len(pos) >= 3:
#                 self.cam_pos = [float(pos[0]), float(pos[1]), float(pos[2])]
#             if "yaw" in cam_cfg:
#                 self.yaw = float(cam_cfg["yaw"])
#             if "pitch" in cam_cfg:
#                 self.pitch = float(cam_cfg["pitch"])
#         self.rebuild()


#     def rebuild(self) -> None:
#         """Rebuild Kivy instruction trees for static scene models and `World3D` entities."""
#         self.canvas.clear()
#         self._regular_nodes.clear()
#         self._skinned_nodes.clear()
#         self.skinned_canvas = None

#         regular_entities: list[Any] = []
#         skinned_entities: list[Any] = []
#         if self._world is not None:
#             for ent in self._world.entities:
#                 if getattr(ent, "destroyed", False) or not getattr(ent, "visible", True):
#                     continue
#                 if getattr(ent, "render_model", None) is None:
#                     continue
#                 if getattr(ent, "is_skinned_gpu", False):
#                     skinned_entities.append(ent)
#                 else:
#                     regular_entities.append(ent)

#         with self.canvas:
#             Callback(self._begin_3d)
#             PushMatrix()
#             self._rot_pitch = Rotate(angle=self.pitch, axis=(1, 0, 0))
#             self._rot_yaw = Rotate(angle=self.yaw, axis=(0, 1, 0))
#             self._trans_cam = Translate(-self.cam_pos[0], -self.cam_pos[1], -self.cam_pos[2])

#             for model, pos, sc, ry, off in self._static_models:
#                 self._emit_static_model(model, pos, sc, ry, off)

#             for ent in regular_entities:
#                 node = self._emit_entity(ent, track_cpu_meshes=True)
#                 self._regular_nodes.append(node)

#             PopMatrix()
#             Callback(self._end_3d)

#         if skinned_entities:
#             first_ent = skinned_entities[0]
#             primary = getattr(first_ent.model, "primary_part", None)
#             char_shader = (
#                 primary.shader
#                 if primary is not None and getattr(primary, "shader", None) is not None
#                 else self.assets.load_shader(self._skinned_shader_name)
#             )
#             self.skinned_canvas = RenderContext(
#                 use_parent_projection=False,
#                 use_parent_modelview=False,
#                 vs=char_shader.vertex_source,
#                 fs=char_shader.fragment_source,
#             )
#             with self.skinned_canvas:
#                 PushMatrix()
#                 self._sk_rot_pitch = Rotate(angle=self.pitch, axis=(1, 0, 0))
#                 self._sk_rot_yaw = Rotate(angle=self.yaw, axis=(0, 1, 0))
#                 self._sk_trans_cam = Translate(-self.cam_pos[0], -self.cam_pos[1], -self.cam_pos[2])

#                 for ent in skinned_entities:
#                     anim = getattr(ent, "animator", None)
#                     Callback(lambda *_a, a=anim: self._begin_skinned(a))
#                     node = self._emit_entity(ent, track_cpu_meshes=False)
#                     self._skinned_nodes.append(node)

#                 PopMatrix()
#                 Callback(self._end_3d)

#             self.canvas.add(self.skinned_canvas)

#     def sync(self) -> None:
#         """Synchronize camera transforms, entity transforms, and skeletal pose buffers."""
#         if self._world is not None:
#             expected_count = sum(
#                 1
#                 for e in self._world.entities
#                 if not getattr(e, "destroyed", False)
#                 and getattr(e, "visible", True)
#                 and getattr(e, "render_model", None) is not None
#             )
#             if expected_count != len(self._regular_nodes) + len(self._skinned_nodes):
#                 self.rebuild()

#         if self._rot_pitch is not None:
#             self._rot_pitch.angle = self.pitch
#             self._rot_yaw.angle = self.yaw  # type: ignore[union-attr]
#             self._trans_cam.xyz = (-self.cam_pos[0], -self.cam_pos[1], -self.cam_pos[2])  # type: ignore[union-attr]

#         if self.skinned_canvas is not None and self._sk_rot_pitch is not None:
#             self._sk_rot_pitch.angle = self.pitch
#             self._sk_rot_yaw.angle = self.yaw  # type: ignore[union-attr]
#             self._sk_trans_cam.xyz = (-self.cam_pos[0], -self.cam_pos[1], -self.cam_pos[2])  # type: ignore[union-attr]

#         for node in self._regular_nodes:
#             self._sync_node_transform(node)
#             anim = getattr(node.entity, "animator", None)
#             if anim is not None and not anim.gpu_skinning:
#                 for k_mesh, part in node.meshes:
#                     if part.mesh is not None and part.mesh.vertices is not None:
#                         k_mesh.vertices = memoryview(part.mesh.vertices)
#                         k_mesh.flag_update()

#         for node in self._skinned_nodes:
#             self._sync_node_transform(node)

#         if self.skinned_canvas is not None and self._skinned_nodes:
#             self.skinned_canvas.ask_update()
#         self.canvas.ask_update()

#     @staticmethod
#     def _sync_node_transform(node: _EntityRenderNode) -> None:
#         tf = node.entity.transform
#         node.trans.xyz = (tf.tx, tf.ty, tf.tz)
#         node.rot_y.angle = tf.ry
#         node.rot_x.angle = tf.rx
#         node.rot_z.angle = tf.rz
#         node.scale.xyz = (tf.sx, tf.sy, tf.sz)

#     @staticmethod
#     def _begin_3d(*_args: Any) -> None:
#         glEnable(GL_DEPTH_TEST)
#         glEnable(GL_CULL_FACE)
#         glClear(GL_DEPTH_BUFFER_BIT)

#     @staticmethod
#     def _begin_skinned(animator: Any) -> None:
#         glEnable(GL_DEPTH_TEST)
#         glEnable(GL_CULL_FACE)
#         if animator is not None and animator.gpu_skinning:
#             prog = glGetIntegerv(GL_CURRENT_PROGRAM)[0]
#             loc = glGetUniformLocation(prog, b"u_bones")
#             if loc >= 0:
#                 glUniformMatrix4fv(
#                     loc,
#                     animator.max_bones,
#                     False,
#                     animator.skin_matrices.tobytes(),
#                 )

#     @staticmethod
#     def _end_3d(*_args: Any) -> None:
#         glDisable(GL_CULL_FACE)
#         glDisable(GL_DEPTH_TEST)

#     @staticmethod
#     def _emit_static_model(
#         model: Any,
#         pos: tuple[float, float, float],
#         scale: float,
#         rot_y: float,
#         offset: tuple[float, float, float],
#     ) -> None:
#         PushMatrix()
#         Translate(*pos)
#         if rot_y:
#             Rotate(angle=rot_y, axis=(0, 1, 0))
#         if scale != 1.0:
#             Scale(scale, scale, scale)
#         if offset != (0.0, 0.0, 0.0):
#             Translate(*offset)

#         for part in model.iter_parts():
#             if part.mesh is None or part.mesh.vertices is None:
#                 continue
#             if part.double_sided:
#                 Callback(lambda *_: glDisable(GL_CULL_FACE))
#             kivy_tex = part.texture.native if part.texture is not None else None
#             Color(*part.color)
#             Mesh(
#                 vertices=memoryview(part.mesh.vertices),
#                 indices=memoryview(part.mesh.indices),
#                 fmt=part.mesh.format.kivy_fmt,
#                 mode=part.draw_mode,
#                 texture=kivy_tex,
#             )
#             if part.double_sided:
#                 Callback(lambda *_: glEnable(GL_CULL_FACE))
#         PopMatrix()

#     @staticmethod
#     def _emit_entity(entity: Any, *, track_cpu_meshes: bool) -> _EntityRenderNode:
#         tf = entity.transform
#         PushMatrix()
#         trans = Translate(tf.tx, tf.ty, tf.tz)
#         rot_y = Rotate(angle=tf.ry, axis=(0, 1, 0))
#         rot_x = Rotate(angle=tf.rx, axis=(1, 0, 0))
#         rot_z = Rotate(angle=tf.rz, axis=(0, 0, 1))
#         scale = Scale(tf.sx, tf.sy, tf.sz)

#         off = getattr(entity, "model_offset", (0.0, 0.0, 0.0))
#         if off != (0.0, 0.0, 0.0):
#             Translate(*off)

#         tracked: list[tuple[Mesh, Any]] = []
#         for part in entity.render_model.iter_parts():
#             if part.mesh is None or part.mesh.vertices is None:
#                 continue
#             if part.double_sided:
#                 Callback(lambda *_: glDisable(GL_CULL_FACE))
#             kivy_tex = part.texture.native if part.texture is not None else None
#             Color(*part.color)
#             k_mesh = Mesh(
#                 vertices=memoryview(part.mesh.vertices),
#                 indices=memoryview(part.mesh.indices),
#                 fmt=part.mesh.format.kivy_fmt,
#                 mode=part.draw_mode,
#                 texture=kivy_tex,
#             )
#             if track_cpu_meshes:
#                 tracked.append((k_mesh, part))
#             if part.double_sided:
#                 Callback(lambda *_: glEnable(GL_CULL_FACE))
#         PopMatrix()

#         return _EntityRenderNode(
#             entity=entity,
#             trans=trans,
#             rot_y=rot_y,
#             rot_x=rot_x,
#             rot_z=rot_z,
#             scale=scale,
#             meshes=tracked,
#         )
