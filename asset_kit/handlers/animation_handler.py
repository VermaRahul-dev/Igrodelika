from __future__ import annotations

from typing import Any

from ..asset_entry import AssetEntry, AssetOrigin
from ..bundle_context import BundleContext


class AnimationSectionHandler:
    """Handles 'animations' section in a bundle manifest."""
    priority: int = 50

    def can_handle(self, section_key: str) -> bool:
        return section_key == 'animations'

    def handle(self, section_key: str, value: Any, ctx: BundleContext) -> None:
        if not isinstance(value, dict):
            return

        owner_tex = ''
        if len(ctx.sliced_tex_names) == 1:
            (owner_tex,) = ctx.sliced_tex_names
        elif len(ctx.tex_names) == 1:
            (owner_tex,) = ctx.tex_names

        for clip_name, clip_cfg in value.items():
            if not isinstance(clip_cfg, dict):
                continue
            compiled = self._compile_clip(clip_cfg, clip_name=str(clip_name), ctx=ctx)
            aliases = (
                (str(clip_name), f'{owner_tex}:{clip_name}')
                if owner_tex
                else (str(clip_name),)
            )
            ctx.cache.put(
                AssetEntry(
                    kind='animations',
                    origin=AssetOrigin.CLIP,
                    value=compiled,
                    aliases=aliases,
                ),
                scope=ctx.scope,
                allow_ambiguous=True,
            )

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
        seq = clip_cfg.get('frames', [])

        if isinstance(seq, str):
            seq = [s.strip() for s in seq.split(',') if s.strip()]
        elif isinstance(seq, (int, float)):
            seq = [int(seq)]
        elif isinstance(seq, dict):
            seq = list(seq.values())

        def _resolve_token(token: str) -> str:
            if ':' in token or not ctx.tex_names:
                return token
            matches = [
                f'{t}:{token}'
                for t in ctx.tex_names
                if ctx.cache.get('textures', f'{t}:{token}') is not None
            ]
            if len(matches) == 1:
                return matches[0]
            if len(matches) > 1:
                raise ValueError(
                    f'Ambiguous frame {token!r} in animation {clip_name!r}: '
                    f'found in {matches}. Specify explicit "texture_name:region_name".'
                )
            return token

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
            cached_reg = ctx.cache.get('textures', ref_str)
            if cached_reg is not None:
                compiled_frames.append({'texture': cached_reg.value, 'duration': dur_override})
            else:
                compiled_frames.append({'source': ref_str, 'duration': dur_override})

        return {
            'loop_count': loop_count,
            'on_complete': on_complete,
            'default_duration': default_dur,
            'frames': compiled_frames,
        }
