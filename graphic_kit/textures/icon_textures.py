# """Render and cache textures for MDI font icons and silhouette-tinted PNGs."""
# from __future__ import annotations

# from pathlib import Path

# from kivy.core.text import Label as CoreLabel, LabelBase
# from kivy.graphics.texture import Texture

# try:
#     from ...font_kit.ic_definitions import md_icons as _MDI_ICONS
# except ImportError:
#     _MDI_ICONS = {}

# try:
#     from PIL import Image as PILImage
#     _HAS_PIL = True
# except ImportError:
#     PILImage = None
#     _HAS_PIL = False


# class IconTextures:
#     """Texture renderer for MDI font glyphs and cache for tinted PNG icons."""

#     _NO_TINT = (1.0, 1.0, 1.0, 1.0)
#     _FONT_NAME = 'MDI'
#     DEFAULT_FALLBACK_ICON = 'help-circle-outline'

#     _png_cache: dict[tuple[str, int, tuple], Texture] = {}
#     _font_registered: bool = False
#     _font_available: bool = False

#     @classmethod
#     def ensure_font(cls) -> bool:
#         """Lazily register the MDI webfont on first request."""
#         if cls._font_registered:
#             return cls._font_available

#         cls._font_registered = True

#         # 1. Пробуем найти и зарегистрировать шрифт через AssetManager
#         try:
#             from asset_kit.manager.asset_manager import AssetManager
#             AssetManager.default().load_font(
#                 cls._FONT_NAME, 'materialdesignicons-webfont.ttf'
#             )
#             cls._font_available = True
#             return True
#         except Exception:
#             pass

#         # 2. Фолбэк на стандартный путь относительно корня проекта
#         project_root = Path(__file__).resolve().parents
#         candidate = project_root / 'resources' / 'fonts' / 'materialdesignicons-webfont.ttf'
#         if candidate.is_file():
#             LabelBase.register(name=cls._FONT_NAME, fn_regular=str(candidate))
#             cls._font_available = True

#         return cls._font_available

#     @classmethod
#     def get_font_icon(
#         cls,
#         name_or_glyph: str,
#         px_size: int,
#         fallback: str | None = DEFAULT_FALLBACK_ICON,
#     ) -> Texture | None:
#         """Return a white RGBA Texture for an MDI icon name or single-char glyph.

#         If `name_or_glyph` is unknown and `fallback` is provided, renders the
#         fallback icon instead.
#         """
#         tex = cls._render_glyph(name_or_glyph, px_size)
#         if tex is not None:
#             return tex

#         if fallback and name_or_glyph != fallback:
#             return cls._render_glyph(fallback, px_size)

#         return None

#     @classmethod
#     def recolor_png(
#         cls,
#         path: str,
#         px_size: int,
#         color: tuple[float, float, float, float],
#     ) -> Texture | None:
#         """Silhouette-recolor a PNG icon using its alpha channel (requires Pillow).

#         Returns None if Pillow is unavailable, the file is not a PNG, or color is white.
#         """
#         if not _HAS_PIL or color == cls._NO_TINT:
#             return None
#         if not path.lower().endswith('.png'):
#             return None

#         px_size = max(1, int(px_size))
#         key = (path, px_size, color)
#         cached = cls._png_cache.get(key)
#         if cached is not None:
#             return cached

#         try:
#             pil = PILImage.open(path).convert('RGBA')
#             if pil.size != (px_size, px_size):
#                 pil.thumbnail((px_size, px_size), PILImage.LANCZOS)
#                 if pil.size != (px_size, px_size):
#                     canvas = PILImage.new('RGBA', (px_size, px_size), (0, 0, 0, 0))
#                     ox = (px_size - pil.width) // 2
#                     oy = (px_size - pil.height) // 2
#                     canvas.paste(pil, (ox, oy), pil)
#                     pil = canvas

#             r = int(color[0] * 255)
#             g = int(color[1] * 255)
#             b = int(color[2] * 255)
#             alpha = pil.getchannel('A')
#             if color[3] < 1.0:
#                 alpha = alpha.point(lambda p: int(p * color[3]))

#             recolored = PILImage.new('RGBA', (px_size, px_size), (r, g, b, 255))
#             recolored.putalpha(alpha)
#             recolored = recolored.transpose(PILImage.FLIP_TOP_BOTTOM)

#             tex = Texture.create(size=(px_size, px_size), colorfmt='rgba')
#             tex.blit_buffer(recolored.tobytes(), colorfmt='rgba', bufferfmt='ubyte')
#             tex.mag_filter = 'linear'
#             tex.min_filter = 'linear'

#             cls._png_cache[key] = tex
#             return tex
#         except Exception:
#             return None

#     @classmethod
#     def clear_cache(cls) -> None:
#         """Clear all cached tinted PNG textures."""
#         cls._png_cache.clear()

#     @classmethod
#     def _render_glyph(cls, name_or_glyph: str, px_size: int) -> Texture | None:
#         if not name_or_glyph or not cls.ensure_font():
#             return None

#         glyph = _MDI_ICONS.get(
#             name_or_glyph,
#             name_or_glyph if len(name_or_glyph) == 1 else '',
#         )
#         if not glyph:
#             return None

#         lbl = CoreLabel(
#             text=glyph,
#             font_name=cls._FONT_NAME,
#             font_size=max(1, int(px_size)),
#             color=(1, 1, 1, 1),
#         )
#         lbl.refresh()
#         return lbl.texture
