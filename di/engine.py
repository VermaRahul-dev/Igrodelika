from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from font_kit.font_backend import FontBackend
    from font_kit.glyph_backend import GlyphBackend
    from game_kit.loop.game_loop import GameLoop
    from graphic_kit.textures.texture_backend import TextureBackend
    from input_kit.input_backend import InputBackend
    from sound_kit.sound_backend import SoundBackend


class Engine:
    textures: TextureBackend
    sounds: SoundBackend
    inputs: InputBackend
    glyphs: GlyphBackend
    fonts: FontBackend
    loop: GameLoop
