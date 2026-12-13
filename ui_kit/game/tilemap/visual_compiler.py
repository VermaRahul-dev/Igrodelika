from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from asset_kit.manager.asset_manager import AssetManager


def unwrap_kivy_texture(tex: Any) -> Any:
    """Extract native Kivy Texture/TextureRegion from asset_kit.Texture wrapper."""
    return getattr(tex, 'native', tex) if tex is not None else None


def norm_rgba(col: Any) -> tuple[float, float, float, float]:
    """Normalize an RGB or RGBA sequence into a 4-float tuple."""
    it = iter(col)
    return (
        float(next(it, 1.0)),
        float(next(it, 1.0)),
        float(next(it, 1.0)),
        float(next(it, 1.0)),
    )


def compile_frame_list(raw_frames: Any) -> list[tuple[Any, float | None]]:
    """Normalize frame definitions into ``[(source_or_texture, duration_or_None), ...]``."""
    compiled: list[tuple[Any, float | None]] = list()
    if not raw_frames:
        return compiled

    for entry in raw_frames:
        if isinstance(entry, str):
            s = entry.strip()
            if s:
                compiled.append((s, None))
        elif isinstance(entry, dict):
            dur_val = entry.get('duration')
            dur = float(dur_val) if dur_val is not None else None
            if entry.get('texture') is not None:
                compiled.append((entry['texture'], dur))
            else:
                src = str(entry.get('source') or entry.get('src') or '').strip()
                if src:
                    compiled.append((src, dur))
        elif isinstance(entry, (list, tuple)) and len(entry) >= 1:
            raw_target = entry[0]
            dur = float(entry[1]) if len(entry) > 1 and entry[1] is not None else None
            if isinstance(raw_target, str):
                raw_target = raw_target.strip()
            if raw_target:
                compiled.append((raw_target, dur))
        elif entry is not None:
            compiled.append((entry, None))

    return compiled


def _apply_repeat_wrap(kivy_tex: Any) -> Any:
    """Enable repeat texture wrapping on standalone Kivy textures for seamless UV scrolling."""
    if kivy_tex is not None and getattr(kivy_tex, 'parent', None) is None:
        try:
            kivy_tex.wrap = 'repeat'
        except Exception:
            pass
    return kivy_tex


