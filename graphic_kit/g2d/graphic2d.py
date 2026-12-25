from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Protocol

from ..g3d.m3d.mesh import Mesh
from ..shaders.shader import ShaderAsset
from ..textures.texture import Texture


class GroupHandle(Protocol):
    """Opaque handle representing a render instruction group or layer."""


class ShaderHandle(Protocol):
    """Opaque handle representing a compiled shader context."""


_DEFAULT_TEX_COORDS = (0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 1.0)


class Graphic2D(ABC):
    """Abstract 2D drawing canvas decoupled from specific UI/graphics backends.

    Coordinate system
    -----------------
    ``y_axis`` is fixed once at startup via :meth:`set_coordinate_system`.
    All geometry passed to draw calls is expressed in *logical* coordinates
    matching ``y_axis``. The backend is responsible for mapping logical
    coordinates to its native space:

    * ``y_axis='up'``   — logical Y grows upward (Kivy / OpenGL native).
    * ``y_axis='down'`` — logical Y grows downward (screen / Matrix / Godot).

    For ``y_axis='down'`` the backend applies a root flip matrix
    (``Translate(0, H)`` + ``Scale(1, -1, 1)``) so that *geometry*
    (meshes, lines, rotations) is transformed automatically. Textures
    that bypass the matrix (Kivy ``Rectangle``, ``CoreLabel``) get their
    V coordinate inverted explicitly in ``draw_rect`` / ``draw_text`` /
    ``draw_mesh``.
    """

    y_axis: str = 'up'
    viewport_height: float = 0.0

    @property
    def supports_retained_groups(self) -> bool:
        return True

    # ------------------------------------------------------------------ #
    #  Coordinate system (call once at startup)
    # ------------------------------------------------------------------ #

    def set_coordinate_system(self, y_axis: str = 'up', viewport_height: float = 0.0) -> None:
        """Configure Y-axis orientation and viewport height.

        Must be called **before** the first :meth:`attach_root`. Changing
        the coordinate system after roots have been attached is undefined
        behaviour (backends may raise or silently misrender).
        """
        if y_axis not in ('up', 'down'):
            raise ValueError(f"y_axis must be 'up' or 'down', got {y_axis!r}")
        if y_axis == 'down' and viewport_height <= 0:
            raise ValueError("viewport_height must be > 0 when y_axis == 'down'")
        self.y_axis = y_axis
        self.viewport_height = float(viewport_height)
        self._apply_y_axis()

    @abstractmethod
    def _apply_y_axis(self) -> None:
        """Backend hook: configure root flip based on y_axis / viewport_height."""

    def _flip_uv_v(self, tex_coords: tuple[float, ...] | None) -> tuple[float, ...] | None:
        """Invert V in an 8-float tex_coords tuple when y_axis == 'down'.

        Kivy tex_coords layout is ``(u0,v0, u1,v1, u2,v2, u3,v3)`` for the
        four corners in the order bottom-left, bottom-right, top-right,
        top-left. Flipping V mirrors the texture vertically.
        """
        if self.y_axis != 'down' or tex_coords is None or len(tex_coords) != 8:
            return tex_coords
        return (
            tex_coords[0], tex_coords[7],
            tex_coords[2], tex_coords[5],
            tex_coords[4], tex_coords[3],
            tex_coords[6], tex_coords[1],
        )

    
    # ------------------------------------------------------------------ #
    #  Groups & layer hierarchy
    # ------------------------------------------------------------------ #

    @abstractmethod
    def create_group(self) -> GroupHandle: ...

    @abstractmethod
    def clear_group(self, group: GroupHandle) -> None: ...

    @abstractmethod
    def add_to_parent(self, parent: GroupHandle, child: GroupHandle) -> None: ...

    @abstractmethod
    def attach_root(self, group: GroupHandle) -> None: ...

    def remove_from_parent(self, parent: GroupHandle, child: GroupHandle) -> None:
        """Detach a child group from its parent group (optional backend hook)."""
        pass
    # ------------------------------------------------------------------ #
    #  Brush state & primitives
    # ------------------------------------------------------------------ #

    @abstractmethod
    def set_color(self, group: GroupHandle, rgba: tuple[float, float, float, float]) -> None: ...

    @abstractmethod
    def draw_rect(
        self,
        group: GroupHandle,
        x: float,
        y: float,
        w: float,
        h: float,
        *,
        texture: Texture | None = None,
        tex_coords: tuple[float, ...] | None = None,
    ) -> None: ...

    @abstractmethod
    def draw_mesh(
        self,
        group: GroupHandle,
        mesh: Mesh,
        *,
        texture: Texture | None = None,
        mode: str = 'triangles',
    ) -> None: ...

    @abstractmethod
    def draw_line(self, group: GroupHandle, points: list[float], width: float = 1.0) -> None: ...

    # ------------------------------------------------------------------ #
    #  Matrix stack transforms
    # ------------------------------------------------------------------ #

    @abstractmethod
    def push_transform(self, group: GroupHandle) -> None: ...

    @abstractmethod
    def pop_transform(self, group: GroupHandle) -> None: ...

    @abstractmethod
    def rotate(self, group: GroupHandle, angle: float, origin: tuple[float, float]) -> None: ...

    def translate(self, group: GroupHandle, dx: float, dy: float) -> None:
        """Translate subsequent draw calls by ``(dx, dy)`` in logical coordinates."""
        pass

    def scale(
        self,
        group: GroupHandle,
        sx: float,
        sy: float,
        origin: tuple[float, float] = (0.0, 0.0),
    ) -> None:
        """Scale subsequent draw calls by ``(sx, sy)`` around ``origin``."""
        pass

    # ------------------------------------------------------------------ #
    #  Layer shaders & post-processing
    # ------------------------------------------------------------------ #

    @abstractmethod
    def create_shader(self, asset: ShaderAsset) -> ShaderHandle | None: ...

    @abstractmethod
    def begin_shader(self, parent: GroupHandle, shader: ShaderHandle) -> GroupHandle: ...

    @abstractmethod
    def set_uniform(self, shader: ShaderHandle, name: str, value: Any) -> None: ...

    @abstractmethod
    def request_shader_update(self, shader: ShaderHandle) -> None: ...

    # ------------------------------------------------------------------ #
    #  Text
    # ------------------------------------------------------------------ #

    @abstractmethod
    def draw_text(
        self,
        group: GroupHandle,
        text: str,
        x: float,
        y: float,
        *,
        font_size: float = 14.0,
        font_name: str | None = None,
        anchor_x: str = 'center',
        anchor_y: str = 'center',
    ) -> None: ...


