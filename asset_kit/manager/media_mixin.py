from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
import re
from typing import Any

from ..asset_cache import CacheScope
from ..asset_entry import AssetEntry, AssetOrigin
from graphic_kit.g3d.m3d.model import Model
from graphic_kit.shaders.shader import ShaderAsset
from sound_kit.sound_pool import SoundPool
from graphic_kit.textures.texture import Texture
from ._protocol import AssetManagerProtocol

_MDI_BARE_NAME_RE = re.compile(r'^[a-zA-Z][a-zA-Z0-9-]*$')


class MediaAssetsMixin:
    """Textures, MDI glyphs, models, 3D animations, shaders, audio and tilemaps."""

    def _init_mixins(self: AssetManagerProtocol) -> None:
        self.register_reload_handler(('textures', 'images', 'icons'), self._reload_texture_entry)
        self.register_reload_handler(('sfx', 'music'), self._reload_sound_entry)

        super_init = getattr(super(), '_init_mixins', None)
        if callable(super_init):
            super_init()

    # ------------------------------------------------------------------ #
    #  Hot-Reload Strategies
    # ------------------------------------------------------------------ #

    def _reload_texture_entry(
        self: AssetManagerProtocol,
        entry: AssetEntry[Any],
        new_path: Path,
        scope: CacheScope,
    ) -> None:
        if self.io.textures is None:
            return
        tex, _ = self.io.load_texture(new_path)
        tex = tex.clone(name=entry.primary_name)
        self.cache.put(
            AssetEntry(
                kind=entry.kind,
                origin=AssetOrigin.FILE,
                value=tex,
                aliases=entry.aliases,
                source_path=new_path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )

    def _reload_sound_entry(
        self: AssetManagerProtocol,
        entry: AssetEntry[Any],
        new_path: Path,
        scope: CacheScope,
    ) -> None:
        if self.io.sounds is None:
            return
        snd, _ = self.io.load_sound(new_path, streaming=(entry.kind == 'music'))
        self.cache.put(
            AssetEntry(
                kind=entry.kind,
                origin=AssetOrigin.FILE,
                value=snd,
                aliases=entry.aliases,
                source_path=new_path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )

    # ------------------------------------------------------------------ #
    #  3D Models, Animations & Shaders
    # ------------------------------------------------------------------ #

    def load_model(
        self: AssetManagerProtocol,
        target: str | Path,
        *,
        flip_v: bool = True,
        auto_bounds: bool = True,
        load_lods: bool = True,
        lod_distances: tuple[float, ...] = (15.0, 35.0, 70.0),
        max_draw_distance: float | None = None,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> Model:
        key = str(target).strip()
        if not force:
            cached = self.cache.get('models', key)
            if cached is not None:
                return cached.value

        model, resolved_path = self.io.load_model(
            target,
            flip_v=flip_v,
            auto_bounds=auto_bounds,
            load_lods=load_lods,
            lod_distances=lod_distances,
            max_draw_distance=max_draw_distance,
            texture_loader=lambda t: self.load_texture(t, scope=scope, force=force),
        )

        aliases = tuple(dict.fromkeys((key, resolved_path.stem, str(resolved_path))))
        self.cache.put(
            AssetEntry(
                kind='models',
                origin=AssetOrigin.FILE,
                value=model,
                aliases=aliases,
                source_path=resolved_path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return model

    def load_animation3d(
        self: AssetManagerProtocol,
        target: str | Path,
        *,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, Any]:
        key = str(target).strip()
        if not force:
            cached = self.cache.get('animations3d', key)
            if cached is not None:
                return cached.value

        clips, resolved_path = self.io.load_animation3d(target)

        aliases = tuple(dict.fromkeys((key, resolved_path.stem, str(resolved_path))))
        self.cache.put(
            AssetEntry(
                kind='animations3d',
                origin=AssetOrigin.FILE,
                value=clips,
                aliases=aliases,
                source_path=resolved_path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return clips

    def load_shader(
        self: AssetManagerProtocol,
        target: str | Path,
        *,
        scope: CacheScope = CacheScope.SHARED,
        force: bool = False,
    ) -> ShaderAsset:
        key = str(target).strip()
        if not force:
            cached = self.cache.get('shaders', key)
            if cached is not None:
                return cached.value

        shader, resolved_path = self.io.load_shader(target)
        aliases = tuple(dict.fromkeys((key, shader.name, resolved_path.stem, str(resolved_path))))
        self.cache.put(
            AssetEntry(
                kind='shaders',
                origin=AssetOrigin.FILE,
                value=shader,
                aliases=aliases,
                source_path=resolved_path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return shader

    # ------------------------------------------------------------------ #
    #  Audio (SFX & Music)
    # ------------------------------------------------------------------ #

    def load_sound(
        self: AssetManagerProtocol,
        target: str | Path,
        kind: str = 'sfx',
        streaming: bool = False,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> Any:
        if self.io.sounds is None:
            return None

        key = str(target).strip()
        if not force:
            cached = self.cache.get(kind, key)
            if cached is not None:
                return cached.value
            if self.cache.is_missed(kind, key):
                return None

        try:
            snd, resolved_path = self.io.load_sound(target, kind=kind, streaming=streaming)
        except Exception:
            self.cache.mark_missed(kind, key)
            return None

        aliases = tuple(dict.fromkeys((key, resolved_path.stem, str(resolved_path))))
        self.cache.put(
            AssetEntry(
                kind=kind,
                origin=AssetOrigin.FILE,
                value=snd,
                aliases=aliases,
                source_path=resolved_path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return snd

    def load_music(
        self: AssetManagerProtocol,
        target: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> Any:
        return self.load_sound(target, kind='music', streaming=True, scope=scope, force=force)

    def load_sound_pool(
        self: AssetManagerProtocol,
        target: str | Path,
        channels: int = 4,
        kind: str = 'sfx',
        volume: float = 1.0,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> SoundPool:
        if self.io.sounds is None:
            return SoundPool([], volume=volume)

        count = max(1, int(channels))
        base_key = str(target).strip()
        pool_key = f'pool:{count}:{base_key}'

        if not force:
            cached = self.cache.get(kind, pool_key)
            if cached is not None:
                pool: SoundPool = cached.value
                pool.set_volume(volume)
                return pool
            if self.cache.is_missed(kind, base_key):
                return SoundPool([], volume=volume)

        instances: list[Any] = []
        resolved_path: Path | None = None

        try:
            for _ in range(count):
                snd, resolved_path = self.io.load_sound(target, kind=kind, streaming=False)
                if snd is not None:
                    instances.append(snd)
        except Exception:
            if not instances:
                self.cache.mark_missed(kind, base_key)
                return SoundPool([], volume=volume)

        if not instances or resolved_path is None:
            self.cache.mark_missed(kind, base_key)
            return SoundPool([], volume=volume)

        pool = SoundPool(instances, volume=volume)
        aliases = tuple(
            dict.fromkeys((
                pool_key,
                f'pool:{count}:{resolved_path.stem}',
                f'pool:{count}:{resolved_path}',
            ))
        )
        self.cache.put(
            AssetEntry(
                kind=kind,
                origin=AssetOrigin.FILE,
                value=pool,
                aliases=aliases,
                source_path=resolved_path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return pool

    # ------------------------------------------------------------------ #
    #  Textures, Regions & MDI Icons
    # ------------------------------------------------------------------ #

    def _resolve_mdi_icon(
        self: AssetManagerProtocol,
        key: str,
        scope: CacheScope = CacheScope.SHARED,
        force: bool = False,
    ) -> Texture | None:
        icon_spec = key[4:].strip() if key.startswith('mdi:') else key.strip()
        if not icon_spec:
            return None

        name, sep, size_str = icon_spec.partition('@')
        clean_name = name.strip()
        if not clean_name or '/' in clean_name or '\\' in clean_name or '.' in clean_name:
            return None

        px_size = int(size_str) if (sep and size_str.isdigit() and int(size_str) > 0) else 64
        canonical = f'mdi:{clean_name}@{px_size}'

        if not force:
            cached = self.cache.get('textures', canonical)
            if cached is not None:
                return cached.value
            if self.cache.is_missed('textures', canonical):
                return None

        tex = self.io.render_glyph(clean_name, px_size)
        if tex is None:
            self.cache.mark_missed('textures', canonical)
            return None

        aliases_list = [canonical, key]
        if not sep:
            aliases_list.append(f'mdi:{clean_name}')

        self.cache.put(
            AssetEntry(
                kind='textures',
                origin=AssetOrigin.GLYPH,
                value=tex,
                aliases=tuple(dict.fromkeys(aliases_list)),
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return tex

    def load_texture(
        self: AssetManagerProtocol,
        target: str | Path,
        kinds: Iterable[str] = ('textures', 'images', 'icons'),
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> Texture | None:
        key = str(target).strip()
        if not key:
            return None

        if not force:
            cached = self.cache.get('textures', key)
            if cached is not None:
                return cached.value
            if self.cache.is_missed('textures', key):
                return None

        if key.startswith('mdi:'):
            tex = self._resolve_mdi_icon(key, scope=CacheScope.SHARED, force=force)
            if tex is None:
                self.cache.mark_missed('textures', key)
            return tex

        if self.io.textures is not None:
            resolved: Path | None = None
            if isinstance(target, Path):
                resolved = target if target.is_file() else None
            else:
                for kind in kinds:
                    resolved = self.resolver.find(kind, key)
                    if resolved is not None:
                        break

            if resolved is not None:
                resolved_str = str(resolved)
                if not force:
                    existing = self.cache.get('textures', resolved_str)
                    if existing is not None:
                        return existing.value

                try:
                    tex, _ = self.io.load_texture(resolved)
                except Exception:
                    self.cache.mark_missed('textures', key)
                    return None

                aliases = tuple(dict.fromkeys((key, resolved.stem, resolved_str)))
                self.cache.put(
                    AssetEntry(
                        kind='textures',
                        origin=AssetOrigin.FILE,
                        value=tex,
                        aliases=aliases,
                        source_path=resolved,
                    ),
                    scope=scope,
                    allow_ambiguous=True,
                )
                return tex

        if _MDI_BARE_NAME_RE.fullmatch(key):
            tex = self._resolve_mdi_icon(key, scope=CacheScope.SHARED, force=force)
            if tex is not None:
                return tex

        self.cache.mark_missed('textures', key)
        return None

    def resolve_texture(
        self: AssetManagerProtocol,
        src: str | Path,
        region: Iterable[int] | None = None,
        origin: str = 'top_left',
        scope: CacheScope = CacheScope.LOCAL,
    ) -> Texture | None:
        key = str(src).strip()
        if not key:
            return None

        if key.startswith('mdi:'):
            return self._resolve_mdi_icon(key, scope=CacheScope.SHARED)

        reg_list = list(region) if region else []
        if len(reg_list) == 4:
            rx, ry, rw, rh = (int(v) for v in reg_list)
            norm_origin = str(origin or 'top_left').strip().lower()
            rect_key = f'{key}#rect:{rx},{ry},{rw},{rh}:{norm_origin}'

            cached_rect = self.cache.get('textures', rect_key)
            if cached_rect is not None:
                return cached_rect.value

            base_tex = self.load_texture(src, scope=scope)
            if base_tex is None or self.io.textures is None:
                return None

            sub_tex = self.io.textures.get_sub_region(
                base_tex, rx, ry, rw, rh, origin=norm_origin, name=rect_key
            )
            if sub_tex is not None:
                self.cache.put(
                    AssetEntry(
                        kind='textures',
                        origin=AssetOrigin.REGION,
                        value=sub_tex,
                        aliases=(rect_key,),
                    ),
                    scope=scope,
                    allow_ambiguous=True,
                )
            return sub_tex

        return self.load_texture(src, scope=scope)

    def resolve_visual(
        self: AssetManagerProtocol,
        src: str | Path,
        *,
        region: Iterable[int] | None = None,
        origin: str = 'top_left',
        preferred_size: int | None = None,
        fallback: str | None = None,
        scope: CacheScope = CacheScope.LOCAL,
    ) -> Texture | None:
        key = str(src or '').strip()
        if key:
            if not key.startswith('mdi:') and preferred_size and _MDI_BARE_NAME_RE.fullmatch(key):
                has_file = any(
                    self.resolver.find(k, key) is not None
                    for k in ('icons', 'textures', 'images')
                )
                if not has_file:
                    tex = self._resolve_mdi_icon(
                        f'mdi:{key}@{int(preferred_size)}',
                        scope=CacheScope.SHARED,
                    )
                    if tex is not None:
                        return tex

            if key.startswith('mdi:') and '@' not in key and preferred_size:
                key = f'{key}@{int(preferred_size)}'

            tex = self.resolve_texture(key, region=region, origin=origin, scope=scope)
            if tex is not None:
                return tex

        if fallback:
            fb_key = str(fallback).strip()
            if fb_key and fb_key != key:
                return self.resolve_visual(
                    fb_key,
                    preferred_size=preferred_size,
                    fallback=None,
                    scope=CacheScope.SHARED,
                )
        return None

    def resolve_texture_async(
        self: AssetManagerProtocol,
        src: str | Path,
        callback: Callable[[Texture | None], None],
        *,
        region: Iterable[int] | None = None,
        origin: str = 'top_left',
        preferred_size: int | None = None,
        fallback: str | None = None,
        scope: CacheScope = CacheScope.LOCAL,
    ) -> None:
        tex = self.resolve_visual(
            src,
            region=region,
            origin=origin,
            preferred_size=preferred_size,
            fallback=fallback,
            scope=scope,
        )
        callback(tex)

    def save_texture(
        self: AssetManagerProtocol,
        texture: Texture,
        target: str | Path,
        kind: str = 'textures',
        fmt: str = 'png',
    ) -> Path:
        return self.io.save_texture(texture, target, kind=kind, fmt=fmt)

    def get_region(self: AssetManagerProtocol, ref: str) -> Texture | None:
        cached = self.cache.get('textures', str(ref).strip())
        return cached.value if cached is not None else None

    def get_animation(self: AssetManagerProtocol, name: str) -> dict[str, Any] | None:
        cached = self.cache.get('animations', str(name).strip())
        return cached.value if cached is not None else None

    def has_animation(self: AssetManagerProtocol, name: str) -> bool:
        key = str(name or '').strip()
        if not key:
            return False
        return self.cache.get('animations', key) is not None

    # ------------------------------------------------------------------ #
    #  TileMaps & Tilesets
    # ------------------------------------------------------------------ #

    def load_tileset(
        self: AssetManagerProtocol,
        name: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, Any]:
        key = str(name).strip()
        if not force:
            cached = self.cache.get('tilesets', key)
            if cached is not None and isinstance(cached.value, dict):
                return cached.value.get('tileset', cached.value)

        raw, resolved_path = self.io.load_object(name, kind='tilesets')
        data = raw.get('tileset', raw) if isinstance(raw, dict) else {}

        aliases = tuple(dict.fromkeys((key, resolved_path.stem, str(resolved_path))))
        self.cache.put(
            AssetEntry(
                kind='tilesets',
                origin=AssetOrigin.FILE,
                value=data,
                aliases=aliases,
                source_path=resolved_path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return data

    def load_map_spec(
        self: AssetManagerProtocol,
        name: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, Any]:
        key = str(name).strip()
        if not force:
            cached = self.cache.get('tilemaps', key)
            if cached is not None and isinstance(cached.value, dict):
                return cached.value.get('map', cached.value)

        raw, resolved_path = self.io.load_object(name, kind='tilemaps')
        data = raw.get('map', raw) if isinstance(raw, dict) else {}

        aliases = tuple(dict.fromkeys((key, resolved_path.stem, str(resolved_path))))
        self.cache.put(
            AssetEntry(
                kind='tilemaps',
                origin=AssetOrigin.FILE,
                value=data,
                aliases=aliases,
                source_path=resolved_path,
            ),
            scope=scope,
            allow_ambiguous=True,
        )
        return data