@dataclass(slots=True)
class CanvasLayerPlayer:
    """Widget-free playback state for a single static, solid-color, frame-animated, or UV-animated layer."""

    frames: list[tuple[Any, float | None]] = field(default_factory=list)
    static_texture: Any = None
    base_rgba: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
    is_solid_color: bool = False

    # Параметры UV-анимации (определяется по uv_size is not None)
    uv_size: tuple[float, float] | None = None
    uv_offset: tuple[float, float] = (0.0, 0.0)
    uv_scroll: tuple[float, float] = (0.0, 0.0)
    uv_step: tuple[float, float] = (0.0, 0.0)

    loop_count: int = 0
    on_complete: str = 'last'  # 'last' | 'first' | 'hide'
    default_dur: float = 0.1
    frame_durations: list[float] = field(default_factory=list)

    offset: tuple[float, float] = (0.0, 0.0)
    scale: float = 1.0
    visible: bool = True

    frame_idx: int = 0
    loops_done: int = 0
    elapsed: float = 0.0
    playing: bool = False

    @property
    def is_uv_animated(self) -> bool:
        return self.uv_size is not None

    @property
    def is_animated(self) -> bool:
        return bool(self.frames) or self.is_uv_animated

    def current_texture(self) -> Any:
        if not self.visible:
            return None
        if not self.frames:
            return self.static_texture
        target, _ = self.frames[self.frame_idx]
        if isinstance(target, str):
            mgr = AssetManager.default()
            return unwrap_kivy_texture(mgr.resolve_texture(target)) if mgr else None
        return unwrap_kivy_texture(target)

    def current_tex_coords(self, tex: Any) -> tuple[float, ...]:
        """Compute 8 UV coordinates for Kivy Rectangle taking uv_offset and uv_size into account."""
        base = tex.tex_coords  # (u0, v0, u1, v0, u1, v1, u0, v1)
        if self.uv_size is None:
            return tuple(base)

        u_min, v_min = float(base[0]), float(base[1])
        u_span = float(base[2]) - u_min
        v_span = float(base[5]) - v_min

        ou, ov = self.uv_offset
        wu, wv = self.uv_size

        u1 = u_min + ou * u_span
        u2 = u_min + (ou + wu) * u_span
        v1 = v_min + ov * v_span
        v2 = v_min + (ov + wv) * v_span
        return (u1, v1, u2, v1, u2, v2, u1, v2)

    def _frame_dur(self, idx: int) -> float:
        _, per_dur = self.frames[idx]
        if per_dur is not None:
            return max(0.005, per_dur)
        if self.frame_durations and 0 <= idx < len(self.frame_durations):
            return max(0.005, float(self.frame_durations[idx]))
        return max(0.005, self.default_dur)

    def step(self, dt: float) -> tuple[bool, bool]:
        """Advance playback by ``dt`` seconds. Returns ``(visual_changed, completed_now)``."""
        if not self.playing or not self.is_animated:
            return False, False

        dt_val = max(0.0, float(dt))
        changed = False
        completed = False

        # 1. Ветка UV-анимации
        if self.uv_size is not None:
            su, sv = self.uv_scroll
            if su != 0.0 or sv != 0.0:
                u = (self.uv_offset[0] + su * dt_val) % 1.0
                v = (self.uv_offset[1] + sv * dt_val) % 1.0
                self.uv_offset = (u, v)
                changed = True

            step_u, step_v = self.uv_step
            if step_u != 0.0 or step_v != 0.0:
                self.elapsed += dt_val
                cur_dur = max(0.005, self.default_dur)
                while self.elapsed >= cur_dur:
                    self.elapsed -= cur_dur
                    u = (self.uv_offset[0] + step_u) % 1.0
                    v = (self.uv_offset[1] + step_v) % 1.0
                    self.uv_offset = (u, v)
                    changed = True

            return changed, completed

        # 2. Ветка покадровой анимации
        self.elapsed += dt_val
        cur_dur = self._frame_dur(self.frame_idx)

        while self.elapsed >= cur_dur:
            self.elapsed -= cur_dur
            next_idx = self.frame_idx + 1

            if next_idx >= len(self.frames):
                self.loops_done += 1
                if self.loop_count <= 0 or self.loops_done < self.loop_count:
                    self.frame_idx = 0
                    changed = True
                else:
                    self.playing = False
                    completed = True
                    changed = True
                    if self.on_complete == 'first':
                        self.frame_idx = 0
                    elif self.on_complete == 'hide':
                        self.visible = False
                    else:
                        self.frame_idx = len(self.frames) - 1
                    break
            else:
                self.frame_idx = next_idx
                changed = True

            cur_dur = self._frame_dur(self.frame_idx)

        return changed, completed


