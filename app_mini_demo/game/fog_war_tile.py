from __future__ import annotations

from kivy.config import Config
Config.set('input', 'mouse', 'mouse,disable_multitouch')

import random

from kivy.app import App
from kivy.metrics import dp

from asset_kit.asset_manager import AssetManager
from game_engine.worlds.tile.pathfinding.algorithms import (
    AStarPathfinder,
    BFSPathfinder,
    DijkstraPathfinder,
    GreedyPathfinder,
)
from game_engine.worlds.tile.pathfinding.world_adapter import WorldPathfinder
from game_engine.worlds.tile.tile_map import TileMap
from game_engine.worlds.tile.tile_object import TileGameObject
from game_engine.worlds.tile.tile_world import TileWorld
from ui import StyledBoxLayout, StyledLabel, StyledSlider, Theme, UI
from ui.game.tilemap.tilemap_view import TileMapView
from ui.widgets.styled_tool_bar import StyledToolBar
from kivy.clock import Clock

TILE_EMPTY   = 0
TILE_GRASS   = 1
TILE_ROAD    = 2
TILE_SWAMP   = 3
TILE_WALL    = 1
TILE_VISITED = 1


class StrategyMapDemoApp(App):
    _ALGO_NAMES: tuple[str, ...] = ('astar', 'dijkstra', 'bfs', 'greedy')

    # ------------------------------------------------------------------ #
    #  Build
    # ------------------------------------------------------------------ #

    def build(self):
        print('[BUILD] start', flush=True)
        UI.apply_theme(Theme(seed='#2E7D32', mode='light'))
        print('[BUILD] theme ok', flush=True)

        mgr = AssetManager.default()
        for bundle_name in ('duck_sheet', 'duck'):
            try:
                mgr.load_bundle(bundle_name)
            except FileNotFoundError as e:
                print(f'[WARN] {e}')
        print('[BUILD] assets ok', flush=True)

        self._algo_idx: int = 0
        self._diagonal: bool = True
        self._allow_unexplored: bool = True
        self._show_visited: bool = False
        self._squad_sync_speed: bool = False
        self._base_speed: float = 6.0
        self._active_team_id: int = 1

        root = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='fill',
            padding=10,
            spacing=6,
        )

        # --- Status row ---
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

        # --- Toolbar 1 ---
        bar_1 = StyledToolBar(height=dp(44), tool_action=self._on_tool_action)
        self.team_btn = bar_1.add_tool('Team: Player', tool_id='team', style='tonal-button')
        self.algo_btn = bar_1.add_tool('Algo: ASTAR', tool_id='algo', style='tonal-button')
        self.dir_btn = bar_1.add_tool('8-Dir', tool_id='dir', style='tonal-button')
        self.scout_btn = bar_1.add_tool('Scout: ON', tool_id='scout', style='tonal-button')
        self.fog_btn = bar_1.add_tool('Fog: ON', tool_id='fog', style='tonal-button')
        self.squad_btn = bar_1.add_tool('Squad: Indiv', tool_id='squad_speed', style='tonal-button')
        root.add_widget(bar_1)

        # --- Toolbar 2 ---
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
        print('[BUILD] toolbars ok', flush=True)

        # --- Map model ---
        self.tmap = TileMap(rows=25, cols=45, fog_enabled=True, hazards_enabled=False)
        self.tmap.add_visual_layer(
            'terrain',
            z_index=0,
            default=TILE_GRASS,
            move_costs={
                TILE_GRASS: 1.0,
                TILE_ROAD:  0.5,
                TILE_SWAMP: 2.8,
            },
        )
        self.tmap.add_visual_layer(
            'walls',
            z_index=1,
            default=TILE_EMPTY,
            blocks_move=True,
            blocks_vision=True,
        )
        self.tmap.add_visual_layer(
            'visited_debug',
            z_index=2,
            default=TILE_EMPTY,
        )
        print('[BUILD] tmap ok', flush=True)

        # --- World ---
        self.world = TileWorld(self.tmap, team_count=2)
        self.world.pathfinder = WorldPathfinder(
            self.tmap,
            self.world.entities,
            self._build_solver(),
        )
        print('[BUILD] world ok', flush=True)

        self._populate_map()
        print('[BUILD] populate ok', flush=True)

        # --- Map view ---
        self.game_map = TileMapView(
            world=self.world,
            cell_size=44,
            spacing=0,
            show_grid=True,
            grid_color=(0.0, 0.0, 0.0, 0.25),
            min_zoom=0.45,
            max_zoom=2.5,
            background_color=(0.06, 0.08, 0.10, 1.0),
            selection_mode='box',
            box_select_button='left',
            auto_tick=True,
            viewer_team=self._active_team_id,
            cell_tap=self._on_cell_tap,
            cell_right_click=self._on_toggle_wall,
            box_selected=self._on_box_select,
            size_x='fill',
            size_y='fill',
        )
        print('[BUILD] view ok', flush=True)

        self.game_map.set_layer_styles('terrain', {
            TILE_GRASS: (0.78, 0.91, 0.76, 1.0),
            TILE_ROAD:  (0.86, 0.82, 0.72, 1.0),
            TILE_SWAMP: (0.62, 0.74, 0.56, 1.0),
        })
        self.game_map.set_layer_styles('walls', {
            TILE_WALL: (0.34, 0.38, 0.42, 1.0),
        })
        self.game_map.set_layer_styles('visited_debug', {
            TILE_VISITED: (0.25, 0.65, 1.00, 0.28),
        })
        root.add_widget(self.game_map)
        print('[BUILD] styles ok', flush=True)

        self._spawn_units()
        self.world.update(0.016)
        if hasattr(self.world, '_update_team_fog'):
            self.world._update_team_fog()

        self.world.selection.select_one(self.hero.entity_id)
        self.game_map.request_redraw()
        Clock.schedule_once(
            lambda _dt: self.game_map.center_on(self.hero.row + 0.5, self.hero.col + 0.5),
            0,
        )
        print('[BUILD] done', flush=True)
        return root

    # ------------------------------------------------------------------ #
    #  Pathfinding & Map Generation
    # ------------------------------------------------------------------ #

    def _build_solver(self):
        algo = self._ALGO_NAMES[self._algo_idx]
        kwargs = dict(
            diagonal=self._diagonal,
            allow_unexplored=self._allow_unexplored,
            track_visited=self._show_visited,
        )
        if algo == 'dijkstra':
            return DijkstraPathfinder(**kwargs)
        if algo == 'bfs':
            return BFSPathfinder(**kwargs)
        if algo == 'greedy':
            return GreedyPathfinder(**kwargs)
        return AStarPathfinder(**kwargs)

    def _refresh_solver(self) -> None:
        if self.world.pathfinder is not None:
            self.world.pathfinder.solver = self._build_solver()
        if not self._show_visited:
            self.tmap.clear_layer('visited_debug')
            self.game_map.request_redraw()

    def _populate_map(self) -> None:
        rows, cols = self.tmap.rows, self.tmap.cols
        self.tmap.clear_layer('visited_debug')

        for r in range(rows):
            for c in range(cols):
                self.tmap.set_tile('walls', r, c, TILE_EMPTY)
                if abs(r - c // 2) <= 1 and 2 <= c <= cols - 3:
                    self.tmap.set_tile('terrain', r, c, TILE_ROAD)
                elif (r * 7 + c * 13) % 19 == 0:
                    self.tmap.set_tile('terrain', r, c, TILE_SWAMP)
                else:
                    self.tmap.set_tile('terrain', r, c, TILE_GRASS)
                    if random.random() < 0.14:
                        self.tmap.set_tile('walls', r, c, TILE_WALL)

        for sr, sc in ((2, 2), (2, 4), (rows - 3, cols - 3)):
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if self.tmap.in_bounds(sr + dr, sc + dc):
                        self.tmap.set_tile('walls', sr + dr, sc + dc, TILE_EMPTY)

    def _spawn_units(self) -> None:
        self.world.entities.clear()
        self.world.selection.clear()

        self.hero = TileGameObject(
            entity_id='hero', kind='player_duck', team='player', team_id=1,
            row=2.0, col=2.0, scale=0.88, speed=self._base_speed,
            facing_mode='flip_tilt', use_terrain_cost=True, vision_radius=7,
            selectable=True, group_selectable=True,
            assets={'fly': 'duck'}, initial_state='fly',
        )
        self.ally = TileGameObject(
            entity_id='ally_1', kind='player_duck', team='player', team_id=1,
            row=2.0, col=4.0, scale=0.82, speed=self._base_speed * 1.15,
            facing_mode='flip_tilt', use_terrain_cost=True, vision_radius=6,
            selectable=True, group_selectable=True, tint_color=(0.70, 0.90, 1.0, 1.0),
            assets={'fly': 'duck'}, initial_state='fly',
        )
        self.enemy = TileGameObject(
            entity_id='enemy_1', kind='enemy_scout', team='enemy', team_id=2,
            row=float(self.tmap.rows - 3), col=float(self.tmap.cols - 3),
            scale=0.88, speed=3.5,
            facing_mode='flip_tilt', use_terrain_cost=True, vision_radius=7,
            selectable=True, group_selectable=True, tint_color=(1.0, 0.45, 0.45, 1.0),
            assets={'fly': 'fly_slow'}, initial_state='fly',
        )
        self.world.spawn(self.hero)
        self.world.spawn(self.ally)
        self.world.spawn(self.enemy)
        self._send_enemy_patrol()

    def _send_enemy_patrol(self) -> None:
        for _ in range(15):
            tr = random.randint(2, self.tmap.rows - 3)
            tc = random.randint(2, self.tmap.cols - 3)
            if self.tmap.is_passable(tr, tc):
                fog = self.tmap.fog_layers.get(2) if self.tmap.fog_enabled else None
                res = self.world.query_path(
                    self.enemy.cell,
                    (tr, tc),
                    fog=fog,
                    ignore_entity_id=self.enemy.entity_id,
                )
                if res.found and len(res.path) > 2:
                    self.enemy.move_along(res.path, on_arrive=lambda *_: self._send_enemy_patrol())
                    return

    # ------------------------------------------------------------------ #
    #  Selection & Movement Helpers
    # ------------------------------------------------------------------ #

    def _selected_units(self) -> list[TileGameObject]:
        return [
            obj for eid in self.world.selection.selected_ids
            if (obj := self.world.entities.get(eid)) is not None
        ]

    def _on_box_select(self, _view, r0: float, c0: float, r1: float, c1: float) -> None:
        ids = self.world.select_in_world_rect(r0, c0, r1, c1, team_id=self._active_team_id)
        self.game_map.request_redraw()
        self.status_lbl.text = f'Squad selected: [{", ".join(ids)}]' if ids else 'Selection cleared'

    def _on_cell_tap(self, _view, row: int, col: int) -> None:
        if not self.tmap.in_bounds(row, col):
            return

        prev_selected = list(self.world.selection.selected_ids)
        clicked_id = self.world.select_at_point(row, col, team_id=self._active_team_id)
        if clicked_id is not None:
            self.game_map.request_redraw()
            self.status_lbl.text = f'Selected: [{clicked_id}]'
            return

        if not prev_selected:
            return

        self.world.selection.select_many(prev_selected)
        units = self._selected_units()
        if not units:
            return

        fog = self.tmap.fog_layers.get(self._active_team_id) if self.tmap.fog_enabled else None

        moved, all_visited = self.world.move_units_to(
            units,
            (row, col),
            fog=fog,
            sync_speed=self._squad_sync_speed,
            on_arrive=self._on_unit_arrived,
        )

        if self._show_visited:
            self.tmap.clear_layer('visited_debug')
            self.tmap.set_cells('visited_debug', all_visited, TILE_VISITED)

        self.status_lbl.text = (
            f'Move order → ({row}, {col}) for {moved} unit(s)'
            if moved else f'No path to ({row}, {col})'
        )
        self.game_map.request_redraw()

    def _on_unit_arrived(self, unit: TileGameObject) -> None:
        r, c = unit.cell
        self.status_lbl.text = f'{unit.entity_id} arrived at ({r}, {c})'

    def _on_toggle_wall(self, _view, row: int, col: int) -> None:
        if self.world.entities.at_cell(row, col):
            return
        if self.tmap.fog_enabled and self.tmap.get_fog(row, col, team=self._active_team_id) == TileMap.FOG_UNEXPLORED:
            return
        cur = self.tmap.get_tile('walls', row, col)
        self.tmap.set_tile('walls', row, col, TILE_EMPTY if cur else TILE_WALL)
        self.world._update_team_fog()
        self.game_map.request_redraw()

    # ------------------------------------------------------------------ #
    #  Toolbar Actions
    # ------------------------------------------------------------------ #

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
        self._active_team_id = 2 if self._active_team_id == 1 else 1
        label = 'Enemy' if self._active_team_id == 2 else 'Player'
        self.team_btn.text = f'Team: {label}'
        self.game_map.viewer_team = self._active_team_id

        unit = self.enemy if self._active_team_id == 2 else self.hero
        self.world.selection.select_one(unit.entity_id)
        self.game_map.center_on(unit.row + 0.5, unit.col + 0.5)
        self.game_map.request_redraw()

    def _on_cycle_algo(self) -> None:
        self._algo_idx = (self._algo_idx + 1) % len(self._ALGO_NAMES)
        algo = self._ALGO_NAMES[self._algo_idx]
        self.algo_btn.text = f'Algo: {algo.upper()}'
        self._refresh_solver()

    def _on_toggle_diagonal(self) -> None:
        self._diagonal = not self._diagonal
        self.dir_btn.text = '8-Dir' if self._diagonal else '4-Dir'
        self._refresh_solver()

    def _on_toggle_scout(self) -> None:
        self._allow_unexplored = not self._allow_unexplored
        self.scout_btn.text = f'Scout: {"ON" if self._allow_unexplored else "OFF"}'
        self._refresh_solver()

    def _on_toggle_fog(self) -> None:
        self.tmap.fog_enabled = not self.tmap.fog_enabled
        if self.tmap.fog_enabled:
            self.world._update_team_fog()
        self.fog_btn.text = f'Fog: {"ON" if self.tmap.fog_enabled else "OFF"}'
        self.game_map.request_redraw()

    def _on_toggle_squad_speed(self) -> None:
        self._squad_sync_speed = not self._squad_sync_speed
        self.squad_btn.text = f'Squad: {"Sync" if self._squad_sync_speed else "Indiv"}'

    def _on_toggle_grid(self) -> None:
        self.game_map.show_grid = not self.game_map.show_grid
        self.grid_btn.text = f'Grid: {"ON" if self.game_map.show_grid else "OFF"}'

    def _on_toggle_visited(self) -> None:
        self._show_visited = not self._show_visited
        self.visited_btn.text = f'Checked: {"ON" if self._show_visited else "OFF"}'
        self._refresh_solver()

    def _on_find_active_unit(self) -> None:
        units = self._selected_units()
        unit = units[0] if units else (self.enemy if self._active_team_id == 2 else self.hero)
        self.game_map.center_on(unit.row + 0.5, unit.col + 0.5)

    def _on_new_map(self) -> None:
        self._populate_map()
        self._spawn_units()
        self.world.update(0.016)
        if hasattr(self.world, '_update_team_fog'):
            self.world._update_team_fog()
        self.world.selection.select_one(self.hero.entity_id)
        self.game_map.center_on(self.hero.row + 0.5, self.hero.col + 0.5)
        self.game_map.request_redraw()
        self.status_lbl.text = 'Generated new map'

    def _on_speed_changed(self, _slider, val: float) -> None:
        self._base_speed = float(val)
        for u in (self._selected_units() or [self.hero]):
            u.speed = self._base_speed
        self.speed_lbl.text = f'Speed: {self._base_speed:.1f}'


if __name__ == '__main__':
    StrategyMapDemoApp().run()