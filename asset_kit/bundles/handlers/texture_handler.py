from __future__ import annotations

from pathlib import Path
from typing import Any

from ..context import BundleContext
from graphic_kit.textures.texture import Texture


class TextureSectionHandler:
    """Parses 'texture', 'atlas', and 'textures' sections without writing to cache."""
    priority: int = 10
    kind: str = 'textures'

    def can_handle(self, section_key: str) -> bool:
        return section_key in ('texture', 'atlas', 'textures')

    def handle(self, section_key: str, value: Any, ctx: BundleContext) -> dict[str, Any]:
        out: dict[str, Any] = {}

        if section_key in ('texture', 'atlas'):
            items = value if isinstance(value, list) else [value]
            for i, entry in enumerate(items):
                fallback = ctx.default_name if len(items) == 1 else f'{ctx.default_name}_{i}'
                t_name, was_sliced = self._process_texture_entry(entry, fallback, ctx, out)
                if t_name:
                    ctx.tex_names.append(t_name)
                    if was_sliced:
                        ctx.sliced_tex_names.append(t_name)

        elif section_key == 'textures' and isinstance(value, dict):
            for alias, entry in value.items():
                if isinstance(entry, str):
                    normalized: dict[str, Any] = {'name': str(alias), 'source': entry}
                elif isinstance(entry, dict):
                    normalized = {'name': str(alias), **entry}
                else:
                    continue

                t_name, was_sliced = self._process_texture_entry(normalized, str(alias), ctx, out)
                if t_name:
                    ctx.tex_names.append(t_name)
                    if was_sliced:
                        ctx.sliced_tex_names.append(t_name)

        return out

    def _load_base_texture(
        self,
        src: str,
        tex_name: str,
        ctx: BundleContext,
        out: dict[str, Any],
    ) -> Texture:
        if not ctx.force:
            existing = ctx.resolve_texture(tex_name) or ctx.resolve_texture(src)
            if existing is not None:
                out[tex_name] = existing
                out[src] = existing
                return existing

        tex: Texture | None = None
        resolved_path: Path | None = None

        src_path = Path(src)
        if src_path.is_file():
            tex, resolved_path = ctx.io.load_texture(src_path)
        elif ctx.io.resolver is not None:
            for kind in ('textures', 'images', 'icons'):
                found = ctx.io.resolver.find(kind, src)
                if found is not None:
                    tex, resolved_path = ctx.io.load_texture(found)
                    break

        if tex is None or resolved_path is None:
            raise FileNotFoundError(f'Texture {src!r} not found.')

        tex = tex.clone(name=tex_name)
        for alias in (tex_name, src, resolved_path.stem, str(resolved_path)):
            if alias:
                out[alias] = tex
        return tex

    @staticmethod
    def _emit_region(
        tex_name: str,
        region_key: str,
        reg_tex: Texture,
        out: dict[str, Any],
        allow_short: bool = True,
    ) -> None:
        out[f'{tex_name}:{region_key}'] = reg_tex
        if allow_short:
            out[region_key] = reg_tex

    def _process_texture_entry(
        self,
        entry: str | dict[str, Any],
        fallback_name: str,
        ctx: BundleContext,
        out: dict[str, Any],
    ) -> tuple[str, bool]:
        if isinstance(entry, str):
            src = entry.strip()
            if not src:
                return ('', False)
            tex_name = Path(src).stem or fallback_name
            self._load_base_texture(src, tex_name, ctx, out)
            return (tex_name, False)

        if not isinstance(entry, dict):
            return ('', False)

        src = str(entry.get('source') or entry.get('src') or entry.get('texture') or '').strip()
        if not src:
            return ('', False)

        tex_name = str(entry.get('name') or Path(src).stem or fallback_name).strip()
        base_tex = self._load_base_texture(src, tex_name, ctx, out)
        wrap_mode = entry.get('wrap')
        
        if wrap_mode:
            base_tex.set_wrap(str(wrap_mode))


        has_regions = 'regions' in entry or 'frames' in entry or 'frame_size' in entry
        if not has_regions:
            return (tex_name, False)

        if ctx.io.textures is None:
            raise RuntimeError('TextureBackend is not configured on AssetIO.')

        origin = str(entry.get('origin', 'top_left')).strip().lower()
        def_w, def_h = self._parse_frame_size(entry.get('frame_size'))

        def _slice(x: int, y: int, w: int, h: int, rname: str) -> Texture:
            reg = ctx.io.textures.get_sub_region(
                base_tex, x, y, w, h, origin=origin, name=f'{tex_name}:{rname}'
            )
            if reg is None:
                raise RuntimeError(f'Failed to slice region {rname!r} from {tex_name!r}.')
            return reg

        raw_regions = entry.get('regions') if 'regions' in entry else entry.get('frames')
        sliced_any = False

        if isinstance(raw_regions, list):
            has_named = any(isinstance(it, dict) and it.get('name') for it in raw_regions)
            for i, item in enumerate(raw_regions):
                if not isinstance(item, dict):
                    continue
                idx = int(item.get('index', i))
                rname = str(item['name']) if item.get('name') else str(idx)
                reg = _slice(
                    int(item.get('x', 0)),
                    int(item.get('y', 0)),
                    int(item.get('w', def_w)),
                    int(item.get('h', def_h)),
                    rname=rname,
                )
                self._emit_region(tex_name, str(idx), reg, out, allow_short=not has_named)
                if item.get('name'):
                    self._emit_region(tex_name, str(item['name']), reg, out, allow_short=True)
                sliced_any = True

        elif isinstance(raw_regions, dict):
            for i, (rname, item) in enumerate(raw_regions.items()):
                if not isinstance(item, dict):
                    continue
                idx = int(item.get('index', i))
                reg = _slice(
                    int(item.get('x', 0)),
                    int(item.get('y', 0)),
                    int(item.get('w', def_w)),
                    int(item.get('h', def_h)),
                    rname=str(rname),
                )
                self._emit_region(tex_name, str(idx), reg, out, allow_short=False)
                self._emit_region(tex_name, str(rname), reg, out, allow_short=True)
                sliced_any = True

        elif def_w > 0 and def_h > 0:
            cols = max(1, base_tex.width // def_w)
            rows = max(1, base_tex.height // def_h)
            idx = 0
            for r in range(rows):
                for c in range(cols):
                    reg = _slice(c * def_w, r * def_h, def_w, def_h, rname=str(idx))
                    self._emit_region(tex_name, str(idx), reg, out, allow_short=True)
                    idx += 1
                    sliced_any = True

        return (tex_name, sliced_any)

    @staticmethod
    def _parse_frame_size(raw_size: Any) -> tuple[int, int]:
        if isinstance(raw_size, (int, float)) and not isinstance(raw_size, bool):
            val = int(raw_size)
            return (val, val)
        if isinstance(raw_size, str):
            parts = [p.strip() for p in raw_size.split(',') if p.strip()]
            if len(parts) == 1 and parts[0].isdigit():
                val = int(parts[0])
                return (val, val)
            if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                return (int(parts[0]), int(parts[1]))
            return (0, 0)
        if isinstance(raw_size, (list, tuple)) and len(raw_size) >= 2:
            return (int(raw_size[0]), int(raw_size[1]))
        if isinstance(raw_size, dict):
            return (int(raw_size.get('w', 0)), int(raw_size.get('h', 0)))
        return (0, 0)
