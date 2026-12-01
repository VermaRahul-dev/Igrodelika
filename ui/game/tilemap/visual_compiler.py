from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from asset_kit.asset_manager import AssetManager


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


@dataclass(slots=True)
class CanvasLayerPlayer:
    """Widget-free playback state for a single static, solid-color, or animated layer."""

    frames: list[tuple[Any, float | None]] = field(default_factory=list)
    static_texture: Any = None
    base_rgba: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
    is_solid_color: bool = False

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
    def is_animated(self) -> bool:
        return bool(self.frames)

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

    def _frame_dur(self, idx: int) -> float:
        _, per_dur = self.frames[idx]
        if per_dur is not None:
            return max(0.005, per_dur)
        if self.frame_durations and 0 <= idx < len(self.frame_durations):
            return max(0.005, float(self.frame_durations[idx]))
        return max(0.005, self.default_dur)

    def step(self, dt: float) -> tuple[bool, bool]:
        """Advance playback by ``dt`` seconds. Returns ``(visual_changed, completed_now)``."""
        if not self.playing or not self.frames:
            return False, False

        self.elapsed += max(0.0, float(dt))
        cur_dur = self._frame_dur(self.frame_idx)
        changed = False
        completed = False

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
) -> CanvasLayerPlayer:
    """Compile a declarative visual specification into a ``CanvasLayerPlayer``.

    Translates any supported asset, color, or animation definition into a uniform
    playback object ready for rendering in ``TileMapView``.

    Supported input formats for ``item``:
        * **Solid RGB/RGBA sequence**: ``(0.68, 0.74, 0.80, 1.0)`` or ``[1.0, 0.0, 0.0]``.
          Produces a solid-color player (``is_solid_color=True``) without a texture.
        * **Tinted pair**: ``('mdi:flag', (0.88, 0.16, 0.16, 1.0))`` — combines an
          asset identifier with an RGBA tint multiplier.
        * **Asset identifier string**: ``'grass_01'``, ``'atlas:tile_01'``,
          ``'mdi:bomb'``, or a registered animation clip name (e.g. ``'explosion'``).
        * **Configuration dictionary**: Supports keys ``asset`` / ``source`` / ``clip``
          / ``animation``, ``color`` / ``tint``, ``frames``, ``fps``, ``frame_duration``,
          ``frame_durations``, ``loop``, ``loop_count``, ``on_complete``, ``offset``,
          and ``scale``. If ``color``/``tint`` is provided without an asset source,
          compiles into a solid-color player.
        * **Direct Texture object**: A pre-loaded Kivy or ``asset_kit.Texture`` instance.

    Resolution priority for string sources:
        1. Blank string -> returns a solid-color player if ``color``/``tint`` was set
           in a dict, otherwise returns a hidden player (``visible=False``).
        2. Registered animation clip in ``AssetManager`` (``mgr.has_animation``).
        3. Static texture, atlas sub-region, or rendered MDI glyph (``mgr.resolve_visual``).

    Args:
        item: Raw visual definition from a tileset, entity state map, or UI style.
        preferred_size: Optional target pixel size hint used when rasterizing vector
            glyphs (e.g., ``mdi:*`` icons).
        auto_play: Whether animated clips should begin playing immediately upon creation.

    Returns:
        A configured ``CanvasLayerPlayer`` instance holding resolved textures,
        tint RGBA values, transform offsets, and animation playback state.
    """
    # 1. Solid RGBA/RGB color tuple (e.g., for Minesweeper cells)
    if (
        isinstance(item, (tuple, list))
        and len(item) in (3, 4)
        and all(isinstance(c, (int, float)) and not isinstance(c, bool) for c in item)
    ):
        return CanvasLayerPlayer(base_rgba=norm_rgba(item), is_solid_color=True)

    src = item
    rgba = (1.0, 1.0, 1.0, 1.0)
    loops = 0
    complete_act = 'last'
    dur = 0.1
    frame_durs: list[float] = list()
    offset = (0.0, 0.0)
    scale = 1.0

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

        # Поддержка inline-списка кадров прямо в словаре тайла (например, frames: [water_01, water_02])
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

    # 2. Animated clip lookup or solid color dict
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

        if mgr is not None and mgr.has_animation(key):
            clip_data = mgr.get_animation(key)
            raw_frames = clip_data.get('frames', list()) if isinstance(clip_data, dict) else clip_data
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

        # 3. Static texture, atlas region, or MDI icon
        if mgr is not None:
            wrapped = mgr.resolve_visual(key, preferred_size=preferred_size)
            return CanvasLayerPlayer(
                static_texture=unwrap_kivy_texture(wrapped),
                base_rgba=rgba,
                offset=offset,
                scale=scale,
            )

    return CanvasLayerPlayer(
        static_texture=unwrap_kivy_texture(src),
        base_rgba=rgba,
        offset=offset,
        scale=scale,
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

    # Check if spec is a list of stacked layers vs a single (r, g, b, a) or (asset, color) tuple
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
