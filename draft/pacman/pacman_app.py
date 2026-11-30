from __future__ import annotations

from kivy.config import Config
Config.set('input', 'mouse', 'mouse,disable_multitouch')

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp

from asset_kit.asset_manager import AssetManager
from game_engine.worlds import TileGameObject
from draft.pacman.model.pacman_core import PacmanCore
from ui import StyledBoxLayout, StyledLabel, Theme, UI
from ui.game.tilemap.old.styled_game_map import StyledGameMap
from ui.game.tilemap.old.tile_map_adapter import TileMapAdapter
from ui.widgets.styled_timer import StyledSegmentDisplay
from ui.widgets.styled_tool_bar import StyledToolBar


ICON_EMPTY = 0
ICON_DOT = 1
ICON_ENERGIZER = 2


class PacmanApp(App):
    def build(self):
        mgr = AssetManager.default()
        mgr.load_lang('ui')
        try:
            mgr.load_bundle('explosion')
        except FileNotFoundError:
            pass
        self._boom = mgr.load_sound('explosion')

        UI.apply_theme(Theme(seed='#FBC02D', mode='dark'))

        self.core = PacmanCore()
        self._tick_event = None
        self._touch_start: tuple[float, float] | None = None
        self.pacman_obj: TileGameObject | None = None
        self.ghost_objs: list[TileGameObject] = []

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

        # Табло: Очки | Жизни и статус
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
            text='Lives: 3',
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
            colors={
                0: (0.06, 0.07, 0.11, 1.0),
                1: (0.12, 0.24, 0.68, 1.0),
            },
        )
        self.adapter.add_layer(
            'icons',
            default=ICON_EMPTY,
            textures={
                ICON_DOT:       ('mdi:circle-small',      (0.95, 0.85, 0.65, 1.0)),
                ICON_ENERGIZER: ('mdi:star-four-points', (1.00, 0.90, 0.35, 1.0)),
            },
        )
        self.adapter.add_layer(
            'vfx',
            kind='object',
            z_index=10,
            auto_clean=True,
        )

        # Стены лабиринта
        for r in range(self.core.rows):
            for c in range(self.core.cols):
                is_wall = 1 if (r, c) in self.core.walls else 0
                self.adapter.set_cell('board', r, c, is_wall)

        self.game_map = StyledGameMap(
            adapter=self.adapter,
            cell_size=36,
            min_cell_size=18,
            max_cell_size=72,
            auto_tick=True,
            scale_on_resize=True,
            size_x='fill',
            size_y='fill',
        )
        if hasattr(self.game_map, 'do_scroll_x'):
            self.game_map.do_scroll_x = False
            self.game_map.do_scroll_y = False

        self.map_holder.add_widget(self.game_map)

        Window.bind(on_key_down=self._on_key_down)
        self.game_map.bind(on_touch_down=self._on_touch_down, on_touch_move=self._on_touch_move)

        self._restart()
        return root

    def _spawn_actors(self) -> None:
        """Создаёт Пэкмана и привидений как TileGameObject с поворотом и плавным движением."""
        tmap = self.adapter.tile_map
        tmap.clear_objects()
        self.ghost_objs.clear()

        pr, pc = self.core.player
        self.pacman_obj = TileGameObject(
            entity_id='pacman',
            kind='pacman',
            row=float(pr),
            col=float(pc),
            scale=0.88,
            speed=5.5,
            facing_mode='flip_tilt',
            tint_color=(1.00, 0.88, 0.10, 1.0),
            assets={'default': 'mdi:pac-man'},
        )
        tmap.add_object(self.pacman_obj)

        for idx, ghost in enumerate(self.core.ghosts):
            g_obj = TileGameObject(
                entity_id=f'ghost_{idx}',
                kind='ghost',
                row=float(ghost.row),
                col=float(ghost.col),
                scale=0.85,
                speed=5.2,
                facing_mode='flip_tilt',
                tint_color=ghost.color,
                assets={'default': 'mdi:ghost'},
            )
            tmap.add_object(g_obj)
            self.ghost_objs.append(g_obj)

    def _restart(self) -> None:
        if self._tick_event:
            self._tick_event.cancel()
        self.core.reset()
        self._spawn_actors()
        self._sync_board(instant=True)
        self._tick_event = Clock.schedule_interval(self._on_tick, 0.20)

    def _on_tick(self, _dt: float) -> None:
        prev_player = self.core.player
        event = self.core.step()

        if event in ('hit', 'over'):
            self._spawn_boom(*prev_player)
            self._sync_board(instant=True)
        else:
            self._sync_board(instant=(event == 'eat_ghost'))

        if event == 'over':
            if self._tick_event:
                self._tick_event.cancel()
            self.status_lbl.text = f'GAME OVER | Score: {self.core.score}'
        elif event == 'win':
            if self._tick_event:
                self._tick_event.cancel()
            self.status_lbl.text = f'YOU WIN! | Score: {self.core.score}'
        else:
            scared_tag = f' | POWER: {self.core.fright_ticks}' if self.core.fright_ticks > 0 else ''
            self.status_lbl.text = f'Lives: {self.core.lives}{scared_tag}'

    def _spawn_boom(self, row: int, col: int) -> None:
        if self._boom:
            self._boom.stop()
            self._boom.seek(0)
            self._boom.play()

        boom = TileGameObject(
            entity_id=f'boom_{row}_{col}_{self.core.lives}',
            kind='explosion',
            entity_type='effect',
            layer='vfx',
            is_effect=True,
            auto_remove=True,
            row=float(row),
            col=float(col),
            scale=1.6,
            assets='explosion',
        )
        self.adapter.tile_map.add_object(boom)
        self.adapter.notify_data_changed()

    def _sync_board(self, instant: bool = False) -> None:
        for r in range(self.core.rows):
            for c in range(self.core.cols):
                self.adapter.set_cell('icons', r, c, ICON_EMPTY)

        for dr, dc in self.core.dots:
            self.adapter.set_cell('icons', dr, dc, ICON_DOT)

        for er, ec in self.core.energizers:
            self.adapter.set_cell('icons', er, ec, ICON_ENERGIZER)

        if self.pacman_obj:
            pr, pc = self.core.player
            if instant or abs(self.pacman_obj.col - pc) > 1.5 or abs(self.pacman_obj.row - pr) > 1.5:
                if hasattr(self.pacman_obj, 'stop_moving'):
                    self.pacman_obj.stop_moving()
                self.pacman_obj.row = float(pr)
                self.pacman_obj.col = float(pc)
            elif self.pacman_obj.cell != (pr, pc):
                self.pacman_obj.move_along([(pr, pc)])

        scared = self.core.fright_ticks > 0
        for ghost, g_obj in zip(self.core.ghosts, self.ghost_objs):
            g_obj.tint_color = (0.30, 0.45, 1.00, 1.0) if scared else ghost.color
            gr, gc = ghost.row, ghost.col
            if instant or abs(g_obj.col - gc) > 1.5 or abs(g_obj.row - gr) > 1.5:
                if hasattr(g_obj, 'stop_moving'):
                    g_obj.stop_moving()
                g_obj.row = float(gr)
                g_obj.col = float(gc)
            elif g_obj.cell != (gr, gc):
                g_obj.move_along([(gr, gc)])

        self.score_display.display_text = f'{self.core.score:04d}'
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
    PacmanApp().run()
