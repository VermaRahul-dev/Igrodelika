from __future__ import annotations

from pathlib import Path
from .kivy_sound_backend import KivySoundBackend
from .kivy_texture_backend import KivyTextureBackend
from .kivy_input_backend import KivyInputBackend
from .kivy_font_backend import KivyFontBackend
from .kivy_glyph_backend import KivyGlyphBackend 
from .kivy_game_loop import KivyGameLoop
from di.engine import Engine
from backend.kivy.kivy_graphic2d import KivyGraphic2D
from backend.kivy.g3d.kivy_graphic3d import KivyGraphic3D

def get_kivy_engine(mdi_font_path: Path | None = None) -> type[Engine]:
    Engine.sounds = KivySoundBackend()
    Engine.textures = KivyTextureBackend()
    Engine.inputs = KivyInputBackend()
    Engine.fonts = KivyFontBackend()
    Engine.glyphs = KivyGlyphBackend(font_path=mdi_font_path)
    Engine.loop = KivyGameLoop()
    Engine.create_graphic2d = KivyGraphic2D
    Engine.create_graphic3d = KivyGraphic3D
    return Engine
