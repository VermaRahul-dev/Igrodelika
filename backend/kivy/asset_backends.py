from __future__ import annotations

from pathlib import Path
from typing import Any
import os
os.environ.setdefault('KIVY_AUDIO', 'sdl2')

from kivy.utils import platform


from kivy.core.audio import SoundLoader
from kivy.core.image import Image as CoreImage

from asset_kit.io.backends import FontBackend, GlyphBackend, SoundBackend, TextureBackend
from asset_kit.types.texture import Texture
from kivy.core.text import LabelBase

class KivyTextureBackend(TextureBackend):
    """Kivy implementation of TextureBackend."""

    def load(self, path: Path, name: str | None = None) -> Texture:
        src = str(path)
        kivy_tex = CoreImage(src).texture
        return Texture(
            name=name or path.stem,
            width=int(kivy_tex.width),
            height=int(kivy_tex.height),
            source=src,
            native=kivy_tex,
        )

    def save(self, texture: Texture, path: Path) -> Path:
        if texture.native is None:
            raise ValueError(f'Cannot save Texture {texture.name!r}: native texture is None.')
        path.parent.mkdir(parents=True, exist_ok=True)
        texture.native.save(str(path), flipped=False)
        return path

    def get_sub_region(
        self,
        texture: Texture,
        x: int,
        y: int,
        w: int,
        h: int,
        origin: str = 'top_left',
        name: str | None = None,
    ) -> Texture | None:
        if texture.native is None:
            return None

        norm_origin = str(origin or 'top_left').strip().lower()
        kivy_y = (texture.height - int(y) - int(h)) if norm_origin == 'top_left' else int(y)
        sub_kivy = texture.native.get_region(int(x), kivy_y, int(w), int(h))

        tc = sub_kivy.tex_coords
        if tc and len(tc) >= 6:
            uv_rect = (float(tc[0]), float(tc[1]), float(tc[4]), float(tc[5]))
        else:
            uv_rect = (0.0, 0.0, 1.0, 1.0)

        return texture.clone(
            name=name or f'{texture.name}:{x},{y},{w},{h}',
            x=int(x),
            y=int(y),
            width=int(w),
            height=int(h),
            uv_rect=uv_rect,
            native=sub_kivy,
        )


class KivySoundBackend(SoundBackend):
    """Kivy implementation of SoundBackend."""

    def load(self, path: Path, streaming: bool = False) -> Any:
        return SoundLoader.load(str(path))


class KivyGlyphBackend(GlyphBackend):
    """Kivy MDI font icon provider."""

    def render_glyph(self, icon_name: str, px_size: int) -> Texture | None:
        from graphics.textures.icon_textures import IconTextures

        kivy_tex = IconTextures.get_font_icon(icon_name, px_size, fallback=None)
        if kivy_tex is None:
            return None
        return Texture(
            name=f'mdi:{icon_name}@{px_size}',
            width=int(kivy_tex.width),
            height=int(kivy_tex.height),
            native=kivy_tex,
        )

class KivyFontBackend(FontBackend):
    """Kivy implementation of FontBackend using LabelBase."""

    def register(
        self,
        font_name: str,
        path: Path,
        *,
        bold: Path | None = None,
        italic: Path | None = None,
        bold_italic: Path | None = None,
    ) -> None:
        if not path.is_file():
            raise FileNotFoundError(f'Font file not found: {path}')

        kw: dict[str, str] = {'fn_regular': str(path)}
        if bold is not None and bold.is_file():
            kw['fn_bold'] = str(bold)
        if italic is not None and italic.is_file():
            kw['fn_italic'] = str(italic)
        if bold_italic is not None and bold_italic.is_file():
            kw['fn_bolditalic'] = str(bold_italic)

        LabelBase.register(name=font_name, **kw)