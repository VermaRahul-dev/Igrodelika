from .styled_segment_display import *
class StyledTimer(StyledSegmentDisplay):
    """
    Game timer widget built on top of StyledSegmentDisplay:
      - manages time state (seconds, count_mode='up'|'down', time_scale)
      - supports both internal Clock ticking (auto_tick=True) and manual game loop stepping via update(dt)
      - automatically blinks (blink_under) when remaining countdown time is low
    """


    seconds = NumericProperty(0.0)
    start_seconds = NumericProperty(0.0)
    running = BooleanProperty(False)
    auto_tick = BooleanProperty(True)
    time_scale = NumericProperty(1.0)
    count_mode = OptionProperty('up', options=['up', 'down'])
    display_format = OptionProperty(
        'seconds', options=['seconds', 'mm_ss', 'hh_mm_ss', 'mm_ss_ms']
    )
    min_digits = NumericProperty(2)
    blink_under = NumericProperty(0.0)  # если > 0 и count_mode=='down', мигает при seconds <= blink_under

    on_tick = ObjectProperty(None, allownone=True)
    on_finish = ObjectProperty(None, allownone=True)

    def __init__(self, theme=None, **kwargs):
        self._tick_ev = None
        super().__init__(theme=theme, **kwargs)

        self.bind(
            seconds=self._on_time_changed,
            display_format=self._on_time_changed,
            min_digits=self._on_time_changed,
            count_mode=self._on_time_changed,
            blink_under=self._on_time_changed,
            auto_tick=self._on_auto_tick_changed,
        )

        self._on_time_changed()
        if self.running and self.auto_tick:
            self._schedule_tick()

    # ------------------------------------------------------------------ #
    #  Public Timer API
    # ------------------------------------------------------------------ #

    def start(self, seconds: float | None = None) -> None:
        if seconds is not None:
            self.start_seconds = float(seconds)
            self.seconds = float(seconds)
        elif self.count_mode == 'down' and self.seconds <= 0 and self.start_seconds > 0:
            self.seconds = float(self.start_seconds)
        self.running = True

    def pause(self) -> None:
        self.running = False

    def stop(self) -> None:
        self.running = False
        self.seconds = float(self.start_seconds) if self.count_mode == 'down' else 0.0

    def reset(self, seconds: float | None = None) -> None:
        if seconds is not None:
            self.start_seconds = float(seconds)
        self.seconds = float(self.start_seconds) if self.count_mode == 'down' else 0.0

    # ------------------------------------------------------------------ #
    #  Tick & Game Loop Update
    # ------------------------------------------------------------------ #

    def on_running(self, _inst, value: bool) -> None:
        if value and self.auto_tick:
            self._schedule_tick()
        else:
            self._unschedule_tick()
        self._update_auto_blink()

    def _on_auto_tick_changed(self, _inst, value: bool) -> None:
        if value and self.running:
            self._schedule_tick()
        else:
            self._unschedule_tick()

    def _schedule_tick(self) -> None:
        if not self.auto_tick:
            return
        if self._tick_ev is None:
            interval = 0.05 if self.display_format == 'mm_ss_ms' else 0.1
            self._tick_ev = Clock.schedule_interval(self._on_clock_tick, interval)

    def _unschedule_tick(self) -> None:
        if self._tick_ev is not None:
            self._tick_ev.cancel()
            self._tick_ev = None

    def _on_clock_tick(self, dt: float) -> None:
        if self.auto_tick:
            self.update(dt)

    def update(self, dt: float) -> None:
        """Ручной шаг таймера для игрового цикла (используйте при auto_tick=False)."""
        if not self.running or dt <= 0:
            return
        scaled_dt = float(dt) * float(self.time_scale)
        if scaled_dt <= 0:
            return

        if self.count_mode == 'up':
            self.seconds += scaled_dt
            if callable(self.on_tick):
                self.on_tick(self.seconds)
        else:
            nxt = max(0.0, self.seconds - scaled_dt)
            self.seconds = nxt
            if callable(self.on_tick):
                self.on_tick(self.seconds)
            if nxt <= 0.0:
                self.running = False
                if callable(self.on_finish):
                    self.on_finish()

    # ------------------------------------------------------------------ #
    #  Formatting & Auto-Blink
    # ------------------------------------------------------------------ #

    def _format_time(self) -> str:
        val = max(0.0, float(self.seconds))
        fmt = self.display_format
        if fmt == 'seconds':
            whole = int(val)
            width = max(1, int(self.min_digits))
            return f'{whole:0{width}d}'
        if fmt == 'mm_ss':
            total = int(val)
            return f'{total // 60:02d}:{total % 60:02d}'
        if fmt == 'hh_mm_ss':
            total = int(val)
            h = total // 3600
            m = (total % 3600) // 60
            s = total % 60
            return f'{h:02d}:{m:02d}:{s:02d}'
        total = int(val)
        tenths = int((val - total) * 10)
        return f'{total // 60:02d}:{total % 60:02d}.{tenths}'

    def _update_auto_blink(self) -> None:
        if self.blink_under > 0 and self.count_mode == 'down':
            should_blink = (0 < self.seconds <= self.blink_under) and self.running
            if self.blinking != should_blink:
                self.blinking = should_blink

    def _on_time_changed(self, *_args) -> None:
        self.display_text = self._format_time()
        self._update_auto_blink()


Factory.register('StyledSegmentDisplay', cls=StyledSegmentDisplay)
Factory.register('StyledTimer', cls=StyledTimer)
