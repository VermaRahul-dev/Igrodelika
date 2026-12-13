from pathlib import Path
from kivy.core.text import Label as CoreLabel, LabelBase

from font_kit.glyph_backend import GlyphBackend
from graphic_kit.textures.texture import Texture
from font_kit.ic_definitions import md_icons as _MDI_ICONS


class KivyGlyphBackend(GlyphBackend):
    """Kivy MDI font icon provider."""

    def __init__(self, font_path: Path | None = None, font_name: str = 'MDI') -> None:
        self._font_path = font_path
        self._font_name = font_name
        self._font_registered = False
        self._font_available = False

    def ensure_font(self) -> bool:
        if self._font_registered:
            return self._font_available

        self._font_registered = True

        if self._font_path and self._font_path.is_file():
            LabelBase.register(name=self._font_name, fn_regular=str(self._font_path))
            self._font_available = True
            return True

        project_root = Path(__file__).resolve().parents[2]
        candidate = project_root / 'resources' / 'fonts' / 'materialdesignicons-webfont.ttf'
        if candidate.is_file():
            LabelBase.register(name=self._font_name, fn_regular=str(candidate))
            self._font_available = True

        return self._font_available

    def render_glyph(
        self,
        icon_name: str,
        px_size: int,
        fallback: str | None = GlyphBackend.DEFAULT_FALLBACK_ICON,
    ) -> Texture | None:
        tex = self._render_single(icon_name, px_size)
        if tex is not None:
            return tex

        if fallback and icon_name != fallback:
            return self._render_single(fallback, px_size)

        return None

    def _render_single(self, icon_name: str, px_size: int) -> Texture | None:
        if not icon_name or not self.ensure_font():
            return None

        glyph = _MDI_ICONS.get(
            icon_name,
            icon_name if len(icon_name) == 1 else '',
        )
        if not glyph:
            return None

        lbl = CoreLabel(
            text=glyph,
            font_name=self._font_name,
            font_size=max(1, int(px_size)),
            color=(1, 1, 1, 1),
        )
        lbl.refresh()
        kivy_tex = lbl.texture

        if kivy_tex is None:
            return None

        return Texture(
            name=f'{self._font_name.lower()}:{icon_name}@{px_size}',
            width=int(kivy_tex.width),
            height=int(kivy_tex.height),
            native=kivy_tex,
        )
