"""
Demo 2: Multi-layer strategy map backed by `TileMap`, `GameObject`, `ColorTileView`,
`StyledToolBar`, and `TileMapAdapter`.
"""
from __future__ import annotations

from kivy.config import Config
Config.set('input', 'mouse', 'mouse,disable_multitouch')

import random

from kivy.app import App
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.widget import Widget

from game_kit.worlds.tile.pathfinding import (
    AStarPathfinder,
    BFSPathfinder,
    DijkstraPathfinder,
    GreedyPathfinder,
    GridPathfinderA,
)
from game_core.world import GameObject, TileMap
from ui_kit import UI, Theme, StyledBoxLayout, StyledLabel, StyledSlider
from ui_kit.assets.asset_manager import UIAssetManager
from ui_kit.game.tilemap.old.styled_game_map import StyledGameMap
from ui_kit.game.tilemap.old.tile_map_adapter import TileMapAdapter
from ui_kit.game.ui_sprite import StyledSprite
from ui_kit.widgets.styled_tool_bar import StyledToolBar


class ColorTileView(Widget):
    """Лёгкий тайл с прямой заливкой цветом без текстур."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas:
            self._base_color = Color(0.06, 0.08, 0.10, 1.0)
            self._base_rect = Rectangle(pos=self.pos, size=self.size)
            self._overlay_color = Color(0.0, 0.0, 0.0, 0.0)
            self._overlay_rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync_geom, size=self._sync_geom)

    def _sync_geom(self, *a) -> None:
        self._base_rect.pos = self.pos
        self._base_rect.size = self.size
        self._overlay_rect.pos = self.pos
        self._overlay_rect.size = self.size

    def set_colors(
        self,
        base_rgba: tuple[float, float, float, float],
        overlay_rgba: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
    ) -> None:
        self._base_color.rgba = base_rgba
        self._overlay_color.rgba = overlay_rgba


class DemoFogStrategyAdapter(TileMapAdapter):
    """Адаптер карты на чистых цветах без текстур."""

    _COLORS: dict[str, tuple[float, float, float, float]] = {
        'unexplored': (0.06, 0.08, 0.10, 1.0),
        'grass':      (0.78, 0.91, 0.76, 1.0),
        'road':       (0.86, 0.82, 0.72, 1.0),
        'swamp':      (0.62, 0.74, 0.56, 1.0),
        'wall':       (0.34, 0.38, 0.42, 1.0),
    }

    _OVERLAYS: dict[str, tuple[float, float, float, float]] = {
        'path':    (0.10, 0.42, 0.85, 0.55),
        'visited': (0.45, 0.35, 0.75, 0.35),
    }

    def __init__(self, rows: int = 25, cols: int = 45, vision_radius: int = 5):
        self.vision_radius = int(vision_radius)
        tmap = self._build_map(rows, cols)
        super().__init__(tile_map=tmap, active_team='player', fog_enabled=True)

    @staticmethod
    def _build_map(rows: int, cols: int) -> TileMap:
        tmap = TileMap(rows=rows, cols=cols, use_numpy=True)
        tmap.add_layer(
            'terrain',
            default='grass',
            move_costs={'grass': 1.0, 'road': 0.5, 'swamp': 2.8},
        )
        tmap.add_layer('walls', default=0, blocks_move=True, blocks_vision=True)
        tmap.add_layer('highlights', default=None)

        for r in range(rows):
            for c in range(cols):
                if abs(r - c // 2) <= 1 and 2 <= c <= cols - 3:
                    tmap.set_cell('terrain', r, c, 'road')
                elif (r * 7 + c * 13) % 19 == 0:
                    tmap.set_cell('terrain', r, c, 'swamp')
                elif random.random() < 0.15:
                    tmap.set_cell('walls', r, c, 1)

        tmap.set_cell('walls', 2, 2, 0)
        tmap.set_cell('walls', rows - 3, cols - 3, 0)
        return tmap

    def regenerate(self) -> None:
        self.tile_map = self._build_map(self._rows, self._cols)

    def show_route(
        self,
        path: list[tuple[int, int]],
        visited: list[tuple[int, int]] | None = None,
    ) -> None:
        desired: dict[tuple[int, int], str] = {}
        if visited:
            for coord in visited:
                desired[coord] = 'visited'
        for coord in path:
            desired[coord] = 'path'

        changed: set[tuple[int, int]] = set()
        for r in range(self._rows):
            for c in range(self._cols):
                new_val = desired.get((r, c))
                if self._tile_map.set_cell('highlights', r, c, new_val):
                    changed.add((r, c))

        if changed:
            self.notify_cells_changed(changed)

    def toggle_wall(self, row: int, col: int, blocked_cells: set[tuple[int, int]]) -> bool:
        if (row, col) in blocked_cells:
            return False
        if self.fog_enabled and self.get_fog_state(row, col) == TileMap.FOG_UNEXPLORED:
            return False
        cur = self._tile_map.get_cell('walls', row, col)
        self.set_cell('walls', row, col, 0 if cur else 1)
        self._tile_map.tick(0.0)
        self.notify_data_changed()
        return True

    def get_cell_type(self, row: int, col: int) -> str:
        return 'tile'

    def create_cell(self, cell_type: str) -> ColorTileView:
        return ColorTileView()

    def bind_cell(self, view: ColorTileView, row: int, col: int, cell_size: float) -> None:
        fog_state = self.get_fog_state(row, col)
        if fog_state == TileMap.FOG_UNEXPLORED:
            view.set_colors(self._COLORS['unexplored'])
            return

        if self._tile_map.get_cell('walls', row, col):
            base = self._COLORS['wall']
        else:
            terrain = str(self._tile_map.get_cell('terrain', row, col))
            base = self._COLORS.get(terrain, self._COLORS['grass'])

        if fog_state == TileMap.FOG_EXPLORED:
            br, bg, bb, _ = base
            base = (br * 0.45, bg * 0.45, bb * 0.52, 1.0)

        hl = self._tile_map.get_cell('highlights', row, col)
        overlay = self._OVERLAYS.get(hl, (0.0, 0.0, 0.0, 0.0))
        view.set_colors(base, overlay)

    def create_object_view(self, pool_key: str) -> StyledSprite:
        sprite = StyledSprite(track_hover=False)
        if pool_key == 'enemy_scout':
            sprite.tint_color = (1.0, 0.45, 0.45, 1.0)
        return sprite


class StrategyMapDemoApp(App):
    _ALGO_NAMES: tuple[str, ...] = ('A*', 'Dijkstra', 'BFS', 'Greedy')

    def build(self):
        UI.apply_theme(Theme(seed='#2E7D32', mode='light'))

        if UIAssetManager.shared is None:
            UIAssetManager.shared = UIAssetManager()
        mgr = UIAssetManager.shared
        for bundle_name in ('duck_sheet', 'duck'):
            try:
                mgr.load_bundle(bundle_name)
            except FileNotFoundError as e:
                print(f'[WARN] {e}')

        self._last_hero_cell = (2, 2)
        self._current_goal: tuple[int, int] | None = None
        self._allow_unexplored = True
        self._diagonal = True
        self._show_visited = False
        self._algo_idx = 0
        self._base_speed = 6.0

        root = StyledBoxLayout(
            orientation='vertical',
            style='',
            padding='10dp',
            spacing='6dp',
        )

        # --- Строка 1: статус и легенда ---
        info_row = StyledBoxLayout(
            orientation='horizontal',
            align_items='center',
            style='',
            spacing='12dp',
            size_hint=(1, None),
            auto_size_y=True,
        )
        self.status_lbl = StyledLabel(
            text='Tap cell: Move / Scout | Right-click: Toggle wall',
            color='on_surface',
            halign='left',
            size_hint=(0.55, None),
            auto_size_y=True,
        )
        info_row.add_widget(self.status_lbl)

        self.legend_lbl = StyledLabel(
            text='Green: Grass | Tan: Road (2x) | Olive: Swamp | Dark: Wall',
            color='on_primary_container',
            halign='right',
            size_hint=(0.45, None),
            auto_size_y=True,
        )
        info_row.add_widget(self.legend_lbl)
        root.add_widget(info_row)

        # --- Тулбар 1: режимы карты и поиска пути ---
        bar_1 = StyledToolBar(height=dp(44), tool_action=self._on_tool_action)
        self.team_btn = bar_1.add_tool('Team: Player', tool_id='team', style='tonal-button')
        self.algo_btn = bar_1.add_tool('Algo: A*', tool_id='algo', style='tonal-button')
        self.dir_btn = bar_1.add_tool('8-Dir', tool_id='dir', style='tonal-button')
        self.scout_btn = bar_1.add_tool('Scout: ON', tool_id='scout', style='tonal-button')
        self.fog_btn = bar_1.add_tool('Fog: ON', tool_id='fog', style='tonal-button')
        root.add_widget(bar_1)

        # --- Тулбар 2: сетка, проверенные клетки, камера, новая карта и скорость ---
        bar_2 = StyledToolBar(height=dp(44), tool_action=self._on_tool_action)
        self.grid_btn = bar_2.add_tool('Grid: ON', tool_id='grid', style='outlined-button')
        self.visited_btn = bar_2.add_tool('Checked: OFF', tool_id='visited', style='outlined-button')
        bar_2.add_tool('Find Unit', tool_id='find', style='outlined-button')
        bar_2.add_tool('New Map', tool_id='new_map', style='tonal-button')

        self.speed_lbl = StyledLabel(
            text='Speed: 6.0',
            color='on_surface',
            size_hint=(None, 1),
            width=dp(76),
        )
        bar_2.add_widget(self.speed_lbl)

        self.speed_slider = StyledSlider(
            min_value=1.0,
            max_value=15.0,
            value=self._base_speed,
            step=0.5,
            size_hint=(None, None),
            width=dp(130),
            height=dp(34),
            pos_hint={'center_y': 0.5},
        )
        self.speed_slider.bind(value=self._on_speed_changed)
        bar_2.add_widget(self.speed_slider)
        root.add_widget(bar_2)

        # --- Карта 25x45 ---
        self.adapter = DemoFogStrategyAdapter(rows=25, cols=45, vision_radius=5)
        self.game_map = StyledGameMap(
            adapter=self.adapter,
            cell_size=dp(44),
            min_cell_size=dp(20),
            max_cell_size=dp(96),
            spacing=dp(1),
            background_color=(0.06, 0.08, 0.10, 1.0),
            cell_tap=self._on_cell_tap,
            cell_long_press=self._on_toggle_wall,
            cell_right_click=self._on_toggle_wall,
            size_hint=(1, 1),
        )
        root.add_widget(self.game_map)

        # --- Спавн героя (player) и вражеского разведчика (enemy) ---
        self._spawn_units()
        self.adapter.tick(0.0)

        Clock.schedule_interval(self._game_loop, 1.0 / 60.0)
        return root

    def _spawn_units(self) -> None:
        tmap = self.adapter.tile_map
        for eid in list(tmap.objects.keys()):
            tmap.remove_object(eid)

        self.hero = GameObject(
            entity_id='hero',
            kind='player_duck',
            team='player',
            row=2.0,
            col=2.0,
            scale=0.88,
            speed=self._base_speed,
            facing_mode='flip_tilt',
            use_terrain_cost=True,
            vision_radius=self.adapter.vision_radius,
            media={'fly': 'duck'},
            initial_state='fly',
        )
        tmap.add_object(self.hero)

        er, ec = tmap.rows - 3, tmap.cols - 3
        self.enemy = GameObject(
            entity_id='enemy_1',
            kind='enemy_scout',
            team='enemy',
            row=float(er),
            col=float(ec),
            scale=0.88,
            speed=3.5,
            facing_mode='flip_tilt',
            use_terrain_cost=True,
            vision_radius=4,
            tint_color=(1.0, 0.45, 0.45, 1.0),
            media={'fly': 'fly_slow'},
            initial_state='fly',
        )
        tmap.add_object(self.enemy)
        self._send_enemy_patrol()



    def _send_enemy_patrol(self) -> None:
        tmap = self.adapter.tile_map
        finder = AStarPathfinder(diagonal=True, allow_corner_cutting=False)
        for _ in range(15):
            tr = random.randint(2, tmap.rows - 3)
            tc = random.randint(2, tmap.cols - 3)
            if tmap.is_passable(tr, tc):
                res = finder.find_path(tmap, self.enemy.cell, (tr, tc))
                if res.found and len(res.path) > 2:
                    self.enemy.move_along(res.path, on_arrive=lambda *a: self._send_enemy_patrol())
                    return

    def _build_pathfinder(self) -> GridPathfinderA:
        algo = self._ALGO_NAMES[self._algo_idx]
        kwargs = dict(
            diagonal=self._diagonal,
            allow_corner_cutting=False,
            allow_unexplored=self._allow_unexplored,
            fallback_nearest=self._allow_unexplored,
            track_visited=True,
        )
        if algo == 'Dijkstra':
            return DijkstraPathfinder(**kwargs)
        if algo == 'BFS':
            return BFSPathfinder(**kwargs)
        if algo == 'Greedy':
            return GreedyPathfinder(**kwargs)
        return AStarPathfinder(**kwargs)

    def _active_fog_grid(self):
        if not self.adapter.fog_enabled:
            return None
        return self.adapter.tile_map.fog_grid(team=self.adapter.active_team)

    def _game_loop(self, dt: float) -> None:
        self.game_map.update(dt)

        cur_cell = self.hero.cell
        if cur_cell != self._last_hero_cell:
            self._last_hero_cell = cur_cell
            r, c = cur_cell
            self.adapter.set_cell('highlights', r, c, None)

            if self.hero._path:
                remaining = {(round(pr), round(pc)) for pr, pc in self.hero._path}
                if any(self.adapter.tile_map.get_cell('walls', wr, wc) for wr, wc in remaining):
                    self._replan_if_needed(cur_cell)

    def _replan_if_needed(self, cur_cell: tuple[int, int]) -> None:
        if self._current_goal is None:
            return
        if cur_cell == self._current_goal:
            self._current_goal = None
            return

        finder = self._build_pathfinder()
        res = finder.find_path(
            self.adapter.tile_map,
            cur_cell,
            self._current_goal,
            fog=self._active_fog_grid(),
            min_step_cost=0.5,
        )
        if res.found:
            self.adapter.show_route(res.path, res.visited if self._show_visited else None)
            self.hero.move_along(res.path, on_arrive=self._on_hero_arrived)
        else:
            cr, cc = cur_cell
            self._current_goal = None
            self.adapter.show_route([])
            self.hero.move_along([])
            self.status_lbl.text = f'Stopped at nearest free cell ({cr}, {cc})!'

    # ------------------------------------------------------------------ #
    #  Map & Toolbar Handlers
    # ------------------------------------------------------------------ #

    def _on_tool_action(self, tool_id: str) -> None:
        actions = {
            'team': self._on_toggle_team,
            'algo': self._on_cycle_algo,
            'dir': self._on_toggle_diagonal,
            'scout': self._on_toggle_scout,
            'fog': self._on_toggle_fog,
            'grid': self._on_toggle_grid,
            'visited': self._on_toggle_visited,
            'find': self._on_find_active_unit,
            'new_map': self._on_new_map,
        }
        handler = actions.get(tool_id)
        if callable(handler):
            handler()

    def _on_cell_tap(self, _game_map, row: int, col: int) -> None:
        start = self.hero.cell
        if (row, col) == start:
            return

        finder = self._build_pathfinder()
        res = finder.find_path(
            self.adapter.tile_map,
            start,
            (row, col),
            fog=self._active_fog_grid(),
            min_step_cost=0.5,
        )
        if not res.found:
            self.status_lbl.text = f'No path to ({row}, {col})!'
            return

        self._current_goal = (row, col)
        self.adapter.show_route(res.path, res.visited if self._show_visited else None)
        self.hero.move_along(res.path, on_arrive=self._on_hero_arrived)
        algo = self._ALGO_NAMES[self._algo_idx]
        self.status_lbl.text = f'{algo}: {len(res.path)} steps, cost={res.cost:.1f}'

    def _on_hero_arrived(self, _hero: GameObject) -> None:
        self._current_goal = None
        self.adapter.show_route([])
        r, c = self.hero.cell
        self.status_lbl.text = f'Arrived at ({r}, {c})'

    def _on_toggle_wall(self, _game_map, row: int, col: int) -> None:
        blocked = {self.hero.cell, self.enemy.cell}
        if self.adapter.toggle_wall(row, col, blocked_cells=blocked):
            self._replan_if_needed(self.hero.cell)

    def _on_toggle_team(self) -> None:
        new_team = 'enemy' if self.adapter.active_team == 'player' else 'player'
        self.adapter.active_team = new_team
        self.team_btn.text = f'Team: {new_team.capitalize()}'
        unit = self.hero if new_team == 'player' else self.enemy
        self.game_map.scroll_to_cell(*unit.cell, center=True)
        self.status_lbl.text = f'Switched Fog of War perspective to team: {new_team!r}'

    def _on_cycle_algo(self) -> None:
        self._algo_idx = (self._algo_idx + 1) % len(self._ALGO_NAMES)
        self.algo_btn.text = f'Algo: {self._ALGO_NAMES[self._algo_idx]}'
        self._replan_if_needed(self.hero.cell)

    def _on_toggle_diagonal(self) -> None:
        self._diagonal = not self._diagonal
        self.dir_btn.text = '8-Dir' if self._diagonal else '4-Dir'
        self._replan_if_needed(self.hero.cell)

    def _on_toggle_scout(self) -> None:
        self._allow_unexplored = not self._allow_unexplored
        self.scout_btn.text = f'Scout: {"ON" if self._allow_unexplored else "OFF"}'
        self._replan_if_needed(self.hero.cell)

    def _on_toggle_fog(self) -> None:
        self.adapter.fog_enabled = not self.adapter.fog_enabled
        self.fog_btn.text = f'Fog: {"ON" if self.adapter.fog_enabled else "OFF"}'

    def _on_toggle_grid(self) -> None:
        has_grid = float(self.game_map.spacing) > 0
        self.game_map.spacing = 0 if has_grid else dp(1)
        self.grid_btn.text = f'Grid: {"OFF" if has_grid else "ON"}'

    def _on_toggle_visited(self) -> None:
        self._show_visited = not self._show_visited
        self.visited_btn.text = f'Checked: {"ON" if self._show_visited else "OFF"}'
        self._replan_if_needed(self.hero.cell)

    def _on_find_active_unit(self) -> None:
        unit = self.hero if self.adapter.active_team == 'player' else self.enemy
        self.game_map.scroll_to_cell(*unit.cell, center=True)

    def _on_new_map(self) -> None:
        self._current_goal = None
        self._last_hero_cell = (2, 2)
        self.adapter.regenerate()
        self._spawn_units()
        self.adapter.tick(0.0)
        self.adapter.notify_data_changed()
        self.game_map.scroll_to_cell(2, 2, center=True)
        self.status_lbl.text = 'Generated new map'

    def _on_speed_changed(self, _slider, val: float) -> None:
        self._base_speed = float(val)
        self.hero.speed = self._base_speed
        self.speed_lbl.text = f'Speed: {self._base_speed:.1f}'


if __name__ == '__main__':
    StrategyMapDemoApp().run()
