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
        near: float = 0.1,
        far: float = 100.0,
    ) -> None:
        self.g3d = g3d
        self.assets = assets or AssetManager.default()
        self.fov: float = float(fov)
        self.near: float = float(near)
        self.far: float = float(far)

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
        """Bind a `World3D` instance, apply its camera settings, and build render nodes."""
        self._world = world
        cam_cfg = getattr(world, 'camera_config', None)
        if isinstance(cam_cfg, dict):
            pos = cam_cfg.get('position') or cam_cfg.get('pos')
            if isinstance(pos, (list, tuple)) and len(pos) >= 3:
                self.cam_pos = [float(pos[0]), float(pos[1]), float(pos[2])]
            if 'yaw' in cam_cfg:
                self.yaw = float(cam_cfg['yaw'])
            if 'pitch' in cam_cfg:
                self.pitch = float(cam_cfg['pitch'])
        self.rebuild()

    def rebuild(self) -> None:
        """Rebuild render nodes for static scene models and `World3D` entities."""
        self.g3d.clear()
        self._regular_nodes.clear()
        self._skinned_nodes.clear()
        self._skinned_shader = None

        self.g3d.set_camera(
            (self.cam_pos[0], self.cam_pos[1], self.cam_pos[2]),
            self.yaw,
            self.pitch,
        )

        regular_entities: list[Any] = []
        skinned_entities: list[Any] = []
        if self._world is not None:
            for ent in self._world.entities:
                if getattr(ent, 'destroyed', False) or not getattr(ent, 'visible', True):
                    continue
                if getattr(ent, 'render_model', None) is None:
                    continue
                if getattr(ent, 'is_skinned_gpu', False):
                    skinned_entities.append(ent)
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

        # 2. Отдельный проход для GPU-skinned моделей
        if skinned_entities:
            first_ent = skinned_entities[0]
            primary = getattr(first_ent.model, 'primary_part', None)
            char_shader = (
                primary.shader
                if primary is not None and getattr(primary, 'shader', None) is not None
                else self.assets.load_shader(self._skinned_shader_name)
            )
            self._skinned_shader = self.g3d.create_shader(char_shader)
            self.g3d.begin_pass(self._skinned_shader)

            for ent in skinned_entities:
                node_rec = self._emit_entity(ent, track_cpu_meshes=False, bind_bones=True)
                self._skinned_nodes.append(node_rec)

            self.g3d.end_pass()

    def sync(self) -> None:
        """Synchronize camera transforms, entity transforms, and skeletal pose buffers."""
        if self._world is not None:
            expected_count = sum(
                1
                for e in self._world.entities
                if not getattr(e, 'destroyed', False)
                and getattr(e, 'visible', True)
                and getattr(e, 'render_model', None) is not None
            )
            if expected_count != len(self._regular_nodes) + len(self._skinned_nodes):
                self.rebuild()

        self.g3d.set_camera(
            (self.cam_pos[0], self.cam_pos[1], self.cam_pos[2]),
            self.yaw,
            self.pitch,
        )

        for rec in self._regular_nodes:
            self._sync_node_transform(rec)
            anim = getattr(rec.entity, 'animator', None)
            if anim is not None and not anim.gpu_skinning:
                for mesh_handle, part in rec.meshes:
                    if part.mesh is not None and part.mesh.vertices is not None:
                        self.g3d.update_mesh_vertices(mesh_handle, part.mesh.vertices)

        for rec in self._skinned_nodes:
            self._sync_node_transform(rec)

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
