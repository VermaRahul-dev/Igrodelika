from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from asset_kit.manager.asset_manager import AssetManager

from ..graphic3d import Graphic3D, Mesh3DHandle, Node3DHandle, Shader3DHandle


@dataclass(slots=True)
class _EntityNode3D:
    entity: Any
    node: Node3DHandle
    meshes: list[tuple[Mesh3DHandle, Any]] = field(default_factory=list)


class Scene3DRenderer:
    """Backend-agnostic 3D scene renderer synchronizing `World3D` entities with Graphic3D."""

    def __init__(
        self,
        g3d: Graphic3D,
        assets: AssetManager | None = None,
        *,
        lit_shader: str = 'lit3d',
        skinned_shader: str = 'skinned3d',
        fov: float = 60.0,
        near: float = 0.05,
        far: float = 180.0,
    ) -> None:
        self.g3d = g3d
        self.assets = assets or AssetManager.default()
        self.fov: float = float(fov)
        self.near: float = float(near)
        self.far: float = float(far)
        self._viewport_size: tuple[float, float] = (800.0, 600.0)

        self.cam_pos: list[float] = [0.0, 1.6, 4.0]
        self.yaw: float = 0.0
        self.pitch: float = 0.0

        self._skinned_shader_name: str = skinned_shader
        self._skinned_shader: Shader3DHandle | None = None

        shader_lit = self.assets.load_shader(lit_shader)
        lit_handle = self.g3d.create_shader(shader_lit)
        if lit_handle is not None:
            self.g3d.set_lit_shader(lit_handle)

        self._world: Any = None
        self._static_models: list[
            tuple[Any, tuple[float, float, float], float, float, tuple[float, float, float]]
        ] = []

        self._regular_nodes: list[_EntityNode3D] = []
        self._skinned_nodes: list[_EntityNode3D] = []
        self._custom_shaders: dict[str, Shader3DHandle] = {}
        self._custom_shader_nodes: list[tuple[_EntityNode3D, Shader3DHandle]] = []

    @property
    def canvas(self) -> Any:
        """Convenience accessor for attaching the underlying canvas to a UI widget."""
        return self.g3d.native_canvas

    def set_viewport(self, width: float, height: float) -> None:
        """Update perspective projection matrix from viewport dimensions."""
        aspect = float(width) / float(height or 1.0)
        self.g3d.set_perspective(self.fov, aspect, self.near, self.far)

    def add_static_model(
        self,
        model: Any,
        *,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        scale: float = 1.0,
        rot_y: float = 0.0,
        offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> None:
        """Register static scene geometry (walls, floors, rooms) drawn before dynamic entities."""
        self._static_models.append((model, pos, float(scale), float(rot_y), offset))

    def clear_static_models(self) -> None:
        self._static_models.clear()

    def attach_world(self, world: Any) -> None:
        """Bind a `World3D` instance, apply its camera settings, static geometry, and build render nodes."""
        self._world = world
        active_cam = getattr(world, 'active_camera', None)
        if active_cam is not None:
            self.cam_pos = [active_cam.x, active_cam.y, active_cam.z]
            self.yaw = active_cam.yaw
            self.pitch = active_cam.pitch

        world_statics = getattr(world, 'static_models', None)
        if isinstance(world_statics, list):
            self._static_models.clear()
            for model, pos, scale, rot_y, offset in world_statics:
                self.add_static_model(model, pos=pos, scale=scale, rot_y=rot_y, offset=offset)

        self.rebuild()

    def _sync_lighting(self) -> None:
        """Push global sky/sun/moon state and world point lights into Graphic3D."""
        if self._world is None or not hasattr(self.g3d, 'set_lighting'):
            return

        sky = next(
            (e for e in self._world.entities if not e.destroyed and hasattr(e, 'cycle')),
            None,
        )
        if sky is not None and getattr(sky, 'cycle', None) is not None:
            cycle = sky.cycle
            s_dir = tuple(float(v) for v in cycle.sun_dir)
            s_col = tuple(float(v) for v in cycle.sun_color)
            m_dir = tuple(float(v) for v in getattr(cycle, 'moon_dir', (-s_dir[0], -s_dir[1], -s_dir[2])))
            m_col = tuple(float(v) for v in getattr(cycle, 'moon_color', (0.78, 0.86, 1.0, 1.0)))

            # Blend directional light between Sun (day) and Moon (night)
            if s_dir[1] >= -0.05:
                active_dir = s_dir
                active_col = s_col
            else:
                active_dir = m_dir
                moon_strength = 0.45 * abs(float(getattr(cycle, 'moon_phase', 0.5)))
                active_col = (m_col[0] * moon_strength, m_col[1] * moon_strength, m_col[2] * moon_strength, 1.0)

            # Attenuate direct sky light under thick cloud cover
            cloud_shade = 1.0 - float(getattr(cycle, 'cloud_coverage', 0.0)) * float(getattr(cycle, 'cloud_density', 0.0)) * 0.7
            sun_dir = active_dir
            sun_col = (
                active_col[0] * cloud_shade,
                active_col[1] * cloud_shade,
                active_col[2] * cloud_shade,
                active_col[3] if len(active_col) >= 4 else 1.0,
            )
            ambient = float(getattr(cycle, 'ambient', 0.55)) * (0.65 + 0.35 * cloud_shade)
        else:
            sun_dir = (0.4, 0.8, 0.5)
            sun_col = (1.0, 1.0, 1.0, 1.0)
            ambient = 0.55

        lights = getattr(self._world, 'lights', None) or ()
        self.g3d.set_lighting(
            sun_dir=sun_dir,
            sun_color=sun_col,
            ambient=ambient,
            lights=lights,
        )


    def rebuild(self) -> None:
        """Rebuild render nodes for static scene models and `World3D` entities."""
        self.g3d.clear()
        self._regular_nodes.clear()
        self._skinned_nodes.clear()
        self._custom_shader_nodes.clear()
        self._skinned_shader = None

        self.g3d.set_camera(
            (self.cam_pos[0], self.cam_pos[1], self.cam_pos[2]),
            self.yaw,
            self.pitch,
        )
        self._sync_lighting()

        regular_entities: list[Any] = []
        skinned_entities: list[Any] = []
        custom_shader_entities: list[tuple[Any, Any]] = []

        if self._world is not None:
            for ent in self._world.entities:
                if ent.destroyed or not ent.visible or ent.render_model is None:
                    continue
                primary = getattr(ent.render_model, 'primary_part', None)
                part_shader = getattr(primary, 'shader', None) if primary is not None else None
                if ent.is_skinned_gpu:
                    skinned_entities.append(ent)
                elif part_shader is not None:
                    custom_shader_entities.append((ent, part_shader))
                else:
                    regular_entities.append(ent)

        # 1. Основной проход: статика + обычные / CPU-анимированные модели
        self.g3d.begin_pass(None)
        for model, pos, sc, ry, off in self._static_models:
            self._emit_static_model(model, pos, sc, ry, off)

        for ent in regular_entities:
            node_rec = self._emit_entity(ent, track_cpu_meshes=True, bind_bones=False)
            self._regular_nodes.append(node_rec)
        self.g3d.end_pass()

        # 2. Проход для GPU-skinned моделей (НЕ очищаем буфер глубины стен!)
        if skinned_entities:
            first_ent = skinned_entities[0]
            primary = getattr(first_ent.model, 'primary_part', None)
            char_shader = (
                primary.shader
                if primary is not None and getattr(primary, 'shader', None) is not None
                else self.assets.load_shader(self._skinned_shader_name)
            )
            self._skinned_shader = self.g3d.create_shader(char_shader)
            self.g3d.begin_pass(self._skinned_shader, clear_depth=False)

            for ent in skinned_entities:
                node_rec = self._emit_entity(ent, track_cpu_meshes=False, bind_bones=True)
                self._skinned_nodes.append(node_rec)

            self.g3d.end_pass()

        # 3. Проход для сущностей со своим шейдером (sky3d и др.)
        for ent, shader_asset in custom_shader_entities:
            sh_key = getattr(shader_asset, 'name', str(id(shader_asset)))
            sh_handle = self._custom_shaders.get(sh_key)
            if sh_handle is None:
                sh_handle = self.g3d.create_shader(shader_asset)
                if sh_handle is not None:
                    self._custom_shaders[sh_key] = sh_handle
            if sh_handle is None:
                continue

            uniforms = getattr(ent, 'shader_uniforms', None)
            if isinstance(uniforms, dict):
                for u_name, u_val in uniforms.items():
                    self.g3d.set_shader_uniform(sh_handle, u_name, u_val)

            self.g3d.begin_pass(sh_handle, clear_depth=False, upload_lights=False)
            node_rec = self._emit_entity(ent, track_cpu_meshes=False, bind_bones=False)
            self.g3d.end_pass()
            self._custom_shader_nodes.append((node_rec, sh_handle))


    def sync(self) -> None:
        """Synchronize camera transforms, lighting, entity transforms, and skeletal pose buffers."""
        if self._world is not None:
            expected_count = sum(
                1
                for e in self._world.entities
                if not e.destroyed and e.visible and e.render_model is not None
            )
            current_count = (
                len(self._regular_nodes)
                + len(self._skinned_nodes)
                + len(self._custom_shader_nodes)
            )
            if expected_count != current_count:
                self.rebuild()

            active_cam = self._world.active_camera
            if active_cam is not None:
                self.cam_pos[0] = active_cam.x
                self.cam_pos[1] = active_cam.y
                self.cam_pos[2] = active_cam.z
                self.yaw = active_cam.yaw
                self.pitch = active_cam.pitch

        self.g3d.set_camera(
            (self.cam_pos[0], self.cam_pos[1], self.cam_pos[2]),
            self.yaw,
            self.pitch,
        )
        self._sync_lighting()

        for rec in self._regular_nodes:
            self._sync_node_transform(rec)
            anim = getattr(rec.entity, 'animator', None)
            if anim is not None and not anim.gpu_skinning:
                for mesh_handle, part in rec.meshes:
                    if part.mesh is not None and part.mesh.vertices is not None:
                        self.g3d.update_mesh_vertices(mesh_handle, part.mesh.vertices)

        for rec in self._skinned_nodes:
            self._sync_node_transform(rec)

        for rec, sh_handle in self._custom_shader_nodes:
            self._sync_node_transform(rec)
            uniforms = getattr(rec.entity, 'shader_uniforms', None)
            if isinstance(uniforms, dict):
                for u_name, u_val in uniforms.items():
                    self.g3d.set_shader_uniform(sh_handle, u_name, u_val)

        self.g3d.request_update()

    def _sync_node_transform(self, rec: _EntityNode3D) -> None:
        tf = rec.entity.transform
        self.g3d.update_node(
            rec.node,
            (tf.tx, tf.ty, tf.tz),
            (tf.rx, tf.ry, tf.rz),
            (tf.sx, tf.sy, tf.sz),
        )

    def _emit_static_model(
        self,
        model: Any,
        pos: tuple[float, float, float],
        scale: float,
        rot_y: float,
        offset: tuple[float, float, float],
    ) -> None:
        node = self.g3d.create_node(
            pos=pos,
            rot_xyz=(0.0, rot_y, 0.0),
            scale=(scale, scale, scale),
            offset=offset,
        )
        for part in model.iter_parts():
            if part.mesh is None or part.mesh.vertices is None:
                continue
            self.g3d.add_mesh(
                node,
                part.mesh,
                texture=part.texture,
                color=tuple(part.color),  # type: ignore[arg-type]
                mode=part.draw_mode,
                double_sided=bool(part.double_sided),
                dynamic=False,
            )
        self.g3d.close_node(node)

    def _emit_entity(
        self,
        entity: Any,
        *,
        track_cpu_meshes: bool,
        bind_bones: bool,
    ) -> _EntityNode3D:
        tf = entity.transform
        off = getattr(entity, 'model_offset', (0.0, 0.0, 0.0))
        node = self.g3d.create_node(
            pos=(tf.tx, tf.ty, tf.tz),
            rot_xyz=(tf.rx, tf.ry, tf.rz),
            scale=(tf.sx, tf.sy, tf.sz),
            offset=off,
        )

        if bind_bones:
            anim = getattr(entity, 'animator', None)
            if anim is not None and getattr(anim, 'gpu_skinning', False):
                self.g3d.set_node_bones(node, anim.skin_matrices, anim.max_bones)

        tracked: list[tuple[Mesh3DHandle, Any]] = []
        for part in entity.render_model.iter_parts():
            if part.mesh is None or part.mesh.vertices is None:
                continue
            handle = self.g3d.add_mesh(
                node,
                part.mesh,
                texture=part.texture,
                color=tuple(part.color),  # type: ignore[arg-type]
                mode=part.draw_mode,
                double_sided=bool(part.double_sided),
                dynamic=track_cpu_meshes,
            )
            if track_cpu_meshes and handle is not None:
                tracked.append((handle, part))

        self.g3d.close_node(node)

        return _EntityNode3D(entity=entity, node=node, meshes=tracked)
