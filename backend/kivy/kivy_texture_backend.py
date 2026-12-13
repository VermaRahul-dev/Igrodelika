from __future__ import annotations

from pathlib import Path


from kivy.core.image import Image as CoreImage

from graphic_kit.textures.texture_backend import TextureBackend
from graphic_kit.textures.texture import Texture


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
