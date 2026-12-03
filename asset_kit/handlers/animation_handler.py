from __future__ import annotations

from typing import Any

from ..bundle_context import BundleContext


class AnimationSectionHandler:
    """Parses 'animations' section into compiled clip dicts without writing to cache."""
    priority: int = 50
    kind: str = 'animations'

    def can_handle(self, section_key: str) -> bool:
        return section_key == 'animations'

    def handle(self, section_key: str, value: Any, ctx: BundleContext) -> dict[str, Any]:
        if not isinstance(value, dict):
            return {}

        owner_tex = ''
        if len(ctx.sliced_tex_names) == 1:
            (owner_tex,) = ctx.sliced_tex_names
        elif len(ctx.tex_names) == 1:
            (owner_tex,) = ctx.tex_names

        out: dict[str, Any] = {}
        for clip_name, clip_cfg in value.items():
            if not isinstance(clip_cfg, dict):
                continue
            key = str(clip_name)
            compiled = self._compile_clip(clip_cfg, clip_name=key, ctx=ctx)
            out[key] = compiled
            if owner_tex:
                out[f'{owner_tex}:{key}'] = compiled

        return out

    @staticmethod
    def _compile_clip(
        clip_cfg: dict[str, Any],
        clip_name: str,
        ctx: BundleContext,
    ) -> dict[str, Any]:
        fps = float(clip_cfg.get('fps', 0))
        default_dur = (
            (1.0 / fps)
            if fps > 0
            else float(clip_cfg.get('default_duration', clip_cfg.get('duration', 0.1)))
        )

        if 'loop_count' in clip_cfg:
            loop_count = int(clip_cfg['loop_count'])
        else:
            loop_count = 0 if bool(clip_cfg.get('loop', True)) else 1

        on_complete = str(clip_cfg.get('on_complete', 'last')).strip()

        def _resolve_token(token: str) -> str:
            if ':' in token or not ctx.tex_names:
                return token
            matches = [
                f'{t}:{token}'
                for t in ctx.tex_names
                if ctx.resolve_texture(f'{t}:{token}') is not None
            ]
            if len(matches) == 1:
                return matches[0]
            if len(matches) > 1:
                raise ValueError(
                    f'Ambiguous token {token!r} in animation {clip_name!r}: '
                    f'found in {matches}. Specify explicit "texture_name:region_name".'
                )
            return token

        # --- Ветка 1: UV-анимация (признак — наличие 'uv_size') ---
        if 'uv_size' in clip_cfg and clip_cfg['uv_size'] is not None:
            raw_size = clip_cfg['uv_size']
            uv_size = (float(raw_size[0]), float(raw_size[1]))

            raw_scroll = clip_cfg.get('uv_scroll')
            uv_scroll = (
                (float(raw_scroll[0]), float(raw_scroll[1]))
                if raw_scroll is not None
                else (0.0, 0.0)
            )

            raw_step = clip_cfg.get('uv_step')
            uv_step = (
                (float(raw_step[0]), float(raw_step[1]))
                if raw_step is not None
                else (0.0, 0.0)
            )

            raw_offset = clip_cfg.get('uv_offset')
            uv_offset = (
                (float(raw_offset[0]), float(raw_offset[1]))
                if raw_offset is not None
                else (0.0, 0.0)
            )

            raw_asset = str(
                clip_cfg.get('asset') or clip_cfg.get('source') or clip_cfg.get('texture') or ''
            ).strip()
            ref_str = _resolve_token(raw_asset) if raw_asset else ''
            resolved_tex = ctx.resolve_texture(ref_str) if ref_str else None

            return {
                'loop_count': loop_count,
                'on_complete': on_complete,
                'default_duration': default_dur,
                'texture': resolved_tex,
                'source': ref_str,
                'uv_size': uv_size,
                'uv_scroll': uv_scroll,
                'uv_step': uv_step,
                'uv_offset': uv_offset,
            }

        # --- Ветка 2: Покадровая анимация (признак — наличие 'frames') ---
        seq = clip_cfg.get('frames', [])

        if isinstance(seq, str):
            seq = [s.strip() for s in seq.split(',') if s.strip()]
        elif isinstance(seq, (int, float)):
            seq = [int(seq)]
        elif isinstance(seq, dict):
            seq = list(seq.values())

        compiled_frames: list[dict[str, Any]] = []
        for entry in seq:
            dur_override = None
            target = entry
            if isinstance(entry, dict):
                target = (
                    entry.get('source')
                    or entry.get('frame')
                    or entry.get('name')
                    or entry.get('index')
                )
                if 'duration' in entry and entry['duration'] is not None:
                    dur_override = float(entry['duration'])

            if target is None:
                continue

            ref_str = _resolve_token(str(target).strip())
            resolved_tex = ctx.resolve_texture(ref_str)
            if resolved_tex is not None:
                compiled_frames.append({'texture': resolved_tex, 'duration': dur_override})
            else:
                compiled_frames.append({'source': ref_str, 'duration': dur_override})

        return {
            'loop_count': loop_count,
            'on_complete': on_complete,
            'default_duration': default_dur,
            'frames': compiled_frames,
        }
