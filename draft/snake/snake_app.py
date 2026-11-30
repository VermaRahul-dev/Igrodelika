from __future__ import annotations

import random
from collections import deque


from kivy.config import Config
Config.set('input', 'mouse', 'mouse,disable_multitouch')

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp

from asset_kit.asset_manager import AssetManager
from game_engine.worlds import TileGameObject

from ui import StyledBoxLayout, StyledLabel, Theme, UI
from ui.game.tilemap.old.styled_game_map import StyledGameMap
from ui.game.tilemap.old.tile_map_adapter import TileMapAdapter
from ui.widgets.styled_timer import StyledSegmentDisplay
from ui.widgets.styled_tool_bar import StyledToolBar

DIRECTIONS: dict[str, tuple[int, int]] = {
    'up':    (-1, 0),
    'down':  (1, 0),
    'left':  (0, -1),
    'right': (0, 1),
}

OPPOSITE_DIR: dict[str, str] = {
    'up': 'down',
    'down': 'up',
    'left': 'right',
    'right': 'left',
}


class SnakeCore:
    """Чистая модель логики Змейки."""

    def __init__(self, rows: int = 14, cols: int = 14) -> None:
        self.rows = rows
        self.cols = cols
        self.snake: deque[tuple[int, int]] = deque()
        self.direction: str = 'right'
        self._next_direction: str = 'right'
        self.food: tuple[int, int] | None = None
        self.score: int = 0
        self.game_over: bool = False
        self.reset()

    def reset(self) -> None:
        mid_r, mid_c = self.rows // 2, self.cols // 2
        self.snake = deque([
            (mid_r, mid_c),      # Голова
            (mid_r, mid_c - 1),  # Тело
            (mid_r, mid_c - 2),  # Хвост
        ])
        self.direction = 'right'
        self._next_direction = 'right'
        self.score = 0
        self.game_over = False
        self._spawn_food()

    def set_direction(self, new_dir: str) -> None:
        if new_dir in DIRECTIONS and OPPOSITE_DIR[new_dir] != self.direction:
            self._next_direction = new_dir

    def step(self) -> str:
        """Делает один тик движения. Возвращает 'move' | 'eat' | 'dead'."""
        if self.game_over:
            return 'dead'

        self.direction = self._next_direction
        dr, dc = DIRECTIONS[self.direction]
        head_r, head_c = self.snake[0]
        new_head = (head_r + dr, head_c + dc)

        if not (0 <= new_head[0] < self.rows and 0 <= new_head[1] < self.cols):
            self.game_over = True
            return 'dead'

        will_eat = (new_head == self.food)
        body_to_check = list(self.snake) if will_eat else list(self.snake)[:-1]
        if new_head in body_to_check:
            self.game_over = True
            return 'dead'

        self.snake.appendleft(new_head)

        if will_eat:
            self.score += 10
            self._spawn_food()
            return 'eat'

        self.snake.pop()
        return 'move'

    def _spawn_food(self) -> None:
        occupied = set(self.snake)
        free_cells = [
            (r, c)
            for r in range(self.rows)
            for c in range(self.cols)
            if (r, c) not in occupied
        ]
        self.food = random.choice(free_cells) if free_cells else None



ICON_EMPTY = 0
ICON_HEAD = 1
ICON_BODY = 2
ICON_FOOD = 3


