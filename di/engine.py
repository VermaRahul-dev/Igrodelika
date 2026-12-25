# di/engine.py
from __future__ import annotations
from typing import TYPE_CHECKING, Callable
from graphic_kit.gl_capabilities import GLCapabilities

if TYPE_CHECKING:
    from font_kit.font_backend import FontBackend
    from font_kit.glyph_backend import GlyphBackend
    from game_kit.loop.game_loop import GameLoop
    from graphic_kit.textures.texture_backend import TextureBackend
    from input_kit.input_backend import InputBackend
    from sound_kit.sound_backend import SoundBackend
    from graphic_kit.g2d.graphic2d import Graphic2D
    from graphic_kit.g3d.graphic3d import Graphic3D


class Engine:
    textures: TextureBackend
    sounds: SoundBackend
    inputs: InputBackend
    glyphs: GlyphBackend
    fonts: FontBackend
    loop: GameLoop
    create_graphic2d: Callable[..., Graphic2D]
    create_graphic3d: Callable[..., Graphic3D]
    
    gl: GLCapabilities = GLCapabilities()
