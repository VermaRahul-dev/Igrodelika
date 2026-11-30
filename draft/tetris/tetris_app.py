from __future__ import annotations

from kivy.config import Config
Config.set('input', 'mouse', 'mouse,disable_multitouch')

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp

from asset_kit.asset_manager import AssetManager
from game_engine.worlds import TileGameObject
from draft.tetris.model.tetris_core import TetrisCore
from ui import StyledBoxLayout, StyledLabel, Theme, UI
from ui.game.tilemap.old.styled_game_map import StyledGameMap
from ui.game.tilemap.old.tile_map_adapter import TileMapAdapter
from ui.widgets.styled_timer import StyledSegmentDisplay
from ui.widgets.styled_tool_bar import StyledToolBar


PIECE_COLORS: dict[int, tuple[float, float, float, float]] = {
    0: (0.10, 0.12, 0.16, 1.0),  # Пустая клетка стакана
    1: (0.20, 0.85, 0.95, 1.0),  # I — Голубой
    2: (0.98, 0.85, 0.20, 1.0),  # O — Жёлтый
    3: (0.75, 0.35, 0.95, 1.0),  # T — Фиолетовый
    4: (0.25, 0.85, 0.40, 1.0),  # S — Зелёный
    5: (0.95, 0.28, 0.28, 1.0),  # Z — Красный
    6: (0.25, 0.48, 0.98, 1.0),  # J — Синий
    7: (0.98, 0.55, 0.18, 1.0),  # L — Оранжевый
}


class TetrisApp(App):
    def build(self):
        mgr = AssetManager.default()
        mgr.load_lang('ui')
        try:
            mgr.load_bundle('explosion')
        except FileNotFoundError:
            pass
        self._boom = mgr.load_sound('explosion')

        UI.apply_theme(Theme(seed='#1565C0', mode='dark'))

        self.core = TetrisCore(rows=20, cols=10)
        self._tick_event = None
        self._held_keys: set[int] = set()
        self._touch_start: tuple[float, float] | None = None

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

        # Табло: Очки | Линии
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
            text='Lines: 0',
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

        # Адаптер стакана 20x10
        self.adapter = TileMapAdapter.create(
            rows=self.core.rows,
            cols=self.core.cols,
            fog_enabled=False,
        )
        self.adapter.add_layer(
            'board',
            default=0,
            colors=PIECE_COLORS,
        )
        self.adapter.add_layer(
            'vfx',
            kind='object',
            z_index=10,
            auto_clean=True,
        )

        self.game_map = StyledGameMap(
            adapter=self.adapter,
            cell_size=32,
            min_cell_size=16,
            max_cell_size=64,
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
        self.game_map.bind(on_touch_down=self._on_touch_down, on_touch_up=self._on_touch_up)

        self._restart()
        return root

    def _restart(self) -> None:
        if self._tick_event:
            self._tick_event.cancel()
        self.core.reset()
        self.status_lbl.text = 'Lines: 0'
        self._sync_board()
        self._tick_event = Clock.schedule_interval(self._on_tick, 0.45)

    def _on_tick(self, _dt: float) -> None:
        event = self.core.step()
        self._handle_event(event)

    def _handle_event(self, event: str) -> None:
        self._sync_board()
        if event == 'clear':
            self._spawn_boom(self.core.pivot_r, self.core.pivot_c)
            self.status_lbl.text = f'Lines: {self.core.lines}'
        elif event == 'over':
            if self._tick_event:
                self._tick_event.cancel()
            self._spawn_boom(1, self.core.cols // 2)
            self.status_lbl.text = f'GAME OVER | Score: {self.core.score}'

    def _spawn_boom(self, row: int, col: int) -> None:
        if self._boom:
            self._boom.stop()
            self._boom.seek(0)
            self._boom.play()

        boom = TileGameObject(
            entity_id=f'boom_{row}_{col}_{self.core.score}',
            kind='explosion',
            entity_type='effect',
            layer='vfx',
            is_effect=True,
            auto_remove=True,
            row=float(row),
            col=float(col),
            scale=1.8,
            assets='explosion',
        )
        self.adapter.tile_map.add_object(boom)
        self.adapter.notify_data_changed()

    def _sync_board(self) -> None:
        active = set(self.core.piece_cells)
        for r in range(self.core.rows):
            row_data = self.core.grid[r]
            for c in range(self.core.cols):
                val = self.core.piece_id if (r, c) in active else row_data[c]
                self.adapter.set_cell('board', r, c, val)

        self.score_display.display_text = f'{self.core.score:04d}'
        self.adapter.notify_data_changed()

    def _on_key_down(self, _window, key: int, scancode: int, *_args) -> bool:
        if self.core.game_over:
            return False
        # Разрешаем повтор только для движения влево/вправо/вниз, но блокируем для вращения и сброса
        if key in self._held_keys and key in (273, 32) or scancode in (26,):
            return True
        self._held_keys.add(key)

        if key == 276 or scancode == 4:      # Left / A
            if self.core.move(0, -1):
                self._sync_board()
        elif key == 275 or scancode == 7:    # Right / D
            if self.core.move(0, 1):
                self._sync_board()
        elif key == 274 or scancode == 22:   # Down / S (ускорение вниз)
            self._handle_event(self.core.step())
        elif key == 273 or scancode == 26:   # Up / W (поворот)
            if self.core.rotate():
                self._sync_board()
        elif key == 32:                      # Space (мгновенный сброс)
            self._handle_event(self.core.hard_drop())
        else:
            return False
        return True

    def _on_key_up(self, _window, key: int, *_args) -> bool:
        self._held_keys.discard(key)
        return False

    def _on_touch_down(self, widget, touch) -> bool:
        if widget.collide_point(*touch.pos):
            self._touch_start = touch.pos
        return False

    def _on_touch_up(self, _widget, touch) -> bool:
        if not self._touch_start or self.core.game_over:
            return False
        dx = touch.x - self._touch_start[0]
        dy = touch.y - self._touch_start[1]
        self._touch_start = None

        # Короткий тап по стакану — поворот фигуры
        if max(abs(dx), abs(dy)) < dp(16):
            if self.core.rotate():
                self._sync_board()
            return True

        if abs(dx) > abs(dy):
            if self.core.move(0, 1 if dx > 0 else -1):
                self._sync_board()
        elif dy < 0:
            self._handle_event(self.core.hard_drop())
        return True


if __name__ == '__main__':
    TetrisApp().run()