class SnakeApp(App):
    def build(self):
        mgr = AssetManager.default()
        mgr.load_lang('ui')
        try:
            mgr.load_bundle('explosion')
        except FileNotFoundError:
            pass
        self._boom = mgr.load_sound('explosion')

        UI.apply_theme(Theme(seed='#2E7D32', mode='dark'))

        self.core = SnakeCore(rows=14, cols=14)
        self._tick_event = None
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

        # Табло счёта и статуса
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
            display_text='000',
            render_mode='led_red',
            size_x=dp(110),
            size_y=dp(48),
        )
        hud.add_widget(self.score_display)
        hud.add_widget(StyledBoxLayout(size_x='fill', size_y=1))

        self.status_lbl = StyledLabel(
            text='Arrows / WASD / Swipe',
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

        # Настройка тайлмапа
        self.adapter = TileMapAdapter.create(
            rows=self.core.rows,
            cols=self.core.cols,
            fog_enabled=False,
        )
        self.adapter.add_layer(
            'board',
            default=0,
            colors={
                0: (0.14, 0.18, 0.15, 1.0),
                1: (0.17, 0.22, 0.18, 1.0),
            },
        )
        self.adapter.add_layer(
            'icons',
            default=ICON_EMPTY,
            textures={
                ICON_HEAD: ('mdi:snake',      (0.30, 0.90, 0.40, 1.0)),
                ICON_BODY: ('mdi:circle',     (0.20, 0.72, 0.30, 1.0)),
                ICON_FOOD: ('mdi:food-apple', (0.95, 0.25, 0.25, 1.0)),
            },
        )
        self.adapter.add_layer(
            'vfx',
            kind='object',
            z_index=10,
            auto_clean=True,
        )

        for r in range(self.core.rows):
            for c in range(self.core.cols):
                self.adapter.set_cell('board', r, c, (r + c) % 2)

        self.game_map = StyledGameMap(adapter=self.adapter)
        if hasattr(self.game_map, 'do_scroll_x'):
            self.game_map.do_scroll_x = False
            self.game_map.do_scroll_y = False

        self.map_holder.add_widget(self.game_map)
        self.map_holder.bind(size=self._fit_map_to_holder)

        Window.bind(on_key_down=self._on_key_down)
        self.game_map.bind(on_touch_down=self._on_touch_down, on_touch_move=self._on_touch_move)

        self._restart()
        Clock.schedule_once(lambda _dt: self._fit_map_to_holder(), 0)
        return root

    def _fit_map_to_holder(self, *_args) -> None:
        w, h = self.map_holder.size
        if w <= 10 or h <= 10:
            return
        tile_size = min(w / self.core.cols, h / self.core.rows)
        if hasattr(self.game_map, 'tile_size'):
            self.game_map.tile_size = tile_size
        elif hasattr(self.game_map, 'fit_to_view'):
            self.game_map.fit_to_view()

    def _restart(self) -> None:
        if self._tick_event:
            self._tick_event.cancel()
        self.core.reset()
        self.status_lbl.text = 'Playing'
        self._sync_board()
        self._tick_event = Clock.schedule_interval(self._on_tick, 0.18)

    def _on_tick(self, dt: float) -> None:
        event = self.core.step()
        self._sync_board()

        if event == 'dead':
            if self._tick_event:
                self._tick_event.cancel()
            self._spawn_boom()
            self.status_lbl.text = f'Game Over! Score: {self.core.score}'

    def _spawn_boom(self) -> None:
        if self._boom:
            self._boom.stop()
            self._boom.seek(0)
            self._boom.play()

        head_r, head_c = self.core.snake[0]
        boom = TileGameObject(
            entity_id=f'boom_{head_r}_{head_c}',
            kind='explosion',
            entity_type='effect',
            layer='vfx',
            is_effect=True,
            auto_remove=True,
            row=float(head_r),
            col=float(head_c),
            scale=1.5,
            assets='explosion',
        )
        self.adapter.tile_map.add_object(boom)
        self.adapter.notify_data_changed()

    def _sync_board(self) -> None:
        for r in range(self.core.rows):
            for c in range(self.core.cols):
                self.adapter.set_cell('icons', r, c, ICON_EMPTY)

        if self.core.food:
            fr, fc = self.core.food
            self.adapter.set_cell('icons', fr, fc, ICON_FOOD)

        for idx, (sr, sc) in enumerate(self.core.snake):
            icon_id = ICON_HEAD if idx == 0 else ICON_BODY
            self.adapter.set_cell('icons', sr, sc, icon_id)

        self.score_display.display_text = f'{self.core.score:03d}'
        self.adapter.notify_data_changed()

    def _on_key_down(self, _window, key: int, *_args) -> bool:
        key_map = {
            273: 'up',    119: 'up',     # Up / W
            274: 'down',  115: 'down',   # Down / S
            276: 'left',  97:  'left',   # Left / A
            275: 'right', 100: 'right',  # Right / D
        }
        if key in key_map:
            self.core.set_direction(key_map[key])
            return True
        return False

    def _on_touch_down(self, widget, touch) -> bool:
        if widget.collide_point(*touch.pos):
            self._touch_start = touch.pos
        return False

    def _on_touch_move(self, _widget, touch) -> bool:
        if not self._touch_start:
            return False
        dx = touch.x - self._touch_start[0]
        dy = touch.y - self._touch_start[1]

        if max(abs(dx), abs(dy)) < dp(18):
            return False

        if abs(dx) > abs(dy):
            self.core.set_direction('right' if dx > 0 else 'left')
        else:
            self.core.set_direction('up' if dy > 0 else 'down')

        self._touch_start = touch.pos
        return True


if __name__ == '__main__':
    SnakeApp().run()
