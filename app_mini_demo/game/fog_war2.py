"""
Demo 2: Strategy map powered declaratively by `TileMapAdapter`, `GameObject`,
`StyledGameMap` (auto_tick + box selection + object/cell taps), and `StyledToolBar`.
"""
from __future__ import annotations

from kivy.config import Config
Config.set('input', 'mouse', 'mouse,disable_multitouch')

import random

from kivy.app import App
from kivy.metrics import dp

from game_kit.worlds import TileGameObject, TileMap
from ui_kit import Theme, UI, StyledBoxLayout, StyledLabel, StyledSlider
from asset_kit.manager.asset_manager import AssetManager
from ui_kit.game.tilemap.old.styled_game_map import StyledGameMap
from ui_kit.game.tilemap.old.tile_map_adapter import TileMapAdapter
from ui_kit.widgets.styled_tool_bar import StyledToolBar


class StrategyMapDemoApp(App):
    _ALGO_NAMES: tuple[str, ...] = ('astar', 'dijkstra', 'bfs', 'greedy')

    def build(self):
        UI.apply_theme(Theme(seed='#2E7D32', mode='light'))

        mgr = AssetManager.default()
        for bundle_name in ('duck_sheet', 'duck'):
            try:
                mgr.load_bundle(bundle_name)
            except FileNotFoundError as e:
                print(f'[WARN] {e}')

        for key in ('duck', 'fly_slow', 'fly_fast', 'flap_once', 'duck_1', 'duck_2', 'duck1', 'duck2'):
            clip = mgr.get_animation(key)
            try:
                tex = mgr.resolve_texture(key)
                tex_ok = tex is not None
            except Exception as e:
                tex_ok = f'ERR: {e}'
            print(f'[check] {key!r}: clip={"OK" if clip else clip} tex={"OK" if tex_ok else tex_ok}')
            
        self._algo_idx = 0
        self._base_speed = 6.0

        root = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='fill',
            padding=10,
            spacing=6,
        )

        # --- Строка статуса и легенды ---
        info_row = StyledBoxLayout(
            orientation='horizontal',
            align_items='center',
            style='',
            spacing=12,
            size_x='fill',
            size_y='auto',
        )
        self.status_lbl = StyledLabel(
            text='LMB drag: Box select | Mid-drag: Pan | LMB cell: Move | RMB cell: Wall',
            color='on_surface',
            halign='left',
            size_x='58%',
            size_y='auto',
        )
        info_row.add_widget(self.status_lbl)

        self.legend_lbl = StyledLabel(
            text='Green: Grass | Tan: Road (2x) | Olive: Swamp | Dark: Wall',
            color='on_primary_container',
            halign='right',
            size_x='42%',
            size_y='auto',
        )
        info_row.add_widget(self.legend_lbl)
        root.add_widget(info_row)

        # --- Тулбар 1 ---
        bar_1 = StyledToolBar(height=dp(44), tool_action=self._on_tool_action)
        self.team_btn = bar_1.add_tool('Team: Player', tool_id='team', style='tonal-button')
        self.algo_btn = bar_1.add_tool('Algo: ASTAR', tool_id='algo', style='tonal-button')
        self.dir_btn = bar_1.add_tool('8-Dir', tool_id='dir', style='tonal-button')
        self.scout_btn = bar_1.add_tool('Scout: ON', tool_id='scout', style='tonal-button')
        self.fog_btn = bar_1.add_tool('Fog: ON', tool_id='fog', style='tonal-button')
        self.squad_btn = bar_1.add_tool('Squad: Indiv', tool_id='squad_speed', style='tonal-button')
        root.add_widget(bar_1)

        # --- Тулбар 2 ---
        bar_2 = StyledToolBar(height=dp(44), tool_action=self._on_tool_action)
        self.grid_btn = bar_2.add_tool('Grid: ON', tool_id='grid', style='outlined-button')
        self.visited_btn = bar_2.add_tool('Checked: OFF', tool_id='visited', style='outlined-button')
        bar_2.add_tool('Find Unit', tool_id='find', style='outlined-button')
        bar_2.add_tool('New Map', tool_id='new_map', style='tonal-button')

        self.speed_lbl = StyledLabel(
            text='Speed: 6.0',
            color='on_surface',
            size_x=76,
            size_y='fill',
        )
        bar_2.add_widget(self.speed_lbl)

        self.speed_slider = StyledSlider(
            min_value=1.0,
            max_value=15.0,
            value=self._base_speed,
            step=0.5,
            size_x=130,
            size_y=34,
            pos_y='center',
        )
        self.speed_slider.bind(value=self._on_speed_changed)
        bar_2.add_widget(self.speed_slider)
        root.add_widget(bar_2)

        # --- Адаптер карты с поиском пути, отрядами и туманом войны "из коробки" ---
        self.adapter = TileMapAdapter.create(
            rows=25,
            cols=45,
            active_team='player',
            fog_enabled=True,
            path_algo=self._ALGO_NAMES[self._algo_idx],
            squad_speed_mode='individual',
        )
        self.adapter.add_layer(
            'terrain',
            default='grass',
            move_costs={'grass': 1.0, 'road': 0.5, 'swamp': 2.8},
            colors={
                'grass': (0.78, 0.91, 0.76, 1.0),
                'road':  (0.86, 0.82, 0.72, 1.0),
                'swamp': (0.62, 0.74, 0.56, 1.0),
            },
        )
        self.adapter.add_layer(
            'walls',
            default=0,
            blocks_move=True,
            blocks_vision=True,
            colors={1: (0.34, 0.38, 0.42, 1.0)},
        )
        self._populate_map()

        self.game_map = StyledGameMap(
            adapter=self.adapter,
            cell_size=44,
            min_cell_size=20,
            max_cell_size=96,
            spacing=1,
            background_color=(0.06, 0.08, 0.10, 1.0),
            selection_mode='multiple',
            box_select_button='left',
            auto_tick=True,
            scale_on_resize=True,
            object_tap=self._on_object_tap,
            box_select=self._on_box_select,
            cell_tap=self._on_cell_tap,
            cell_long_press=self._on_toggle_wall,
            cell_right_click=self._on_toggle_wall,
            size_x='fill',
            size_y='fill',
        )
        root.add_widget(self.game_map)

        self._spawn_units()
        self.adapter.tick(0.016)
        self.adapter.select_object(self.hero)
        return root


    def _populate_map(self) -> None:
        tmap = self.adapter.tile_map
        rows, cols = tmap.rows, tmap.cols
        for r in range(rows):
            for c in range(cols):
                tmap.set_cell('walls', r, c, 0)
                if abs(r - c // 2) <= 1 and 2 <= c <= cols - 3:
                    tmap.set_cell('terrain', r, c, 'road')
                elif (r * 7 + c * 13) % 19 == 0:
                    tmap.set_cell('terrain', r, c, 'swamp')
                else:
                    tmap.set_cell('terrain', r, c, 'grass')
                    if random.random() < 0.14:
                        tmap.set_cell('walls', r, c, 1)

        for sr, sc in ((2, 2), (2, 4), (rows - 3, cols - 3)):
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if 0 <= sr + dr < rows and 0 <= sc + dc < cols:
                        tmap.set_cell('walls', sr + dr, sc + dc, 0)

    def _spawn_units(self) -> None:
        tmap = self.adapter.tile_map
        tmap.clear_objects()

        self.hero = TileGameObject(
            entity_id='hero', kind='player_duck', team='player',
            row=2.0, col=2.0, scale=0.88, speed=self._base_speed,
            facing_mode='flip_tilt', use_terrain_cost=True, vision_radius=7,
            selectable=True, show_route=True,
            assets={'fly': 'duck'}, initial_state='fly',
        )
        self.ally = TileGameObject(
            entity_id='ally_1', kind='player_duck', team='player',
            row=2.0, col=4.0, scale=0.82, speed=self._base_speed * 1.15,
            facing_mode='flip_tilt', use_terrain_cost=True, vision_radius=6,
            selectable=True, show_route=True, tint_color=(0.70, 0.90, 1.0, 1.0),
            assets={'fly': 'duck'}, initial_state='fly',
        )
        self.enemy = TileGameObject(
            entity_id='enemy_1', kind='enemy_scout', team='enemy',
            row=float(tmap.rows - 3), col=float(tmap.cols - 3),
            scale=0.88, speed=3.5,
            facing_mode='flip_tilt', use_terrain_cost=True, vision_radius=7,
            selectable=True, show_route=True, tint_color=(1.0, 0.45, 0.45, 1.0),
            assets={'fly': 'fly_slow'}, initial_state='fly',
        )
        tmap.add_object(self.hero)
        tmap.add_object(self.ally)
        tmap.add_object(self.enemy)
        self._send_enemy_patrol()

    def _send_enemy_patrol(self) -> None:
        tmap = self.adapter.tile_map
        for _ in range(15):
            tr = random.randint(2, tmap.rows - 3)
            tc = random.randint(2, tmap.cols - 3)
            if tmap.is_passable(tr, tc):
                res = tmap.find_path(self.enemy.cell, (tr, tc))
                if res.found and len(res.path) > 2:
                    self.enemy.move_along(res.path, on_arrive=lambda *a: self._send_enemy_patrol())
                    return

    # ------------------------------------------------------------------ #
    #  Map & Toolbar Handlers
    # ------------------------------------------------------------------ #

    def _on_object_tap(self, _game_map, obj: TileGameObject) -> None:
        names = ', '.join(u.entity_id for u in self.adapter.selected_objects)
        self.status_lbl.text = f'Selected: [{names}]' if names else f'Tapped: {obj.entity_id}'

    def _on_box_select(self, _game_map, _objs: list[TileGameObject]) -> None:
        names = ', '.join(u.entity_id for u in self.adapter.selected_objects)
        self.status_lbl.text = f'Squad selected: [{names}]' if names else 'Selection cleared'

    def _on_cell_tap(self, _game_map, row: int, col: int) -> None:
        units = self.adapter.selected_objects
        if not units:
            self.status_lbl.text = 'Select a unit first!'
            return
        moved = self.adapter.move_selected_to((row, col), on_arrive=self._on_unit_arrived)
        if not moved:
            self.status_lbl.text = f'No path to ({row}, {col})!'
        else:
            self.status_lbl.text = f'Moving {len(units)} unit(s) -> ({row}, {col})'


    def _on_unit_arrived(self, unit: TileGameObject) -> None:
        r, c = unit.cell
        self.status_lbl.text = f'{unit.entity_id} arrived at ({r}, {c})'

    def _on_toggle_wall(self, _game_map, row: int, col: int) -> None:
        if self.adapter.objects_at(row, col, visible_only=False):
            return
        if self.adapter.fog_enabled and self.adapter.get_fog_state(row, col) == TileMap.FOG_UNEXPLORED:
            return
        cur = self.adapter.get_cell('walls', row, col)
        self.adapter.set_cell('walls', row, col, 0 if cur else 1, refresh_fog=True)

    def _on_tool_action(self, tool_id: str) -> None:
        handlers = {
            'team': self._on_toggle_team,
            'algo': self._on_cycle_algo,
            'dir': self._on_toggle_diagonal,
            'scout': self._on_toggle_scout,
            'fog': self._on_toggle_fog,
            'squad_speed': self._on_toggle_squad_speed,
            'grid': self._on_toggle_grid,
            'visited': self._on_toggle_visited,
            'find': self._on_find_active_unit,
            'new_map': self._on_new_map,
        }
        handler = handlers.get(tool_id)
        if callable(handler):
            handler()

    def _on_toggle_team(self) -> None:
        new_team = 'enemy' if self.adapter.active_team == 'player' else 'player'
        self.adapter.active_team = new_team
        self.team_btn.text = f'Team: {new_team.capitalize()}'
        unit = self.hero if new_team == 'player' else self.enemy
        self.adapter.select_object(unit)
        self.game_map.scroll_to_cell(*unit.cell, center=True)

    def _on_cycle_algo(self) -> None:
        self._algo_idx = (self._algo_idx + 1) % len(self._ALGO_NAMES)
        algo = self._ALGO_NAMES[self._algo_idx]
        self.adapter.path_algo = algo
        self.algo_btn.text = f'Algo: {algo.upper()}'

    def _on_toggle_diagonal(self) -> None:
        self.adapter.path_diagonal = not self.adapter.path_diagonal
        self.dir_btn.text = '8-Dir' if self.adapter.path_diagonal else '4-Dir'

    def _on_toggle_scout(self) -> None:
        self.adapter.allow_unexplored = not self.adapter.allow_unexplored
        self.scout_btn.text = f'Scout: {"ON" if self.adapter.allow_unexplored else "OFF"}'

    def _on_toggle_fog(self) -> None:
        self.adapter.fog_enabled = not self.adapter.fog_enabled
        self.fog_btn.text = f'Fog: {"ON" if self.adapter.fog_enabled else "OFF"}'

    def _on_toggle_squad_speed(self) -> None:
        is_sync = self.adapter.squad_speed_mode == 'slowest'
        self.adapter.squad_speed_mode = 'individual' if is_sync else 'slowest'
        self.squad_btn.text = f'Squad: {"Indiv" if is_sync else "Sync"}'

    def _on_toggle_grid(self) -> None:
        has_grid = float(self.game_map.spacing) > 0
        self.game_map.spacing = 0 if has_grid else dp(1)
        self.grid_btn.text = f'Grid: {"OFF" if has_grid else "ON"}'

    def _on_toggle_visited(self) -> None:
        self.adapter.show_visited = not self.adapter.show_visited
        self.visited_btn.text = f'Checked: {"ON" if self.adapter.show_visited else "OFF"}'

    def _on_find_active_unit(self) -> None:
        unit = self.adapter.selected_object or (self.hero if self.adapter.active_team == 'player' else self.enemy)
        self.game_map.scroll_to_cell(*unit.cell, center=True)

    def _on_new_map(self) -> None:
        self._populate_map()
        self._spawn_units()
        self.adapter.tick(0.016)
        self.adapter.notify_data_changed()
        self.adapter.select_object(self.hero)
        self.game_map.scroll_to_cell(2, 2, center=True)
        self.status_lbl.text = 'Generated new map'

    def _on_speed_changed(self, _slider, val: float) -> None:
        self._base_speed = float(val)
        for u in (self.adapter.selected_objects or [self.hero]):
            u.speed = self._base_speed
        self.speed_lbl.text = f'Speed: {self._base_speed:.1f}'


if __name__ == '__main__':
    StrategyMapDemoApp().run()
