
from sound_kit.sound_backend import SoundBackend
from graphic_kit.textures.texture_backend import TextureBackend
from input_kit.input_backend import InputBackend
from font_kit.font_backend import FontBackend
from font_kit.glyph_backend import GlyphBackend

class Engine:
    textures: TextureBackend
    sounds: SoundBackend
    inputs: InputBackend
    glyphs: GlyphBackend
    fonts: FontBackend 