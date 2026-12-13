from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any

from game_kit.protocols import WorldEvent
from game_kit.world import WorldCommand
from game_kit.worlds.tile.tile_object import TileGameObject
from game_kit.worlds.tile.tile_world import TileWorld
from app_games.sokoban.model.sokoban_core import (
    ICON_EMPTY,
    ICON_TARGET,
    TILE_FLOOR,
    TILE_TARGET_FLOOR,
    TILE_WALL,
    SokobanCore,
)

_MOVE_QUEUE_MAXLEN = 2

@dataclass(frozen=True, slots=True)
class MovePlayerCommand(WorldCommand):
    """Одиночный шаг (свайп, тап, короткое нажатие)."""
    dr: int = 0
    dc: int = 0

@dataclass(frozen=True, slots=True)
class SetHeldDirectionCommand(WorldCommand):
    """Удержание направления: active=False — отпустили, True — зажали."""
    dr: int = 0
    dc: int = 0
    active: bool = False

@dataclass(frozen=True, slots=True)
class UndoMoveCommand(WorldCommand):
    pass

@dataclass(frozen=True, slots=True)
class RestartLevelCommand(WorldCommand):
    pass

@dataclass(frozen=True, slots=True)
class SelectLevelCommand(WorldCommand):
    level_index: int = 0

@dataclass(frozen=True, slots=True)
class SokobanStateChangedEvent(WorldEvent):
    level_index: int = 0
    level_count: int = 1
    moves: int = 0
    pushes: int = 0
    boxes_remaining: int = 0
    can_undo: bool = False
    step_event: str = ''

@dataclass(frozen=True, slots=True)
class SokobanLevelWinEvent(WorldEvent):
    level_index: int = 0
    moves: int = 0
    pushes: int = 0
    has_next: bool = False

@dataclass(frozen=True, slots=True)
class SokobanLevelDeadlockEvent(WorldEvent):
    level_index: int = 0
    moves: int = 0
    pushes: int = 0
    can_undo: bool = False