def compile_visual_entry(
    item: Any,
    *,
    preferred_size: int | None = None,
    auto_play: bool = True,
    local_animations: dict[str, Any] | None = None,
    region: Any = None,
    region_origin: str = 'top_left',
    fallback: str | None = None,
    default_loop_count: int = 0,
    default_on_complete: str = 'last',
    default_duration: float = 0.1,
    default_frame_durations: list[float] | None = None,
) -> CanvasLayerPlayer:
    """Compile a declarative visual specification into a ``CanvasLayerPlayer``."""
    # 1. Solid RGBA/RGB color tuple
    if (
        isinstance(item, (tuple, list))
        and len(item) in (3, 4)
        and all(isinstance(c, (int, float)) and not isinstance(c, bool) for c in item)
    ):
        return CanvasLayerPlayer(base_rgba=norm_rgba(item), is_solid_color=True)

    src = item
    rgba = (1.0, 1.0, 1.0, 1.0)
    loops = int(default_loop_count)
    complete_act = str(default_on_complete)
    dur = float(default_duration)
    frame_durs: list[float] = list(default_frame_durations) if default_frame_durations else list()
    offset = (0.0, 0.0)
    scale = 1.0

    uv_size: tuple[float, float] | None = None
    uv_scroll = (0.0, 0.0)
    uv_step = (0.0, 0.0)
    uv_offset = (0.0, 0.0)

    if isinstance(item, dict):
        src = item.get('asset') or item.get('source') or item.get('clip') or item.get('animation') or ''
        if 'color' in item or 'tint' in item:
            rgba = norm_rgba(item.get('color') or item.get('tint'))
        if 'loop_count' in item:
            loops = int(item['loop_count'])
        elif 'loop' in item:
            loops = 0 if item['loop'] else 1
        if 'on_complete' in item:
            complete_act = str(item['on_complete'])
        if 'frame_duration' in item:
            dur = float(item['frame_duration'])
        elif 'fps' in item and float(item['fps']) > 0:
            dur = 1.0 / float(item['fps'])
        if 'frame_durations' in item:
            frame_durs = list(item['frame_durations'])
        if 'offset' in item:
            ox, oy = item['offset']
            offset = (float(ox), float(oy))
        if 'scale' in item:
            scale = float(item['scale'])

        if 'uv_size' in item and item['uv_size'] is not None:
            uv_size = (float(item['uv_size'][0]), float(item['uv_size'][1]))
        if 'uv_scroll' in item and item['uv_scroll'] is not None:
            uv_scroll = (float(item['uv_scroll'][0]), float(item['uv_scroll'][1]))
        if 'uv_step' in item and item['uv_step'] is not None:
            uv_step = (float(item['uv_step'][0]), float(item['uv_step'][1]))
        if 'uv_offset' in item and item['uv_offset'] is not None:
            uv_offset = (float(item['uv_offset'][0]), float(item['uv_offset'][1]))

        # Inline покадровый список в словаре
        if not src and 'frames' in item and item['frames']:
            compiled = compile_frame_list(item['frames'])
            return CanvasLayerPlayer(
                frames=compiled,
                base_rgba=rgba,
                loop_count=loops,
                on_complete=complete_act,
                default_dur=dur,
                frame_durations=frame_durs,
                offset=offset,
                scale=scale,
                playing=bool(compiled and auto_play),
            )

    elif isinstance(item, (tuple, list)) and len(item) == 2:
        src, raw_col = item
        rgba = norm_rgba(raw_col)

    mgr = AssetManager.default()

    # 2. Поиск по строковому идентификатору (клип анимации или ассет)
    if isinstance(src, str):
        key = src.strip()
        if not key:
            if isinstance(item, dict) and ('color' in item or 'tint' in item):
                return CanvasLayerPlayer(
                    base_rgba=rgba,
                    is_solid_color=True,
                    offset=offset,
                    scale=scale,
                )
            return CanvasLayerPlayer(visible=False)

        clip_data = None
        if isinstance(local_animations, dict) and key in local_animations:
            clip_data = local_animations[key]
        elif mgr is not None and mgr.has_animation(key):
            clip_data = mgr.get_animation(key)

        if clip_data is not None:
            if isinstance(clip_data, dict):
                if 'loop_count' in clip_data:
                    loops = int(clip_data['loop_count'])
                elif 'loop' in clip_data:
                    loops = 0 if clip_data['loop'] else 1
                if 'on_complete' in clip_data:
                    complete_act = str(clip_data['on_complete'])
                if 'default_duration' in clip_data:
                    dur = float(clip_data['default_duration'])
                elif 'duration' in clip_data:
                    dur = float(clip_data['duration'])
                elif 'fps' in clip_data and float(clip_data['fps']) > 0:
                    dur = 1.0 / float(clip_data['fps'])

                # Ветка UV-клипа из реестра анимаций
                if 'uv_size' in clip_data and clip_data['uv_size'] is not None:
                    c_size = clip_data['uv_size']
                    uv_size = (float(c_size[0]), float(c_size[1]))
                    if 'uv_scroll' in clip_data:
                        uv_scroll = (float(clip_data['uv_scroll'][0]), float(clip_data['uv_scroll'][1]))
                    if 'uv_step' in clip_data:
                        uv_step = (float(clip_data['uv_step'][0]), float(clip_data['uv_step'][1]))
                    if 'uv_offset' in clip_data:
                        uv_offset = (float(clip_data['uv_offset'][0]), float(clip_data['uv_offset'][1]))

                    base_tex = unwrap_kivy_texture(clip_data.get('texture'))
                    if base_tex is None and mgr is not None:
                        base_src = str(clip_data.get('source') or clip_data.get('asset') or '').strip()
                        if base_src:
                            base_tex = unwrap_kivy_texture(
                                mgr.resolve_visual(base_src, preferred_size=preferred_size)
                            )
                    _apply_repeat_wrap(base_tex)
                    return CanvasLayerPlayer(
                        static_texture=base_tex,
                        base_rgba=rgba,
                        uv_size=uv_size,
                        uv_offset=uv_offset,
                        uv_scroll=uv_scroll,
                        uv_step=uv_step,
                        loop_count=loops,
                        on_complete=complete_act,
                        default_dur=dur,
                        offset=offset,
                        scale=scale,
                        playing=bool(base_tex is not None and auto_play),
                    )

            # Ветка покадрового клипа из реестра анимаций
            raw_frames = clip_data.get('frames', list()) if isinstance(clip_data, dict) else clip_data
            compiled = compile_frame_list(raw_frames)
            return CanvasLayerPlayer(
                frames=compiled,
                base_rgba=rgba,
                loop_count=loops,
                on_complete=complete_act,
                default_dur=dur,
                frame_durations=frame_durs,
                offset=offset,
                scale=scale,
                playing=bool(compiled and auto_play),
            )

        # 3. Статический ассет (или inline UV-описание)
        if mgr is not None:
            wrapped = mgr.resolve_visual(
                key,
                region=region,
                origin=region_origin,
                preferred_size=preferred_size,
                fallback=fallback,
            )
            kivy_tex = unwrap_kivy_texture(wrapped)
            if uv_size is not None:
                _apply_repeat_wrap(kivy_tex)
            return CanvasLayerPlayer(
                static_texture=kivy_tex,
                base_rgba=rgba,
                uv_size=uv_size,
                uv_offset=uv_offset,
                uv_scroll=uv_scroll,
                uv_step=uv_step,
                loop_count=loops,
                on_complete=complete_act,
                default_dur=dur,
                offset=offset,
                scale=scale,
                playing=bool(uv_size is not None and kivy_tex is not None and auto_play),
            )

    kivy_tex = unwrap_kivy_texture(src)
    if uv_size is not None:
        _apply_repeat_wrap(kivy_tex)
    return CanvasLayerPlayer(
        static_texture=kivy_tex,
        base_rgba=rgba,
        uv_size=uv_size,
        uv_offset=uv_offset,
        uv_scroll=uv_scroll,
        uv_step=uv_step,
        loop_count=loops,
        on_complete=complete_act,
        default_dur=dur,
        offset=offset,
        scale=scale,
        playing=bool(uv_size is not None and kivy_tex is not None and auto_play),
    )


def compile_visual_stack(
    spec: Any,
    *,
    preferred_size: int | None = None,
    auto_play: bool = True,
) -> list[CanvasLayerPlayer]:
    """Compile a single visual spec or list of stacked layers into ``CanvasLayerPlayer`` list."""
    if spec is None or (isinstance(spec, str) and not spec.strip()):
        return list()

    is_color = (
        isinstance(spec, (tuple, list))
        and len(spec) in (3, 4)
        and all(isinstance(c, (int, float)) and not isinstance(c, bool) for c in spec)
    )

    is_tinted_pair = False
    if isinstance(spec, (tuple, list)) and len(spec) == 2:
        first_item, _ = spec
        is_tinted_pair = isinstance(first_item, (str, dict))

    if isinstance(spec, (list, tuple)) and not is_color and not is_tinted_pair:
        return [
            compile_visual_entry(entry, preferred_size=preferred_size, auto_play=auto_play)
            for entry in spec
        ]

    return [compile_visual_entry(spec, preferred_size=preferred_size, auto_play=auto_play)]
