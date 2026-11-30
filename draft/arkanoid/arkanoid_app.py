from __future__ import annotations

from kivy.config import Config
Config.set('input', 'mouse', 'mouse,disable_multitouch')

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp

from asset_kit.asset_manager import AssetManager
from game_engine.worlds import TileGameObject
from draft.arkanoid.model.arkanoid_core import ArkanoidCore
from ui import StyledBoxLayout, StyledLabel, Theme, UI
from ui.game.tilemap.old.styled_game_map import StyledGameMap
from ui.game.tilemap.old.tile_map_adapter import TileMapAdapter
from ui.widgets.styled_timer import StyledSegmentDisplay
from ui.widgets.styled_tool_bar import StyledToolBar


BRICK_COLORS: dict[int, tuple[float, float, float, float]] = {
    0: (0.08, 0.10, 0.14, 1.0),  # Пустой фон
    1: (0.25, 0.80, 0.45, 1.0),  # 1 HP — Зелёный кирпич
    2: (0.98, 0.72, 0.18, 1.0),  # 2 HP — Оранжевый кирпич
    3: (0.92, 0.25, 0.35, 1.0),  # 3 HP — Красный бронированный кирпич
}


class ArkanoidApp(App):
    def build(self):
        mgr = AssetManager.default()
        mgr.load_lang('ui')
        try:
            mgr.load_bundle('explosion')
        except FileNotFoundError:
            pass
        self._boom = mgr.load_sound('explosion')

        UI.apply_theme(Theme(seed='#00897B', mode='dark'))

        self.core = ArkanoidCore(rows=18, cols=12)
        self._held_keys: set[int] = set()
        self.ball_obj: TileGameObject | None = None
        self.paddle_obj: TileGameObject | None = None

        root = StyledBoxLayout(
            orientation='vertical',
            size_x='fill',
            size_y='fill',
            padding='10dp',
            spacing='8dp',
        )

        # Верхняя панель
        top_bar = StyledToolBar(
            height=dp(48),
            tool_action=lambda tid: self._restart() if tid == 'restart' else None,
        )
        top_bar.add_tool(
            'Restart',
            icon='restart',
            tool_id='restart',
            style='outlined-button',
            auto_translate=False,
        )
        root.add_widget(top_bar)

        # Табло: Очки | Жизни
        hud = StyledBoxLayout(
            orientation='horizontal',
            align_items='center',
            style='surface-container',
            border_radius='10dp',
            padding=('14dp', '8dp'),
            size_x='fill',
            size_y='auto',
        )
        self.score_display = StyledSegmentDisplay(
            display_text='0000',
            render_mode='led_red',
            size_x=dp(120),
            size_y=dp(48),
        )
        hud.add_widget(self.score_display)
        hud.add_widget(StyledBoxLayout(size_x='fill', size_y=1))

        self.status_lbl = StyledLabel(
            text='Tap / Space to Launch | Lives: 3',
            style='body-medium',
            halign='right',
            size_x='auto',
            size_y='auto',
        )
        hud.add_widget(self.status_lbl)
        root.add_widget(hud)

        # Контейнер карты
        self.map_holder = StyledBoxLayout(
            orientation='vertical',
            size_x='fill',
            size_y='fill',
        )
        root.add_widget(self.map_holder)

        # Адаптер карты
        self.adapter = TileMapAdapter.create(
            rows=self.core.rows,
            cols=self.core.cols,
            fog_enabled=False,
        )
        self.adapter.add_layer(
            'board',
            default=0,
            colors=BRICK_COLORS,
        )
        self.adapter.add_layer(
            'vfx',
            kind='object',
            z_index=10,
            auto_clean=True,
        )

        self.game_map = StyledGameMap(
            adapter=self.adapter,
            cell_size=34,
            min_cell_size=18,
            max_cell_size=68,
            spacing=dp(1),
            auto_tick=True,
            scale_on_resize=True,
            size_x='fill',
            size_y='fill',
        )
        if hasattr(self.game_map, 'do_scroll_x'):
            self.game_map.do_scroll_x = False
            self.game_map.do_scroll_y = False

        self.map_holder.add_widget(self.game_map)

        Window.bind(on_key_down=self._on_key_down, on_key_up=self._on_key_up)
        self.game_map.bind(on_touch_down=self._on_touch, on_touch_move=self._on_touch)

        self._restart()
        Clock.schedule_interval(self._on_frame, 1.0 / 60.0)
        return root

    def _spawn_entities(self) -> None:
        tmap = self.adapter.tile_map
        tmap.clear_objects()

        self.paddle_obj = TileGameObject(
            entity_id='paddle',
            kind='paddle',
            row=self.core.paddle_row,
            col=self.core.paddle_col,
            scale=3.0,
            tint_color=(0.30, 0.90, 0.95, 1.0),
            assets={'default': 'mdi:minus-thick'},
        )
        self.ball_obj = TileGameObject(
            entity_id='ball',
            kind='ball',
            row=self.core.ball_r,
            col=self.core.ball_c,
            scale=0.65,
            tint_color=(1.00, 1.00, 1.00, 1.0),
            assets={'default': 'mdi:circle'},
        )
        tmap.add_object(self.paddle_obj)
        tmap.add_object(self.ball_obj)

    def _restart(self) -> None:
        self.core.reset()
        self._spawn_entities()
        self._sync_bricks()
        self._sync_actors()
        self.status_lbl.text = 'Tap / Space to Launch | Lives: 3'

    def _on_frame(self, dt: float) -> None:
        move_dir = 0.0
        if 276 in self._held_keys or 97 in self._held_keys:
            move_dir -= 1.0
        if 275 in self._held_keys or 100 in self._held_keys:
            move_dir += 1.0
        if move_dir != 0.0:
            self.core.move_paddle_to(self.core.paddle_col + move_dir * 12.0 * dt)

        events = self.core.step(dt)
        need_brick_sync = False

        for ev, r, c in events:
            if ev in ('brick_hit', 'brick_break'):
                need_brick_sync = True
                if ev == 'brick_break':
                    self._spawn_boom(r, c, scale=0.9)
            elif ev == 'miss':
                self._spawn_boom(r, c, scale=1.6)
                self.status_lbl.text = f'Tap to Launch | Lives: {self.core.lives}'
            elif ev == 'over':
                self.status_lbl.text = f'GAME OVER | Score: {self.core.score}'
            elif ev == 'win':
                self.status_lbl.text = f'YOU WIN! | Score: {self.core.score}'

        if need_brick_sync:
            self._sync_bricks()

        self._sync_actors()

    def _sync_bricks(self) -> None:
        for r in range(self.core.rows):
            for c in range(self.core.cols):
                hp = self.core.bricks.get((r, c), 0)
                self.adapter.set_cell('board', r, c, hp)
        self.score_display.display_text = f'{self.core.score:04d}'

    def _sync_actors(self) -> None:
        if self.paddle_obj:
            self.paddle_obj.row = self.core.paddle_row
            self.paddle_obj.col = self.core.paddle_col
        if self.ball_obj:
            self.ball_obj.row = self.core.ball_r
            self.ball_obj.col = self.core.ball_c
        self.adapter.notify_data_changed()

    def _spawn_boom(self, row: int, col: int, scale: float = 1.0) -> None:
        if self._boom:
            self._boom.stop()
            self._boom.seek(0)
            self._boom.play()

        boom = TileGameObject(
            entity_id=f'boom_{row}_{col}_{self.core.score}_{self.core.lives}',
            kind='explosion',
            entity_type='effect',
            layer='vfx',
            is_effect=True,
            auto_remove=True,
            row=float(row),
            col=float(col),
            scale=scale,
            assets='explosion',
        )
        self.adapter.tile_map.add_object(boom)

    def _on_key_down(self, _window, key: int, scancode: int, *_args) -> bool:
        self._held_keys.add(key)
        if scancode == 4:
            self._held_keys.add(276)
        elif scancode == 7:
            self._held_keys.add(275)

        if key in (32, 273) or scancode == 26:
            self.core.launch_ball()
            if not self.core.game_over and not self.core.won:
                self.status_lbl.text = f'Lives: {self.core.lives}'
            return True
        return False

    def _on_key_up(self, _window, key: int, scancode: int, *_args) -> bool:
        self._held_keys.discard(key)
        if scancode == 4:
            self._held_keys.discard(276)
        elif scancode == 7:
            self._held_keys.discard(275)
        return False

    def _on_touch(self, widget, touch) -> bool:
        if not widget.collide_point(*touch.pos):
            return False
        rel_x = (touch.x - widget.x) / max(1.0, widget.width)
        target_col = rel_x * self.core.cols
        self.core.move_paddle_to(target_col)
        if not self.core.ball_launched:
            self.core.launch_ball()
            if not self.core.game_over and not self.core.won:
                self.status_lbl.text = f'Lives: {self.core.lives}'
        return True


if __name__ == '__main__':
    ArkanoidApp().run()