class SokobanWorld(TileWorld):
    """Мир Сокобана на базе декларативного бандла sokoban.world."""

    def __init__(self, worlds_bundle: dict[str, dict[str, Any]], tileset_name: str = 'sokoban_dark') -> None:
        super().__init__(team_count=1, selection_enabled=False)
        self.core = SokobanCore()
        self._worlds = worlds_bundle
        self.level_ids: list[str] = list(worlds_bundle.keys())
        self.level_index: int = 0
        self._tileset_name: str = tileset_name
        self._fx_seq: int = 0
        self.box_objs: dict[tuple[int, int], TileGameObject] = {}
        self._move_queue: deque[tuple[int, int]] = deque(maxlen=_MOVE_QUEUE_MAXLEN)
        self._held_dir: tuple[int, int] | None = None

        self.load_level(0)

    @property
    def level_count(self) -> int:
        return len(self.level_ids)

    @property
    def has_next_level(self) -> bool:
        return self.level_index + 1 < len(self.level_ids)

    @property
    def player_obj(self) -> TileGameObject | None:
        ent = self.entities.get('worker')
        return ent if isinstance(ent, TileGameObject) else None

    # ------------------------------------------------------------------ #
    #  Загрузка / рестарт
    # ------------------------------------------------------------------ #

    def load_level(self, index: int) -> None:
        if not self.level_ids:
            return

        self._clear_input_state()
        self.box_objs.clear()
        self.level_index = max(0, min(len(self.level_ids) - 1, index))
        manifest = self._worlds[self.level_ids[self.level_index]]
        self.build(manifest, default_tileset=self._tileset_name)

        worker = self.player_obj
        start_pos = (int(round(worker.row)), int(round(worker.col))) if worker else (1, 1)
        self.core.load_from_map(self.map, start_pos)
        self._sync_level('reset')
        self._emit_state('reset')

    def restart_level(self) -> None:
        """Мягкий перезапуск уровня без пересоздания TileMap."""
        self._clear_input_state()
        self.box_objs.clear()
        level_id = self.level_ids[self.level_index]
        manifest = self._worlds[level_id]
        cfg = manifest.get('world', manifest)

        self.clear(maps=False, entities=True, clear_layers=('board', 'icons'))
        for layer_name in ('board', 'icons'):
            grid = cfg.get('layers', {}).get(layer_name, {}).get('grid')
            if grid is not None:
                self.map.visual_layers[layer_name].data[:] = grid

        self.spawn(cfg.get('spawn') or cfg.get('objects'))
        worker = self.player_obj
        start_pos = (int(round(worker.row)), int(round(worker.col))) if worker else (1, 1)
        self.core.load_from_map(self.map, start_pos)
        self._sync_level('reset')
        self._emit_state('reset')

    def set_tileset(self, tileset_name: str) -> None:
        self._tileset_name = tileset_name
        if self.map is not None:
            self.map.set_tileset(tileset_name)

    # ------------------------------------------------------------------ #
    #  Тик мира: обработка завершения шага, очереди свайпов и удержания
    # ------------------------------------------------------------------ #

    def update_world(self, dt: float) -> None:
        super().update_world(dt)

        if not self.maps or self.core.level_completed:
            return

        worker = self.player_obj
        if worker is not None and not worker.is_moving_grid:
            if worker.state != 'idle':
                self._set_worker_state(worker, 'idle')

            if self._move_queue:
                dr, dc = self._move_queue.popleft()
                self._apply_move(dr, dc)
            elif self._held_dir is not None:
                dr, dc = self._held_dir
                self._apply_move(dr, dc)

        for pos, box_obj in self.box_objs.items():
            if not box_obj.is_moving_grid:
                self._update_box_visual(box_obj, pos)

    # ------------------------------------------------------------------ #
    #  Команды
    # ------------------------------------------------------------------ #

    def handle_command(self, command: WorldCommand) -> None:
        if isinstance(command, MovePlayerCommand):
            self._enqueue_or_apply_move(command.dr, command.dc)
        elif isinstance(command, SetHeldDirectionCommand):
            self._held_dir = (command.dr, command.dc) if command.active else None
        elif isinstance(command, UndoMoveCommand):
            self._clear_input_state()
            if self.core.undo():
                self._sync_level('undo')
                self._emit_state('undo')
        elif isinstance(command, RestartLevelCommand):
            self.restart_level()
        elif isinstance(command, SelectLevelCommand):
            self.load_level(command.level_index)


    def _enqueue_or_apply_move(self, dr: int, dc: int) -> None:
        if (dr == 0 and dc == 0) or self.core.level_completed:
            return

        worker = self.player_obj
        if worker is not None and worker.is_moving_grid:
            self._move_queue.append((dr, dc))
            return

        self._apply_move(dr, dc)

    def _apply_move(self, dr: int, dc: int) -> None:
        prev_pushes = self.core.pushes
        res = self.core.move(dr, dc)

        if res == 'blocked':
            return

        did_push = self.core.pushes > prev_pushes
        self._sync_level(res, did_push=did_push)
        self._emit_state(res)

        if res == 'win':
            self._clear_input_state()
            self._spawn_win_fx()
            self.emit_event(
                SokobanLevelWinEvent(
                    level_index=self.level_index,
                    moves=self.core.moves,
                    pushes=self.core.pushes,
                    has_next=self.has_next_level,
                )
            )
        elif res == 'deadlock':
            self._clear_input_state()
            self.emit_event(
                SokobanLevelDeadlockEvent(
                    level_index=self.level_index,
                    moves=self.core.moves,
                    pushes=self.core.pushes,
                    can_undo=self.core.can_undo,
                )
            )

    def _clear_input_state(self) -> None:
        self._move_queue.clear()
        self._held_dir = None

    # ------------------------------------------------------------------ #
    #  Синхронизация визуала (рабочий + объекты ящиков box)
    # ------------------------------------------------------------------ #

    def _set_worker_state(self, worker: TileGameObject, desired: str) -> None:
        if desired in worker.visuals:
            worker.state = desired
        elif 'default' in worker.visuals:
            worker.state = 'default'

    def _update_box_visual(self, box_obj: TileGameObject, pos: tuple[int, int]) -> None:
        target_state = 'on_target' if pos in self.core.targets else 'default'
        if target_state in box_obj.visuals:
            box_obj.state = target_state

    def _rebuild_box_entities(self) -> None:
        for obj in self.box_objs.values():
            self.remove_entity(obj.entity_id)
        self.box_objs.clear()

        for r, c in self.core.boxes:
            box_obj = self.spawn_entity('box', row=float(r), col=float(c))
            if isinstance(box_obj, TileGameObject):
                box_obj.teleport(r, c)
                self._update_box_visual(box_obj, (r, c))
                self.box_objs[(r, c)] = box_obj

    def _spawn_win_fx(self) -> None:
        for r, c in self.core.targets:
            self._fx_seq += 1
            self.add_entity(
                TileGameObject(
                    entity_id=f'soko_fx_{self._fx_seq}',
                    kind='explosion',
                    is_effect=True,
                    row=float(r),
                    col=float(c),
                    scale=1.3,
                    visuals={'boom': 'explosion'},
                    initial_state='boom',
                )
            )

    def _sync_level(self, step_event: str = '', *, did_push: bool = False) -> None:
        self.map.clear_layer('board', TILE_FLOOR)
        self.map.clear_layer('icons', ICON_EMPTY)

        for r in range(self.core.rows):
            for c in range(self.core.cols):
                pos = (r, c)
                if pos in self.core.walls:
                    self.map.set_tile('board', r, c, TILE_WALL)
                elif pos in self.core.targets:
                    self.map.set_tile('board', r, c, TILE_TARGET_FLOOR)
                    self.map.set_tile('icons', r, c, ICON_TARGET)

        pr, pc = self.core.player_pos
        dr, dc = self.core.player_dir
        is_instant = step_event in ('', 'reset', 'undo')

        if is_instant:
            self._rebuild_box_entities()
        elif did_push:
            old_box_pos = (pr, pc)
            new_box_pos = (pr + dr, pc + dc)
            box_obj = self.box_objs.pop(old_box_pos, None)
            if box_obj is not None:
                self.box_objs[new_box_pos] = box_obj
                box_obj.move_grid_step(dr, dc)

        worker = self.player_obj
        if worker is not None:
            if is_instant:
                worker.teleport(pr, pc)
                self._set_worker_state(worker, 'idle')
            else:
                self._set_worker_state(worker, 'push' if did_push else 'walk')
                worker.move_grid_step(dr, dc)

    def _emit_state(self, step_event: str) -> None:
        remaining = len(self.core.targets - self.core.boxes)
        self.emit_event(
            SokobanStateChangedEvent(
                level_index=self.level_index,
                level_count=self.level_count,
                moves=self.core.moves,
                pushes=self.core.pushes,
                boxes_remaining=remaining,
                can_undo=self.core.can_undo,
                step_event=step_event,
            )
        )
