from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

from ..path_resolver import AssetPathResolver
from graphic_kit.textures.texture import Texture
from graphic_kit.textures.texture_backend import TextureBackend
from sound_kit.sound_backend import SoundBackend
from font_kit.glyph_backend import GlyphBackend
from font_kit.font_backend import FontBackend
from .text_asset_io import TextAssetIO

T = TypeVar('T')


class AssetIO:
    """Platform-agnostic I/O layer for reading and writing game assets.

    Dispatch rule:
      - Pass a `Path` object -> direct file I/O at that exact path (bypasses resolver).
      - Pass a `str` name    -> managed I/O resolved via `AssetPathResolver` using `kind`.
    """

    shared: 'AssetIO | None' = None

    def __init__(
        self,
        resolver: AssetPathResolver | None = None,
        texture_backend: TextureBackend | None = None,
        sound_backend: SoundBackend | None = None,
        glyph_backend: GlyphBackend | None = None,
        font_backend: FontBackend | None = None,
    ) -> None:
        self.resolver = resolver
        self.textures = texture_backend
        self.sounds = sound_backend
        self.glyphs = glyph_backend
        self.fonts = font_backend

        self._decoders: dict[str, Callable[[dict[str, Any]], Any]] = {}
        self._encoders: dict[str, Callable[[Any], dict[str, Any]]] = {}

        if AssetIO.shared is None:
            AssetIO.shared = self

    def register_codec(
        self,
        kind: str,
        decoder: Callable[[dict[str, Any]], T],
        encoder: Callable[[T], dict[str, Any]] | None = None,
    ) -> None:
        """Register domain serializer/deserializer (e.g. Theme.from_dict / Theme.to_dict)."""
        self._decoders[kind] = decoder
        if encoder is not None:
            self._encoders[kind] = encoder

    def _resolve_read(self, target: str | Path, kind: str | None) -> Path:
        if isinstance(target, Path):
            if not target.is_file():
                raise FileNotFoundError(f'Asset file not found: {target}')
            return target
        if self.resolver is None:
            raise RuntimeError('AssetPathResolver is required when passing a str asset name.')
        if not kind:
            raise ValueError('`kind` is required when resolving an asset by str name.')
        return self.resolver.resolve(kind, target)

    def _resolve_write(self, target: str | Path, kind: str | None, fmt: str) -> Path:
        if isinstance(target, Path):
            return target
        if self.resolver is None:
            raise RuntimeError('AssetPathResolver is required when saving by str asset name.')
        if not kind:
            raise ValueError('`kind` is required when saving an asset by str asset name.')
        return self.resolver.resolve_save_path(kind, target, fmt=fmt)

    # ------------------------------------------------------------------ #
    #  Textures
    # ------------------------------------------------------------------ #

    def load_texture(self, target: str | Path, kind: str = 'textures') -> tuple[Texture, Path]:
        """Load a Texture from an exact `Path` or resolve it by `str` name."""
        if self.textures is None:
            raise RuntimeError('TextureBackend is not configured on AssetIO.')
        path = self._resolve_read(target, kind)
        name = target.stem if isinstance(target, Path) else Path(target).stem
        return self.textures.load(path, name=name), path

    def save_texture(
        self,
        texture: Texture,
        target: str | Path,
        kind: str = 'textures',
        fmt: str = 'png',
    ) -> Path:
        """Save a Texture to an exact `Path` or resolve target path by `str` name."""
        if self.textures is None:
            raise RuntimeError('TextureBackend is not configured on AssetIO.')
        path = self._resolve_write(target, kind, fmt=fmt)
        return self.textures.save(texture, path)

    def render_glyph(self, icon_name: str, px_size: int = 64) -> Texture | None:
        """Render an icon font glyph into a Texture."""
        if self.glyphs is None:
            return None
        return self.glyphs.render_glyph(icon_name, px_size)

    # ------------------------------------------------------------------ #
    #  Audio
    # ------------------------------------------------------------------ #

    def load_sound(
        self,
        target: str | Path,
        kind: str = 'sfx',
        streaming: bool = False,
    ) -> tuple[Any, Path]:
        """Load an audio asset from an exact `Path` or resolve it by `str` name."""
        if self.sounds is None:
            raise RuntimeError('SoundBackend is not configured on AssetIO.')
        path = self._resolve_read(target, kind)
        return self.sounds.load(path, streaming=streaming), path

    # ------------------------------------------------------------------ #
    #  Dictionaries & Domain Objects (Theme, Style, Menu, Mesh)
    # ------------------------------------------------------------------ #

    def load_dict(self, target: str | Path, kind: str | None = None) -> tuple[dict[str, Any], Path]:
        """Load a JSON/TextDic dictionary from an exact `Path` or resolve by `str` name."""
        path = self._resolve_read(target, kind)
        return TextAssetIO.load(path), path

    def save_dict(
        self,
        data: dict[str, Any],
        target: str | Path,
        kind: str | None = None,
        fmt: str = 'json',
    ) -> Path:
        """Save a dictionary to an exact `Path` or resolve target path by `str` name."""
        path = self._resolve_write(target, kind, fmt=fmt)
        return TextAssetIO.save(data, path)

    def load_object(self, target: str | Path, kind: str) -> tuple[Any, Path]:
        """Load and decode a structured asset via registered codec (or return dict)."""
        raw, path = self.load_dict(target, kind=kind)
        decoder = self._decoders.get(kind)
        return (decoder(raw) if decoder is not None else raw), path

    def save_object(
        self,
        obj: Any,
        target: str | Path,
        kind: str,
        fmt: str = 'json',
    ) -> Path:
        """Encode a domain object via registered codec (or `.to_dict()`) and save it."""
        if isinstance(obj, dict):
            data = obj
        elif kind in self._encoders:
            data = self._encoders[kind](obj)
        elif hasattr(obj, 'to_dict'):
            data = obj.to_dict()
        else:
            raise TypeError(f'No encoder for kind={kind!r} and {type(obj).__name__} has no to_dict().')
        return self.save_dict(data, target, kind=kind, fmt=fmt)


    # ------------------------------------------------------------------ #
    #  Models
    # ------------------------------------------------------------------ #

    def load_model(
        self,
        target: str | Path,
        kind: str = 'models',
        *,
        flip_v: bool = True,
        auto_bounds: bool = True,
        load_lods: bool = True,
        lod_distances: tuple[float, ...] = (15.0, 35.0, 70.0),
        max_draw_distance: float | None = None,
        texture_loader: Callable[[str | Path], Texture | None] | None = None,
    ) -> tuple[Any, Path]:
        """Load a 3D Model from an exact `Path` or resolve it by `str` name."""
        from .model_loader import ModelLoader

        path = self._resolve_read(target, kind)

        if texture_loader is None and self.textures is not None:
            def _default_tex_loader(tex_target: str | Path) -> Texture | None:
                try:
                    tex, _ = self.load_texture(tex_target)
                    return tex
                except FileNotFoundError:
                    return None
            texture_loader = _default_tex_loader

        model = ModelLoader.load(
            path,
            flip_v=flip_v,
            auto_bounds=auto_bounds,
            load_lods=load_lods,
            lod_distances=lod_distances,
            max_draw_distance=max_draw_distance,
            texture_loader=texture_loader,
        )
        return model, path

    def load_animation3d(
        self,
        target: str | Path,
        kind: str = 'animations3d',
    ) -> tuple[dict[str, Any], Path]:
        """Load standalone 3D skeletal animation clips (.glb) by name or exact Path."""
        from .model_loader import ModelLoader

        path = self._resolve_read(target, kind)
        return ModelLoader.load_animations(path), path

