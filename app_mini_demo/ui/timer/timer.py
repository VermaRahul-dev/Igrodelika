# demo_timer.py
from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp

from ui_kit import StyledBoxLayout, StyledLabel, StyledSlider, Theme, UI
from ui_kit.widgets.styled_timer import StyledTimer
from ui_kit.widgets.styled_tool_bar import StyledToolBar


class TimerDemoApp(App):
    _FORMATS = ('seconds', 'mm_ss', 'hh_mm_ss', 'mm_ss_ms')

    def build(self):
        self._mode = 'dark'
        self._fmt_idx = 1  # 'mm_ss'
        self._use_game_loop = False
        UI.apply_theme(Theme(seed='#6750A4', mode=self._mode))

        root = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_hint=(1, 1),
        )

        # 1. Верхний тулбар управления таймерами
        top_bar = StyledToolBar(height=dp(48), tool_action=self._on_tool_action)
        top_bar.add_tool('Start', icon='play', tool_id='start', style='button')
        top_bar.add_tool('Pause', icon='pause', tool_id='pause', style='tonal-button')
        top_bar.add_tool('Reset', icon='restart', tool_id='reset', style='outlined-button')
        top_bar.add_divider()

        self.dir_btn = top_bar.add_tool('Mode: UP', tool_id='toggle_dir', style='tonal-button')
        self.fmt_btn = top_bar.add_tool('Format: mm_ss', tool_id='cycle_fmt', style='tonal-button')
        self.loop_btn = top_bar.add_tool('Clock: Auto', tool_id='toggle_loop', style='outlined-button')
        root.add_widget(top_bar)

        # 2. Центральная область с 3 стилями таймеров
        center = StyledBoxLayout(
            orientation='vertical',
            style='',
            padding='20dp',
            spacing='16dp',
            size_hint=(1, 1),
        )

        self.timers: list[StyledTimer] = []

        # Карточка 1: Стандартный StyledLabel
        card_label, t_label = self._create_timer_card(
            title='1. Default StyledLabel Mode (render_mode="label")',
            subtitle='Поддерживает все свойства StyledLabel: bold=True, font_size="42sp", токены палитры.',
            render_mode='label',
            timer_style='display-medium',
            timer_size=(260, 76),
            font_size='42sp',
            bold=True,
            color='primary',
        )
        center.add_widget(card_label)

        # Карточка 2: Заводские красные LED-палочки
        card_red, t_red = self._create_timer_card(
            title='2. Factory Red LED (render_mode="led_red")',
            subtitle='Острые 7-сегментные палочки в стиле промышленных и вокзальных электронных часов.',
            render_mode='led_red',
            timer_size=(260, 76),
        )
        center.add_widget(card_red)

        # Карточка 3: Старый зелёный калькулятор (ВЛИ / VFD)
        card_green, t_green = self._create_timer_card(
            title='3. Retro Calculator VFD (render_mode="vfd_green")',
            subtitle='Пузатые бирюзово-зелёные сегменты со свечением в стиле советских ВЛИ-калькуляторов.',
            render_mode='vfd_green',
            timer_size=(260, 76),
        )
        center.add_widget(card_green)

        self.timers.extend([t_label, t_red, t_green])
        root.add_widget(center)

        # 3. Нижний тулбар: скорость времени (time_scale) + тема
        bottom_bar = StyledToolBar(
            height=dp(48),
            border_width=list((0, dp(1), 0, 0)),
            tool_action=self._on_tool_action,
        )
        self.status_lbl = bottom_bar.add_text('Status: Ready (Auto Clock)', fill=True)
        bottom_bar.add_divider()

        self.scale_lbl = bottom_bar.add_text('Speed: 1.0x', fill=False)
        self.scale_lbl.size_x = 88
        self.scale_slider = StyledSlider(
            min_value=0.5,
            max_value=5.0,
            value=1.0,
            step=0.5,
            size_x=130,
            size_y=34,
            pos_y='center',
        )
        self.scale_slider.bind(value=self._on_scale_changed)
        bottom_bar.add_widget(self.scale_slider)

        bottom_bar.add_divider()
        self.theme_btn = bottom_bar.add_tool(
            'Dark', icon='theme-light-dark', tool_id='toggle_theme', style='outlined-button'
        )
        root.add_widget(bottom_bar)

        # Имитация внешнего игрового цикла (для теста auto_tick=False + timer.update(dt))
        Clock.schedule_interval(self._external_game_loop, 1.0 / 30.0)

        # Запускаем сразу для наглядности
        for t in self.timers:
            t.start()
        self.status_lbl.text = 'Status: Running (Auto Clock)'
        return root

    def _create_timer_card(
        self,
        title: str,
        subtitle: str,
        render_mode: str,
        timer_size: tuple[int, int],
        timer_style: str = 'title',
        **timer_kwargs,
    ):
        card = StyledBoxLayout(
            orientation='horizontal',
            style='panel',
            padding='16dp',
            spacing='16dp',
            align_items='center',
            size_x='fill',
            size_y='fill',
        )

        info = StyledBoxLayout(
            orientation='vertical',
            style='',
            spacing='4dp',
            size_x='fill',
            size_y='auto',
        )
        info.add_widget(StyledLabel(text=title, style='title', color='on_surface', size_x='fill', size_y='auto'))
        info.add_widget(StyledLabel(text=subtitle, style='body-medium', color='on_surface_variant', size_x='fill', size_y='auto'))
        card.add_widget(info)

        timer = StyledTimer(
            render_mode=render_mode,
            display_format=self._FORMATS[self._fmt_idx],
            count_mode='up',
            style=timer_style,
            size_x=timer_size,
            size_y=timer_size,
            on_finish=self._on_timer_finished,
            **timer_kwargs,
        )
        card.add_widget(timer)
        return card, timer

    # ------------------------------------------------------------------ #
    #  Handlers & External Game Loop
    # ------------------------------------------------------------------ #

    def _external_game_loop(self, dt: float) -> None:
        if not self._use_game_loop:
            return
        for t in self.timers:
            t.update(dt)

    def _on_timer_finished(self) -> None:
        self.status_lbl.text = 'Status: Countdown finished (00:00)!'

    def _on_scale_changed(self, _slider, val: float) -> None:
        scale = float(val)
        self.scale_lbl.text = f'Speed: {scale:.1f}x'
        for t in self.timers:
            t.time_scale = scale

    def _on_tool_action(self, tool_id: str) -> None:
        if tool_id == 'start':
            for t in self.timers:
                t.start()
            mode_txt = 'Game Loop update(dt)' if self._use_game_loop else 'Auto Clock'
            self.status_lbl.text = f'Status: Running ({mode_txt})'

        elif tool_id == 'pause':
            for t in self.timers:
                t.pause()
            self.status_lbl.text = 'Status: Paused'

        elif tool_id == 'reset':
            for t in self.timers:
                t.reset()
            self.status_lbl.text = 'Status: Reset'

        elif tool_id == 'toggle_dir':
            is_up = (self.timers[0].count_mode == 'up')
            new_dir = 'down' if is_up else 'up'
            self.dir_btn.text = f'Mode: {new_dir.upper()}'
            for t in self.timers:
                t.count_mode = new_dir
                if new_dir == 'down':
                    t.reset(45.0)
                    t.start(45.0)
                else:
                    t.reset(0.0)
                    t.start(0.0)
            self.status_lbl.text = f'Status: Switched to {new_dir.upper()}'

        elif tool_id == 'cycle_fmt':
            self._fmt_idx = (self._fmt_idx + 1) % len(self._FORMATS)
            fmt = self._FORMATS[self._fmt_idx]
            self.fmt_btn.text = f'Format: {fmt}'
            for t in self.timers:
                t.display_format = fmt
                if fmt == 'mm_ss_ms' and t.running and t.auto_tick:
                    t._unschedule_tick()
                    t._schedule_tick()

        elif tool_id == 'toggle_loop':
            self._use_game_loop = not self._use_game_loop
            self.loop_btn.text = 'Loop: update(dt)' if self._use_game_loop else 'Clock: Auto'
            for t in self.timers:
                t.auto_tick = not self._use_game_loop
            mode_txt = 'Game Loop update(dt)' if self._use_game_loop else 'Auto Clock'
            self.status_lbl.text = f'Status: {mode_txt}'

        elif tool_id == 'toggle_theme':
            self._mode = 'light' if self._mode == 'dark' else 'dark'
            self.theme_btn.text = 'Light' if self._mode == 'light' else 'Dark'
            UI.apply_theme(Theme(seed='#6750A4', mode=self._mode))


if __name__ == '__main__':
    TimerDemoApp().run()