# ---------------------------------------------------------------------- #
#  Null backend for headless unit tests
# ---------------------------------------------------------------------- #


class _NullGroup:
    __slots__ = ('commands', 'children')

    def __init__(self) -> None:
        self.commands: list[tuple[Any, ...]] = []
        self.children: list[_NullGroup] = []


class _NullShader:
    __slots__ = ('asset', 'uniforms', 'inner', 'updates')

    def __init__(self, asset: ShaderAsset) -> None:
        self.asset = asset
        self.uniforms = dict(asset.uniforms)
        self.inner = _NullGroup()
        self.updates = 0


class NullGraphic2D(Graphic2D):
    """Headless Graphic2D for pytest without Kivy.

    Emulates the *logical* contract of the backends: ``tex_coords`` are
    recorded **after** ``_flip_uv_v``, ``draw_mesh`` records whether UV
    flip was requested, while ``points`` / ``origin`` are recorded as-is
    (the matrix flip is emulated logically, so geometry is untouched at
    the API level).
    """

    def __init__(self, *, retained: bool = True) -> None:
        self.roots: list[_NullGroup] = []
        self._retained = retained

    @property
    def supports_retained_groups(self) -> bool:
        return self._retained

    def _apply_y_axis(self) -> None:
        # Nothing to do — NullGraphic2D records logical coordinates as-is.
        pass

    def create_group(self) -> _NullGroup:
        return _NullGroup()

    def clear_group(self, group: Any) -> None:
        group.commands.clear()
        group.children.clear()

    def add_to_parent(self, parent: Any, child: Any) -> None:
        parent.children.append(child)

    def attach_root(self, group: Any) -> None:
        self.roots.append(group)

    def set_color(self, group: Any, rgba: tuple[float, float, float, float]) -> None:
        group.commands.append(('color', rgba))

    def draw_rect(
        self,
        group: Any,
        x: float,
        y: float,
        w: float,
        h: float,
        *,
        texture: Texture | None = None,
        tex_coords: tuple[float, ...] | None = None,
    ) -> None:
        tc = tex_coords
        if tc is None and texture is not None:
            tc = getattr(texture, 'tex_coords', None)
        if tc is None and (texture is not None or tex_coords is not None):
            tc = _DEFAULT_TEX_COORDS
        tc = self._flip_uv_v(tc)
        group.commands.append(('rect', x, y, w, h, texture, tc))

    def draw_mesh(
        self,
        group: Any,
        mesh: Mesh,
        *,
        texture: Texture | None = None,
        mode: str = 'triangles',
    ) -> None:
        v_cnt = mesh.vertices_count
        i_cnt = len(mesh.indices) if mesh.indices is not None else 0
        flip_v = self.y_axis == 'down' and bool(getattr(mesh.format, 'has_uv', False))
        group.commands.append(('mesh', v_cnt, i_cnt, texture, mesh.format.code, mode, flip_v))

    def draw_line(self, group: Any, points: list[float], width: float = 1.0) -> None:
        group.commands.append(('line', len(points), width))

    def push_transform(self, group: Any) -> None:
        group.commands.append(('push',))

    def pop_transform(self, group: Any) -> None:
        group.commands.append(('pop',))

    def rotate(self, group: Any, angle: float, origin: tuple[float, float]) -> None:
        group.commands.append(('rotate', angle, origin))

    def create_shader(self, asset: ShaderAsset) -> _NullShader:
        return _NullShader(asset)

    def begin_shader(self, parent: Any, shader: Any) -> _NullGroup:
        shader.inner.commands.clear()
        shader.inner.children.clear()
        parent.children.append(shader.inner)
        return shader.inner

    def set_uniform(self, shader: Any, name: str, value: Any) -> None:
        shader.uniforms[name] = value

    def request_shader_update(self, shader: Any) -> None:
        shader.updates += 1

    def draw_text(
        self,
        group: Any,
        text: str,
        x: float,
        y: float,
        *,
        font_size: float = 14.0,
        font_name: str | None = None,
        anchor_x: str = 'center',
        anchor_y: str = 'center',
    ) -> None:
        tc = self._flip_uv_v(_DEFAULT_TEX_COORDS)
        group.commands.append(('text', text, x, y, font_size, font_name, anchor_x, anchor_y, tc))


    def remove_from_parent(self, parent: Any, child: Any) -> None:
        if child in parent.children:
            parent.children.remove(child)

    def translate(self, group: Any, dx: float, dy: float) -> None:
        group.commands.append(('translate', dx, dy))

    def scale(
        self,
        group: Any,
        sx: float,
        sy: float,
        origin: tuple[float, float] = (0.0, 0.0),
    ) -> None:
        group.commands.append(('scale', sx, sy, origin))