# ------------------------------------------------------------------ #
    #  Shaders
    # ------------------------------------------------------------------ #

    def load_shader(self, target: str | Path, kind: str = 'shaders') -> tuple[Any, Path]:
        """Load a ShaderAsset from a `.shader` manifest or a pair of `.vert`/`.frag` files."""
        from graphic_kit.shaders.shader import ShaderAsset

        if isinstance(target, Path):
            path = self._resolve_read(target, kind)
        else:
            path = self.resolver.find(kind, f'{target}.shader') if self.resolver else None
            if path is None:
                path = self._resolve_read(f'{target}.vert', kind)

        if path.suffix.lower() == '.shader':
            cfg = TextAssetIO.load(path)
            name = str(cfg.get('name') or path.stem).strip()
            vert_ref = str(cfg.get('vertex') or cfg.get('vs') or f'{path.stem}.vert').strip()
            frag_ref = str(cfg.get('fragment') or cfg.get('fs') or f'{path.stem}.frag').strip()

            vert_path = (path.parent / vert_ref) if (path.parent / vert_ref).is_file() else self._resolve_read(vert_ref, kind)
            frag_path = (path.parent / frag_ref) if (path.parent / frag_ref).is_file() else self._resolve_read(frag_ref, kind)

            raw_uniforms = cfg.get('uniforms')
            uniforms = dict(raw_uniforms) if isinstance(raw_uniforms, dict) else {}
            asset = ShaderAsset(
                name=name,
                vertex_source=vert_path.read_text(encoding='utf-8'),
                fragment_source=frag_path.read_text(encoding='utf-8'),
                uniforms=uniforms,
            )
            return asset, path

        stem = path.stem
        vert_path = path if path.suffix.lower() == '.vert' else self._resolve_read(f'{stem}.vert', kind)
        frag_path = path if path.suffix.lower() == '.frag' else self._resolve_read(f'{stem}.frag', kind)
        asset = ShaderAsset(
            name=stem,
            vertex_source=vert_path.read_text(encoding='utf-8'),
            fragment_source=frag_path.read_text(encoding='utf-8'),
        )
        return asset, vert_path

__all__ = [
    'AssetIO',
]
