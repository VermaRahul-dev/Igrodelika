from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.properties import (
    BooleanProperty,
    ListProperty,
    NumericProperty,
    ObjectProperty,
    OptionProperty,
    StringProperty,
)

from asset_kit.asset_manager import AssetManager


def unwrap_kivy_texture(tex: Any) -> Any:
    """Extract native Kivy Texture/TextureRegion from asset_kit.Texture wrapper."""
    return getattr(tex, 'native', tex) if tex is not None else None


def compile_frame_list(raw_frames: Any) -> list[tuple[Any, float | None]]:
    """Normalize frame definitions into [(source_or_texture, duration_or_None), ...]."""
    compiled: list[tuple[Any, float | None]] = []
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


@dataclass
class _LayerPlayer:
    """Independent playback state for a single static or animated layer."""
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
            return unwrap_kivy_texture(AssetManager.default().resolve_texture(target))
        return unwrap_kivy_texture(target)

    def _frame_dur(self, idx: int) -> float:
        _, per_dur = self.frames[idx]
        if per_dur is not None:
            return max(0.005, per_dur)
        if self.frame_durations and 0 <= idx < len(self.frame_durations):
            return max(0.005, float(self.frame_durations[idx]))
        return max(0.005, self.default_dur)

    def step(self, dt: float) -> tuple[bool, bool]:
        """Advance playback by dt. Returns (visual_changed, completed_now)."""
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
class AssetMixin:
    """Unified static, animated, and multi-layer asset mixin backed by AssetManager."""

    __events__ = ('on_animation_complete', 'on_layer_complete')

    # --- Unified Asset Source (str, Texture, dict, or list of layers) ---
    asset = ObjectProperty(None, allownone=True)
    fallback_asset = StringProperty('')
    region = ListProperty()
    region_origin = StringProperty('top_left')

    # --- Clips & Playback ---
    animations = ObjectProperty(None, allownone=True)
    current_clip = StringProperty('')
    frames = ListProperty()

    playing = BooleanProperty(False)
    auto_play = BooleanProperty(True)
    auto_update = BooleanProperty(False)  # True = internal Kivy Clock timer (for non-game UI)
    loop_count = NumericProperty(0)
    on_complete_action = OptionProperty('last', options=('last', 'first', 'hide'))

    frame_duration = NumericProperty(0.1)
    frame_durations = ListProperty()
    duration_func = ObjectProperty(None, allownone=True)
   

    def __init__(self, source: Any = None, **kwargs):
        if source is not None and 'asset' not in kwargs:
            kwargs['asset'] = source
        if 'source' in kwargs and 'asset' not in kwargs:
            kwargs['asset'] = kwargs.pop('source')

        self._layer_players: list[_LayerPlayer] = []
        self._layer_canvas_slots: list[tuple[Color, Rectangle]] = []
        self._clock_ev = None
        self._syncing_clip: bool = False

        super().__init__(**kwargs)

        self.bind(
            asset=self._on_asset_changed,
            fallback_asset=self._on_asset_changed,
            region=self._on_asset_changed,
            region_origin=self._on_asset_changed,
            animations=self._rebuild_from_properties,
            current_clip=self._on_current_clip_changed,
            frames=self._rebuild_from_properties,
            playing=self._sync_auto_timer,
            auto_update=self._sync_auto_timer,
            pos=self._sync_layers_geometry,
            size=self._sync_layers_geometry,
        )

    def _init_asset_state(self) -> None:
        """Call at the end of host __init__ once size/style/properties are ready."""
        if self.asset is not None and (not isinstance(self.asset, str) or self.asset.strip()):
            self._on_asset_changed()
        elif self.current_clip or self.frames:
            self._rebuild_single_clip()
        else:
            self._on_asset_changed()
        self._sync_auto_timer()

    # ------------------------------------------------------------------ #
    #  Events & Standalone Timer
    # ------------------------------------------------------------------ #

    def on_animation_complete(self) -> None:
        pass

    def on_layer_complete(self, layer_index: int) -> None:
        pass

    def _sync_auto_timer(self, *a) -> None:
        has_anim = any(p.playing and p.is_animated for p in self._layer_players)
        should_run = bool(self.auto_update and self.playing and has_anim)
        if should_run and self._clock_ev is None:
            self._clock_ev = Clock.schedule_interval(self._on_clock_tick, 1.0 / 60.0)
        elif not should_run and self._clock_ev is not None:
            self._clock_ev.cancel()
            self._clock_ev = None

    def _on_clock_tick(self, dt: float) -> None:
        self.update(dt)

    # ------------------------------------------------------------------ #
    #  Public Asset, Layer & Playback API
    # ------------------------------------------------------------------ #

    @property
    def is_layered(self) -> bool:
        return isinstance(self.asset, (list, tuple))

    @property
    def has_active_animation(self) -> bool:
        return any(p.is_animated for p in self._layer_players)

    def load_atlas(
        self,
        source_or_path: str | Path,
        auto_play: str = '',
        force: bool = False,
    ) -> dict[str, Any]:
        data = AssetManager.default().load_atlas(source_or_path, force=force)
        if auto_play:
            self.play(auto_play)
        return data

    def play(self, clip_name: str = '', restart: bool = True) -> None:
        if clip_name and not self.is_layered and self.current_clip != clip_name:
            self.current_clip = clip_name
        elif restart:
            for p in self._layer_players:
                if p.is_animated:
                    p.frame_idx = 0
                    p.loops_done = 0
                    p.elapsed = 0.0
                    p.visible = True
                    p.playing = True
            self._render_players()
        self.playing = True

    def play_layer(self, index: int, clip_name: str = '', restart: bool = True) -> None:
        """Start or switch animation on a specific layer without touching other layers."""
        if not (0 <= index < len(self._layer_players)):
            return
        if clip_name:
            self.set_layer_asset(index, clip_name)
            return
        p = self._layer_players[index]
        if p.is_animated:
            if restart:
                p.frame_idx = 0
                p.loops_done = 0
                p.elapsed = 0.0
            p.visible = True
            p.playing = True
            self._render_single_layer(index)
        self.playing = True

    def set_layer_asset(self, index: int, entry: Any) -> None:
        """Hot-swap a single layer (e.g., weapon, armor, or spell effect)."""
        if not (0 <= index < len(self._layer_players)):
            return
        player = self._compile_entry(entry, is_primary=False)
        if self.auto_play and player.is_animated:
            player.playing = True
        self._layer_players[index] = player
        self._render_single_layer(index)
        self._sync_auto_timer()

    def stop(self, reset_to_first: bool = True) -> None:
        self.playing = False
        if reset_to_first:
            for p in self._layer_players:
                if p.is_animated:
                    p.frame_idx = 0
                    p.loops_done = 0
                    p.elapsed = 0.0
            self._render_players()

    def clear_animation(self, restore_static: bool = True) -> None:
        self.playing = False
        self._syncing_clip = True
        try:
            self.current_clip = ''
            self.frames = []
        finally:
            self._syncing_clip = False
        if not self.is_layered:
            self._layer_players.clear()
        if restore_static:
            self._on_asset_changed()
        else:
            self._render_players()
        self._sync_auto_timer()

    # ------------------------------------------------------------------ #
    #  Deterministic Update Loop
    # ------------------------------------------------------------------ #

    def update(self, dt: float) -> bool:
        """Advance all animated layers by `dt` seconds."""
        if not self.playing or not self._layer_players:
            return False

        any_active = False
        any_completed_this_tick = False

        for idx, player in enumerate(self._layer_players):
            if not player.is_animated:
                continue

            changed, completed = player.step(dt)
            if changed:
                if self.is_layered:
                    self._render_single_layer(idx)
                else:
                    self._render_single_mode()

            if completed:
                any_completed_this_tick = True
                self.dispatch('on_layer_complete', idx)

            if player.playing:
                any_active = True

        if not any_active:
            self.playing = False
            self._sync_auto_timer()
            if any_completed_this_tick:
                self.dispatch('on_animation_complete')

        return any_active

    # ------------------------------------------------------------------ #
    #  Compilation & Rendering
    # ------------------------------------------------------------------ #

    def _compile_entry(self, item: Any, is_primary: bool = False) -> _LayerPlayer:
        # 1. Сплошной цвет (r, g, b, a) — только внутри списка слоёв
        if (
            not is_primary
            and isinstance(item, (tuple, list))
            and len(item) in (3, 4)
            and all(isinstance(c, (int, float)) and not isinstance(c, bool) for c in item)
        ):
            rgba = self._norm_rgba(item)
            return _LayerPlayer(base_rgba=rgba, is_solid_color=True)

        src = item
        rgba = (1.0, 1.0, 1.0, 1.0)
        loops = int(self.loop_count)
        complete_act = str(self.on_complete_action)
        dur = float(self.frame_duration)
        frame_durs = list(self.frame_durations) if is_primary else []
        offset = (0.0, 0.0)
        scale = 1.0

        if isinstance(item, dict):
            src = item.get('asset') or item.get('source') or item.get('clip') or ''
            if 'color' in item or 'tint' in item:
                rgba = self._norm_rgba(item.get('color') or item.get('tint'))
            if 'loop_count' in item:
                loops = int(item['loop_count'])
            elif 'loop' in item:
                loops = 0 if item['loop'] else 1
            if 'on_complete' in item:
                complete_act = str(item['on_complete'])
            if 'frame_duration' in item:
                dur = float(item['frame_duration'])
            if 'frame_durations' in item:
                frame_durs = list(item['frame_durations'])
            if 'offset' in item:
                ox, oy = item['offset']
                offset = (float(ox), float(oy))
            if 'scale' in item:
                scale = float(item['scale'])
        elif not is_primary and isinstance(item, (tuple, list)) and len(item) == 2:
            src, raw_col = item
            rgba = self._norm_rgba(raw_col)

        # 2. Проверка на анимационный клип
        if isinstance(src, str):
            key = src.strip()
            clip_data = None
            if isinstance(self.animations, dict) and key in self.animations:
                clip_data = self.animations[key]
            elif AssetManager.default().has_animation(key):
                clip_data = AssetManager.default().get_animation(key)

            if clip_data is not None:
                raw_frames = clip_data.get('frames', []) if isinstance(clip_data, dict) else clip_data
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

                compiled = compile_frame_list(raw_frames)
                return _LayerPlayer(
                    frames=compiled,
                    base_rgba=rgba,
                    loop_count=loops,
                    on_complete=complete_act,
                    default_dur=dur,
                    frame_durations=frame_durs,
                    offset=offset,
                    scale=scale,
                    playing=bool(compiled and self.auto_play),
                )

            # 3. Статический ассет (текстура, регион, MDI)
            px_getter = getattr(self, '_get_preferred_asset_px', None)
            pref_px = px_getter() if callable(px_getter) else None
            wrapped = AssetManager.default().resolve_visual(
                key,
                region=self.region if is_primary else None,
                origin=self.region_origin,
                preferred_size=pref_px,
                fallback=self.fallback_asset or None,
            )
            return _LayerPlayer(
                static_texture=unwrap_kivy_texture(wrapped),
                base_rgba=rgba,
                offset=offset,
                scale=scale,
            )

        return _LayerPlayer(
            static_texture=unwrap_kivy_texture(src),
            base_rgba=rgba,
            offset=offset,
            scale=scale,
        )

    def _on_asset_changed(self, *a) -> None:
        val = self.asset

        # Очищаем canvas-слоты слоёв при переходе в одиночный режим или очистке
        if not isinstance(val, (list, tuple)):
            for col_i, rect_i in self._layer_canvas_slots:
                col_i.rgba = (1.0, 1.0, 1.0, 0.0)
                rect_i.texture = None

        if val is None or (isinstance(val, str) and not val.strip()):
            self._layer_players.clear()
            self._render_single_mode()
            self._sync_auto_timer()
            return

        # Многослойный режим (список или кортеж слоёв)
        if isinstance(val, (list, tuple)):
            hook = getattr(self, '_on_asset_texture', None)
            if callable(hook):
                hook(None)

            self._layer_players = [self._compile_entry(it, is_primary=False) for it in val]
            with self.canvas:
                while len(self._layer_canvas_slots) < len(self._layer_players):
                    self._layer_canvas_slots.append(
                        (Color(1.0, 1.0, 1.0, 0.0), Rectangle(pos=self.pos, size=self.size))
                    )

            if any(p.is_animated for p in self._layer_players) and self.auto_play:
                self.playing = True
            self._render_players()
            self._sync_auto_timer()
            return

        # Одиночный режим (строка, словарь слоя или текстура)
        player = self._compile_entry(val, is_primary=True)
        self._layer_players = [player]
        if player.is_animated and self.auto_play:
            self.playing = True
        self._render_single_mode()
        self._sync_auto_timer()

    def _on_current_clip_changed(self, *a) -> None:
        if not self._syncing_clip and not self.is_layered:
            self._rebuild_single_clip()

    def _rebuild_from_properties(self, *a) -> None:
        if not self.is_layered:
            self._rebuild_single_clip()

    def _rebuild_single_clip(self) -> None:
        if self.current_clip:
            player = self._compile_entry(self.current_clip, is_primary=True)
        elif self.frames:
            compiled = compile_frame_list(self.frames)
            player = _LayerPlayer(
                frames=compiled,
                loop_count=int(self.loop_count),
                on_complete=str(self.on_complete_action),
                default_dur=float(self.frame_duration),
                frame_durations=list(self.frame_durations),
                playing=bool(compiled and self.auto_play),
            )
        else:
            self._on_asset_changed()
            return

        self._layer_players = [player]
        if player.is_animated and self.auto_play:
            self.playing = True
        self._render_single_mode()
        self._sync_auto_timer()

    def _render_players(self) -> None:
        if self.is_layered:
            for idx in range(len(self._layer_canvas_slots)):
                self._render_single_layer(idx)
        else:
            self._render_single_mode()

    def _render_single_mode(self) -> None:
        tex = self._layer_players[0].current_texture() if self._layer_players else None
        hook = getattr(self, '_on_asset_texture', None)
        if callable(hook):
            hook(tex)
        if self._layer_players and not self._layer_players[0].visible:
            hide_hook = getattr(self, '_on_asset_hidden', None)
            if callable(hide_hook):
                hide_hook()

    def _render_single_layer(self, idx: int) -> None:
        col_i, rect_i = self._layer_canvas_slots[idx]
        if idx >= len(self._layer_players):
            rect_i.texture = None
            col_i.rgba = (1.0, 1.0, 1.0, 0.0)
            return

        p = self._layer_players[idx]
        tex = p.current_texture()
        rect_i.texture = tex
        rect_i.pos, rect_i.size = self._compute_layer_rect(tex, p.offset, p.scale)

        global_tint = tuple(getattr(self, 'tint_color', (1.0, 1.0, 1.0, 1.0)))
        if p.visible and (p.is_solid_color or tex is not None):
            col_i.rgba = (
                p.base_rgba[0] * global_tint[0],
                p.base_rgba[1] * global_tint[1],
                p.base_rgba[2] * global_tint[2],
                p.base_rgba[3] * global_tint[3],
            )
        else:
            col_i.rgba = (1.0, 1.0, 1.0, 0.0)

    def _sync_layers_geometry(self, *a) -> None:
        if not self.is_layered:
            return
        for idx, p in enumerate(self._layer_players):
            _, rect_i = self._layer_canvas_slots[idx]
            rect_i.pos, rect_i.size = self._compute_layer_rect(rect_i.texture, p.offset, p.scale)

    def _compute_layer_rect(
        self,
        tex: Any,
        offset: tuple[float, float] = (0.0, 0.0),
        scale_mul: float = 1.0,
    ) -> tuple[tuple[float, float], tuple[float, float]]:
        w, h = float(self.width), float(self.height)
        x, y = float(self.x), float(self.y)
        ox, oy = offset

        if tex is None or getattr(self, 'fit_mode', 'contain') == 'fill' or w <= 0 or h <= 0:
            nw, nh = w * scale_mul, h * scale_mul
            return (x + (w - nw) / 2.0 + ox, y + (h - nh) / 2.0 + oy), (nw, nh)

        tw, th = float(tex.width), float(tex.height)
        if tw <= 0 or th <= 0:
            return (x + ox, y + oy), (w, h)

        fit_scale = min(w / tw, h / th) * scale_mul
        nw, nh = tw * fit_scale, th * fit_scale
        return (x + (w - nw) / 2.0 + ox, y + (h - nh) / 2.0 + oy), (nw, nh)

    @staticmethod
    def _norm_rgba(col) -> tuple[float, float, float, float]:
        it = iter(col)
        return (
            float(next(it, 1.0)),
            float(next(it, 1.0)),
            float(next(it, 1.0)),
            float(next(it, 1.0)),
        )
