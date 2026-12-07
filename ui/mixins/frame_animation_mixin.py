from __future__ import annotations

from pathlib import Path
from typing import Any

from kivy.properties import (
    BooleanProperty,
    ListProperty,
    NumericProperty,
    ObjectProperty,
    OptionProperty,
    StringProperty,
)


from asset_kit.manager.asset_manager import AssetManager
from bootstrap import get_assets


class FrameAnimationMixin:
    """Deterministic frame-by-frame animation player driven by `update(dt)`.

    Features:
      - Finite (`loop_count = N`) or infinite (`loop_count = 0`) playback.
      - End-of-animation behavior via `on_complete_action`: `'last' | 'first' | 'hide'`.
      - Zero reliance on Kivy Clock (safe for game loops, pause, time-scale, pooling).

    Optional host widget hooks:
      - `_apply_animation_texture(texture)` -> None
      - `_on_animation_hidden()` -> None
      - `_on_animation_cleared()` -> None
    """

    __events__ = ('on_animation_complete',)

    # --- Clip & frame sources ---
    animations = ObjectProperty(None, allownone=True)
    current_clip = StringProperty('')
    frames = ListProperty([])

    # --- Playback controls ---
    playing = BooleanProperty(False)
    loop_count = NumericProperty(0)  # 0 = infinite, 1 = play once, N = play N times
    on_complete_action = OptionProperty('last', options=('last', 'first', 'hide'))

    # --- Timing & callbacks ---
    frame_duration = NumericProperty(0.1)
    frame_durations = ListProperty([])
    duration_func = ObjectProperty(None, allownone=True)
    animation_complete = ObjectProperty(None, allownone=True)

    def __init__(self, **kwargs):
        self._compiled_frames: list[tuple[Any, float | None]] = []
        self._clip_loop_count: int = 0
        self._clip_default_dur: float | None = None
        self._clip_complete_action: str | None = None

        self._frame_idx: int = 0
        self._loops_done: int = 0
        self._elapsed: float = 0.0

        super().__init__(**kwargs)

        self.bind(
            animations=self._rebuild_clip,
            current_clip=self._rebuild_clip,
            frames=self._rebuild_clip,
            loop_count=self._sync_clip_flags,
            on_complete_action=self._sync_clip_flags,
        )
        self._init_animation_state()

    def _init_animation_state(self) -> None:
        """Call at the end of host __init__ once style/properties are ready."""
        if self.animations or self.frames or self.current_clip:
            self._rebuild_clip()

    # ------------------------------------------------------------------ #
    #  KV Event Stub & Emission
    # ------------------------------------------------------------------ #

    def on_animation_complete(self) -> None:
        """Default Kivy event handler (allows `on_animation_complete:` in KV)."""
        pass

    def _emit_animation_complete(self) -> None:
        if callable(self.animation_complete):
            self.animation_complete(self)
        self.dispatch('on_animation_complete')

    # ------------------------------------------------------------------ #
    #  Public Animation / Atlas API
    # ------------------------------------------------------------------ #

    @property
    def has_active_animation(self) -> bool:
        return bool(self._compiled_frames)

    @property
    def current_frame_index(self) -> int:
        return self._frame_idx

    @property
    def loops_completed(self) -> int:
        return self._loops_done

    def load_atlas(
        self,
        source_or_path: str | Path,
        auto_play: str = '',
        force: bool = False,
    ) -> dict[str, Any]:
        """Load an atlas / animation descriptor via AssetManager and optionally start a clip."""
        data = AssetManager.default().load_atlas(source_or_path, force=force)
        if auto_play:
            self.play(auto_play)
        return data

    def play(self, clip_name: str = '', restart: bool = True) -> None:
        """Activate a registered UIAssetManager clip, local clip, or direct frames list."""
        if clip_name and self.current_clip != clip_name:
            self.current_clip = clip_name
        elif restart:
            self._frame_idx = 0
            self._loops_done = 0
            self._elapsed = 0.0
            self._show_current_frame()
        self.playing = True

    def stop(self, reset_to_first: bool = True) -> None:
        """Pause playback and optionally reset to frame 0."""
        self.playing = False
        if reset_to_first and self._compiled_frames:
            self._frame_idx = 0
            self._loops_done = 0
            self._elapsed = 0.0
            self._show_current_frame()

    def clear_animation(self) -> None:
        """Unload active animation and notify host widget."""
        self.playing = False
        self._compiled_frames.clear()
        self._frame_idx = 0
        self._loops_done = 0
        self._elapsed = 0.0
        self.current_clip = ''
        self.frames = []
        hook = getattr(self, '_on_animation_cleared', None)
        if callable(hook):
            hook()

    def seek_frame(self, index: int) -> None:
        """Jump immediately to a specific frame index."""
        if not self._compiled_frames:
            return
        self._frame_idx = max(0, min(len(self._compiled_frames) - 1, int(index)))
        self._elapsed = 0.0
        self._show_current_frame()

    # ------------------------------------------------------------------ #
    #  Game-Loop Progression & Completion
    # ------------------------------------------------------------------ #

    def update(self, dt: float) -> bool:
        """Advance playback by `dt` seconds. Returns True while active, False when finished."""
        if not self.playing or not self._compiled_frames:
            return False

        self._elapsed += max(0.0, float(dt))
        cur_dur = self._get_frame_duration(self._frame_idx)

        while self._elapsed >= cur_dur:
            self._elapsed -= cur_dur
            next_idx = self._frame_idx + 1

            if next_idx >= len(self._compiled_frames):
                self._loops_done += 1
                target_loops = self._clip_loop_count

                if target_loops <= 0 or self._loops_done < target_loops:
                    self._frame_idx = 0
                else:
                    self._finish_playback()
                    return False
            else:
                self._frame_idx = next_idx

            cur_dur = self._get_frame_duration(self._frame_idx)

        self._show_current_frame()
        return True

    def _finish_playback(self) -> None:
        self.playing = False
        action = self._clip_complete_action or self.on_complete_action

        if action == 'first':
            self._frame_idx = 0
            self._show_current_frame()
        elif action == 'hide':
            hide_hook = getattr(self, '_on_animation_hidden', None)
            if callable(hide_hook):
                hide_hook()
        else:  # 'last'
            self._frame_idx = len(self._compiled_frames) - 1
            self._show_current_frame()

        self._emit_animation_complete()

    # ------------------------------------------------------------------ #
    #  Internal Clip Compilation & Frame Resolution
    # ------------------------------------------------------------------ #

    @staticmethod
    def _resolve_animation_texture(src: str):
        return AssetManager.default().resolve_texture(src)

    def _sync_clip_flags(self, *a) -> None:
        """Sync loop_count and on_complete_action without recompiling frames."""
        self._clip_loop_count = int(self.loop_count)
        self._clip_complete_action = str(self.on_complete_action)

    def _rebuild_clip(self, *a) -> None:
        self._compiled_frames.clear()
        self._frame_idx = 0
        self._loops_done = 0
        self._elapsed = 0.0
        self._clip_default_dur = None
        self._sync_clip_flags()

        raw_frames = None
        if self.current_clip:
            clip_data = None
            if isinstance(self.animations, dict):
                clip_data = self.animations.get(self.current_clip)
            if clip_data is None:
                clip_data = AssetManager.default().get_animation(self.current_clip)

            if isinstance(clip_data, dict):
                if 'loop_count' in clip_data:
                    self._clip_loop_count = int(clip_data['loop_count'])
                elif 'loop' in clip_data:
                    self._clip_loop_count = 0 if clip_data['loop'] else 1

                if 'on_complete' in clip_data:
                    self._clip_complete_action = str(clip_data['on_complete'])

                if 'default_duration' in clip_data:
                    self._clip_default_dur = float(clip_data['default_duration'])
                elif 'duration' in clip_data:
                    self._clip_default_dur = float(clip_data['duration'])

                raw_frames = clip_data.get('frames', [])
            elif isinstance(clip_data, (list, tuple)):
                raw_frames = clip_data

        if raw_frames is None and self.frames:
            raw_frames = self.frames

        if not raw_frames:
            hook = getattr(self, '_on_animation_cleared', None)
            if callable(hook):
                hook()
            return

        for entry in raw_frames:
            if isinstance(entry, str):
                self._compiled_frames.append((entry.strip(), None))
            elif isinstance(entry, dict):
                dur_val = entry.get('duration')
                dur = float(dur_val) if dur_val is not None else None
                if entry.get('texture') is not None:
                    self._compiled_frames.append((entry['texture'], dur))
                else:
                    src = str(entry.get('source') or entry.get('src') or '').strip()
                    if src:
                        self._compiled_frames.append((src, dur))
            elif isinstance(entry, (list, tuple)) and len(entry) >= 1:
                raw_target, *rest = entry
                first_rest = rest if rest else None
                dur = float(first_rest) if first_rest is not None else None
                if isinstance(raw_target, str):
                    raw_target = raw_target.strip()
                if raw_target:
                    self._compiled_frames.append((raw_target, dur))
            else:
                self._compiled_frames.append((entry, None))

        self._show_current_frame()

    def _get_frame_duration(self, idx: int) -> float:
        total = len(self._compiled_frames)
        if total <= 0:
            return 0.1

        if callable(self.duration_func):
            return max(0.005, float(self.duration_func(idx, total)))

        _, per_frame_dur = self._compiled_frames[idx]
        if per_frame_dur is not None:
            return max(0.005, per_frame_dur)

        if self.frame_durations and 0 <= idx < len(self.frame_durations):
            return max(0.005, float(self.frame_durations[idx]))

        if self._clip_default_dur is not None:
            return max(0.005, self._clip_default_dur)
        return max(0.005, float(self.frame_duration))

    def _show_current_frame(self) -> None:
        if not self._compiled_frames:
            return
        idx = max(0, min(len(self._compiled_frames) - 1, self._frame_idx))
        target, _ = self._compiled_frames[idx]

        tex = (
            self._resolve_animation_texture(target)
            if isinstance(target, str)
            else target
        )
        if tex is not None:
            apply_tex = getattr(self, '_apply_animation_texture', None)
            if callable(apply_tex):
                apply_tex(tex)
