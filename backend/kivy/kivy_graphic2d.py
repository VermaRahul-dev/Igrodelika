from __future__ import annotations

from typing import Any

from kivy.graphics import (
    Color,
    InstructionGroup,
    Line,
    Mesh as KivyMesh,
    PopMatrix,
    PushMatrix,
    Rectangle,
    RenderContext,
    Rotate,
    Scale,
    Translate,
)
from kivy.core.text import Label as CoreLabel
import numpy as np
from graphic_kit.g2d.graphic2d import Graphic2D, _DEFAULT_TEX_COORDS
from graphic_kit.g3d.m3d.mesh import Mesh
from graphic_kit.shaders.shader import ShaderAsset
from graphic_kit.textures.texture import Texture


class KivyGroup:
    __slots__ = ('ig',)

    def __init__(self, ig: InstructionGroup | None = None) -> None:
        self.ig = ig if ig is not None else InstructionGroup()


class KivyShader:
    __slots__ = ('ctx', 'inner_group')

    def __init__(self, ctx: RenderContext, inner: InstructionGroup) -> None:
        self.ctx = ctx
        self.inner_group = KivyGroup(inner)


class KivyGraphic2D(Graphic2D):
    """Kivy Canvas implementation of Graphic2D.

    Root Y-flip
    -----------
    When ``y_axis='down'``, a single ``InstructionGroup`` containing
    ``Translate(0, viewport_height)`` + ``Scale(1, -1, 1)`` is attached
    to the canvas *before* any root group. All roots are then added to
    that flip group, so geometry (meshes, lines, rotations, transforms)
    is flipped automatically.

    Kivy ``Rectangle`` / ``CoreLabel`` textures bypass the matrix's
    effect on texture orientation, so their V coordinate is inverted
    explicitly in ``draw_rect`` / ``draw_text``. ``draw_mesh`` copies
    vertices with inverted V when the mesh format has UV.
    """

    def __init__(self, canvas: Any) -> None:
        self._canvas = canvas
        self._text_cache: dict[tuple[str, int, str | None], Any] = {}
        self._flip_ig: InstructionGroup | None = None
        self._roots_attached = False

    # ------------------------------------------------------------------ #
    #  Coordinate system
    # ------------------------------------------------------------------ #

    def _apply_y_axis(self) -> None:
        if self._roots_attached:
            # Changing the axis after roots are attached would require
            # re-parenting every root group. We treat it as undefined.
            raise RuntimeError(
                "set_coordinate_system() must be called before attach_root()"
            )
        if self._flip_ig is not None:
            self._canvas.remove(self._flip_ig)
            self._flip_ig = None
        if self.y_axis == 'down':
            ig = InstructionGroup()
            ig.add(Translate(0, self.viewport_height))
            ig.add(Scale(1, -1, 1))
            self._canvas.add(ig)
            self._flip_ig = ig

    # ------------------------------------------------------------------ #
    #  Groups
    # ------------------------------------------------------------------ #

    def create_group(self) -> KivyGroup:
        return KivyGroup()

    def clear_group(self, group: KivyGroup) -> None:
        group.ig.clear()

    def add_to_parent(self, parent: KivyGroup, child: KivyGroup) -> None:
        parent.ig.add(child.ig)

    def attach_root(self, group: KivyGroup) -> None:
        self._roots_attached = True
        if self._flip_ig is not None:
            self._flip_ig.add(group.ig)
        else:
            self._canvas.add(group.ig)

    # ------------------------------------------------------------------ #
    #  Primitives
    # ------------------------------------------------------------------ #

    def set_color(self, group: KivyGroup, rgba: tuple[float, float, float, float]) -> None:
        group.ig.add(Color(*rgba))

    def draw_rect(
        self,
        group: KivyGroup,
        x: float,
        y: float,
        w: float,
        h: float,
        *,
        texture: Texture | None = None,
        tex_coords: tuple[float, ...] | None = None,
    ) -> None:
        native_tex = getattr(texture, 'native', texture) if texture is not None else None
        rect = Rectangle(texture=native_tex, pos=(x, y), size=(w, h))
        if native_tex is not None:
            if tex_coords is not None:
                tc = tex_coords
            else:
                tc = getattr(texture, 'tex_coords', None) or getattr(native_tex, 'tex_coords', None) or _DEFAULT_TEX_COORDS
            rect.tex_coords = self._flip_uv_v(tc)
        group.ig.add(rect)

    def draw_mesh(
        self,
        group: KivyGroup,
        mesh: Mesh,
        *,
        texture: Texture | None = None,
        mode: str = 'triangles',
    ) -> None:
        if mesh.vertices is None or mesh.indices is None or len(mesh.indices) == 0:
            return
        native_tex = getattr(texture, 'native', texture) if texture is not None else None
        verts = mesh.vertices
        if self.y_axis == 'down' and getattr(mesh.format, 'has_uv', False):
            verts = self._flip_mesh_uv(verts, mesh.format)
        group.ig.add(
            KivyMesh(
                vertices=verts,
                indices=mesh.indices,
                texture=native_tex,
                fmt=mesh.format.kivy_fmt,
                mode=mode,
            )
        )

    @staticmethod
    def _flip_mesh_uv(verts: Any, fmt: Any) -> Any:
        """Copy vertices with inverted V without mutating the source Mesh."""
        stride, v_offset = fmt.uv_stride_and_offset()
        if isinstance(verts, np.ndarray):
            out = verts.copy()
            out[v_offset::stride] = 1.0 - out[v_offset::stride]
            return out
        out = list(verts)
        for i in range(v_offset, len(out), stride):
            out[i] = 1.0 - out[i]
        return out

    def draw_line(self, group: KivyGroup, points: list[float], width: float = 1.0) -> None:
        group.ig.add(Line(points=points, width=width))

    # ------------------------------------------------------------------ #
    #  Transforms
    # ------------------------------------------------------------------ #

    def push_transform(self, group: KivyGroup) -> None:
        group.ig.add(PushMatrix())

    def pop_transform(self, group: KivyGroup) -> None:
        group.ig.add(PopMatrix())

    def rotate(self, group: KivyGroup, angle: float, origin: tuple[float, float]) -> None:
        group.ig.add(Rotate(angle=angle, origin=origin))

    # ------------------------------------------------------------------ #
    #  Shaders
    # ------------------------------------------------------------------ #

    def create_shader(self, asset: ShaderAsset) -> KivyShader | None:
        try:
            ctx = RenderContext(
                use_parent_projection=True,
                use_parent_modelview=True,
                vs=asset.vertex_source,
                fs=asset.fragment_source,
            )
        except Exception as exc:
            print(f'[KivyGraphic2D] Shader compilation error ({asset.name}): {exc}')
            return None

        if not ctx.shader.success:
            print(f'[KivyGraphic2D] Shader failed to compile ({asset.name}): {ctx.shader.log}')
            return None

        for name, val in asset.uniforms.items():
            ctx[name] = val

        inner = InstructionGroup()
        ctx.add(inner)
        return KivyShader(ctx, inner)

    def begin_shader(self, parent: KivyGroup, shader: KivyShader) -> KivyGroup:
        shader.inner_group.ig.clear()
        parent.ig.add(shader.ctx)
        return shader.inner_group

    def set_uniform(self, shader: KivyShader, name: str, value: Any) -> None:
        shader.ctx[name] = value

    def request_shader_update(self, shader: KivyShader) -> None:
        shader.ctx.ask_update()

    # ------------------------------------------------------------------ #
    #  Text
    # ------------------------------------------------------------------ #

    def draw_text(
        self,
        group: KivyGroup,
        text: str,
        x: float,
        y: float,
        *,
        font_size: float = 14.0,
        font_name: str | None = None,
        anchor_x: str = 'center',
        anchor_y: str = 'center',
    ) -> None:
        if not text:
            return
        sz = max(6, int(round(font_size)))
        key = (text, sz, font_name)
        tex = self._text_cache.get(key)
        if tex is None:
            kw: dict[str, Any] = {'text': text, 'font_size': sz}
            if font_name:
                kw['font_name'] = font_name
            lbl = CoreLabel(**kw)
            lbl.refresh()
            tex = lbl.texture
            if tex is None:
                return
            if len(self._text_cache) > 512:
                self._text_cache.clear()
            self._text_cache[key] = tex

        w, h = float(tex.width), float(tex.height)
        rx = x - w * 0.5 if anchor_x == 'center' else (x - w if anchor_x == 'right' else x)
        ry = y - h * 0.5 if anchor_y == 'center' else (y - h if anchor_y == 'top' else y)

        rect = Rectangle(texture=tex, pos=(rx, ry), size=(w, h))
        if self.y_axis == 'down':
            rect.tex_coords = self._flip_uv_v(_DEFAULT_TEX_COORDS)
        group.ig.add(rect)

    def remove_from_parent(self, parent: KivyGroup, child: KivyGroup) -> None:
        parent.ig.remove(child.ig)

    def translate(self, group: KivyGroup, dx: float, dy: float) -> None:
        group.ig.add(Translate(dx, dy, 0.0))

    def scale(
        self,
        group: KivyGroup,
        sx: float,
        sy: float,
        origin: tuple[float, float] = (0.0, 0.0),
    ) -> None:
        group.ig.add(Scale(sx, sy, 1.0, origin=(origin[0], origin[1], 0.0)))
