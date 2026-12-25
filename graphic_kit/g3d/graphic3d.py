from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Protocol

from .m3d.mesh import Mesh
from ..shaders.shader import ShaderAsset
from ..textures.texture import Texture


class Node3DHandle(Protocol):
    """Opaque handle representing a 3D transformable scene node."""


class Mesh3DHandle(Protocol):
    """Opaque handle representing an uploaded 3D mesh buffer."""


class Shader3DHandle(Protocol):
    """Opaque handle representing a compiled 3D shader pass."""


class Graphic3D(ABC):
    """Abstract 3D rendering canvas decoupled from Kivy and OpenGL."""

    @property
    @abstractmethod
    def native_canvas(self) -> Any:
        """Underlying backend canvas/render context to attach into a UI widget."""

    # ------------------------------------------------------------------ #
    #  Camera & Projection
    # ------------------------------------------------------------------ #

    @abstractmethod
    def set_perspective(self, fov: float, aspect: float, near: float, far: float) -> None: ...

    @abstractmethod
    def set_camera(self, pos: tuple[float, float, float], yaw: float, pitch: float) -> None: ...

    # ------------------------------------------------------------------ #
    #  Shaders & Render Passes
    # ------------------------------------------------------------------ #

    @abstractmethod
    def create_shader(self, asset: ShaderAsset) -> Shader3DHandle | None: ...

    @abstractmethod
    def set_lit_shader(self, shader: Shader3DHandle) -> None: ...

    @abstractmethod
    def clear(self) -> None: ...

    @abstractmethod
    def begin_pass(self, shader: Shader3DHandle | None = None) -> None:
        """Begin a 3D geometry pass (default lit pass if ``shader`` is None)."""

    @abstractmethod
    def end_pass(self) -> None:
        """Finalize the active 3D geometry pass."""

    @abstractmethod
    def request_update(self) -> None: ...

    # ------------------------------------------------------------------ #
    #  Scene Nodes & Meshes
    # ------------------------------------------------------------------ #

    @abstractmethod
    def create_node(
        self,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot_xyz: tuple[float, float, float] = (0.0, 0.0, 0.0),
        scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
        offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> Node3DHandle: ...

    @abstractmethod
    def update_node(
        self,
        node: Node3DHandle,
        pos: tuple[float, float, float],
        rot_xyz: tuple[float, float, float],
        scale: tuple[float, float, float],
    ) -> None: ...

    @abstractmethod
    def set_node_bones(
        self,
        node: Node3DHandle,
        matrices: Any,
        max_bones: int,
    ) -> None:
        """Bind skeletal bone matrices uniform (``u_bones``) before drawing this node."""

    @abstractmethod
    def add_mesh(
        self,
        node: Node3DHandle,
        mesh: Mesh,
        *,
        texture: Texture | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        mode: str = 'triangles',
        double_sided: bool = False,
        dynamic: bool = False,
    ) -> Mesh3DHandle | None: ...

    @abstractmethod
    def update_mesh_vertices(self, mesh_handle: Mesh3DHandle, vertices: Any) -> None: ...

    def add_instanced_mesh(
        self,
        node: Node3DHandle,
        mesh: Mesh,
        instances: Any,
        *,
        texture: Texture | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        mode: str = 'triangles',
        double_sided: bool = False,
    ) -> Mesh3DHandle | None:
        """Draw `mesh` N times using `instances` ([x, y, z, rot_y, scale]), falling back to static batching."""
        from .m3d.model import bake_instances_to_mesh

        baked = bake_instances_to_mesh(mesh, instances)
        return self.add_mesh(
            node,
            baked,
            texture=texture,
            color=color,
            mode=mode,
            double_sided=double_sided,
            dynamic=False,
        )


# ---------------------------------------------------------------------- #
#  Null backend for headless unit tests
# ---------------------------------------------------------------------- #


class _NullMesh3D:
    __slots__ = ('vertices_count', 'indices_count', 'texture', 'color', 'mode', 'double_sided', 'updates')

    def __init__(
        self,
        vertices_count: int,
        indices_count: int,
        texture: Any,
        color: tuple[float, float, float, float],
        mode: str,
        double_sided: bool,
    ) -> None:
        self.vertices_count = vertices_count
        self.indices_count = indices_count
        self.texture = texture
        self.color = color
        self.mode = mode
        self.double_sided = double_sided
        self.updates = 0


class _NullNode3D:
    __slots__ = ('pos', 'rot_xyz', 'scale', 'offset', 'meshes', 'bones_bound')

    def __init__(
        self,
        pos: tuple[float, float, float],
        rot_xyz: tuple[float, float, float],
        scale: tuple[float, float, float],
        offset: tuple[float, float, float],
    ) -> None:
        self.pos = pos
        self.rot_xyz = rot_xyz
        self.scale = scale
        self.offset = offset
        self.meshes: list[_NullMesh3D] = []
        self.bones_bound: int = 0


class _NullShader3D:
    __slots__ = ('asset',)

    def __init__(self, asset: ShaderAsset) -> None:
        self.asset = asset


class NullGraphic3D(Graphic3D):
    """Headless Graphic3D implementation for pytest without Kivy or OpenGL."""

    def __init__(self) -> None:
        self.perspective: tuple[float, float, float, float] | None = None
        self.camera: tuple[tuple[float, float, float], float, float] = ((0.0, 0.0, 0.0), 0.0, 0.0)
        self.lit_shader: _NullShader3D | None = None
        self.passes: list[tuple[_NullShader3D | None, list[_NullNode3D]]] = []
        self._active_nodes: list[_NullNode3D] | None = None
        self._active_shader: _NullShader3D | None = None
        self.updates: int = 0

    @property
    def native_canvas(self) -> None:
        return None

    def set_perspective(self, fov: float, aspect: float, near: float, far: float) -> None:
        self.perspective = (float(fov), float(aspect), float(near), float(far))

    def set_camera(self, pos: tuple[float, float, float], yaw: float, pitch: float) -> None:
        self.camera = ((float(pos[0]), float(pos[1]), float(pos[2])), float(yaw), float(pitch))

    def create_shader(self, asset: ShaderAsset) -> _NullShader3D:
        return _NullShader3D(asset)

    def set_lit_shader(self, shader: Any) -> None:
        self.lit_shader = shader

    def clear(self) -> None:
        self.passes.clear()
        self._active_nodes = None
        self._active_shader = None

    def begin_pass(self, shader: Any = None) -> None:
        self._active_shader = shader
        self._active_nodes = []

    def end_pass(self) -> None:
        if self._active_nodes is not None:
            self.passes.append((self._active_shader, self._active_nodes))
        self._active_nodes = None
        self._active_shader = None

    def request_update(self) -> None:
        self.updates += 1

    def create_node(
        self,
        pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rot_xyz: tuple[float, float, float] = (0.0, 0.0, 0.0),
        scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
        offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> _NullNode3D:
        node = _NullNode3D(pos, rot_xyz, scale, offset)
        if self._active_nodes is not None:
            self._active_nodes.append(node)
        return node

    def update_node(
        self,
        node: Any,
        pos: tuple[float, float, float],
        rot_xyz: tuple[float, float, float],
        scale: tuple[float, float, float],
    ) -> None:
        node.pos = pos
        node.rot_xyz = rot_xyz
        node.scale = scale

    def close_node(self, node: Node3DHandle) -> None:
        """Finalize node matrix stack after all meshes have been attached."""
        pass

    def set_node_bones(self, node: Any, matrices: Any, max_bones: int) -> None:
        node.bones_bound = int(max_bones)

    def add_mesh(
        self,
        node: Any,
        mesh: Mesh,
        *,
        texture: Texture | None = None,
        color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        mode: str = 'triangles',
        double_sided: bool = False,
        dynamic: bool = False,
    ) -> _NullMesh3D | None:
        if mesh.vertices is None or mesh.indices is None or len(mesh.indices) == 0:
            return None
        m = _NullMesh3D(
            vertices_count=mesh.vertices_count,
            indices_count=len(mesh.indices),
            texture=texture,
            color=color,
            mode=mode,
            double_sided=double_sided,
        )
        node.meshes.append(m)
        return m

    def update_mesh_vertices(self, mesh_handle: Any, vertices: Any) -> None:
        mesh_handle.updates += 1
