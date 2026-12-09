from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any

from game_engine.protocols import WorldEvent
from game_engine.world import WorldCommand
from game_engine.worlds.tile.tile_object import TileGameObject
from game_engine.worlds.tile.tile_world import TileWorld
from draft.sokoban.model.sokoban_core import (
    ICON_BOX,
    ICON_BOX_ON_TARGET,
    ICON_EMPTY,
    ICON_TARGET,
    TILE_FLOOR,
    TILE_TARGET_FLOOR,
    TILE_WALL,
    SokobanCore,
)

# Углы поворота в Kivy Rotate (спрайт нарисован головой вверх).
# ВАЖНО: применяются ТОЛЬКО при facing_mode='none' — движок их не перетирает.
DIR_TO_ANGLE: dict[tuple[int, int], float] = {
    (-1, 0): 0.0,    # вверх
    (0, -1): 90.0,   # влево
    (1, 0): 180.0,   # вниз
    (0, 1): 270.0,   # вправо
}

# Максимум команд, накопленных за время одной анимации шага.
_MOVE_QUEUE_MAXLEN = 2

# Интервал между шагами при удержании клавиши.
# Должен быть чуть больше времени анимации одного шага (1 / speed).
# speed = 6.5 → шаг ≈ 0.154 с. Ставим 0.18 — спрайт успевает доехать.
_MOVE_INTERVAL = 0.18


@dataclass(frozen=True, slots=True)
class MovePlayerCommand(WorldCommand):
    """Одиночный шаг (свайп, тап, короткое нажатие)."""
    dr: int = 0
    dc: int = 0


@dataclass(frozen=True, slots=True)
class SetHeldDirectionCommand(WorldCommand):
    """Удержание направления: None — отпустили, (dr, dc) — зажали."""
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

        # FIFO-очередь шагов (свайпы/тапы), накопившихся за время анимации.
        self._move_queue: deque[tuple[int, int]] = deque(maxlen=_MOVE_QUEUE_MAXLEN)

        # Удержание клавиши: направление + таймер до следующего шага.
        self._held_dir: tuple[int, int] | None = None
        self._move_cooldown: float = 0.0

        self.load_level(0)

    # ------------------------------------------------------------------ #
    #  Свойства
    # ------------------------------------------------------------------ #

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
    #  Тик мира: обработка удержания клавиши
    # ------------------------------------------------------------------ #

    def update_world(self, dt: float) -> None:
        super().update_world(dt)

        if not self.maps or self.core.level_completed:
            return

        if self._move_cooldown > 0.0:
            self._move_cooldown = max(0.0, self._move_cooldown - dt)

        if self._held_dir is None:
            return

        worker = self.player_obj
        if worker is not None and worker.is_moving:
            # Спрайт ещё едет — не дёргаем логику, ждём on_arrive.
            return

        if self._move_cooldown > 0.0:
            return

        dr, dc = self._held_dir
        prev_moves = self.core.moves
        self._apply_move(dr, dc)
        if self.core.moves > prev_moves:
            self._move_cooldown = _MOVE_INTERVAL
        else:
            # Упёрлись в стену/ящик — не долбим каждый кадр, дадим
            # возможность смены направления.
            self._move_cooldown = 0.05

    # ------------------------------------------------------------------ #
    #  Команды
    # ------------------------------------------------------------------ #

    def handle_command(self, command: WorldCommand) -> None:
        if isinstance(command, MovePlayerCommand):
            # Одиночный шаг (свайп/тап).
            self._enqueue_or_apply_move(command.dr, command.dc)
        elif isinstance(command, SetHeldDirectionCommand):
            self._held_dir = (command.dr, command.dc) if command.active else None
            self._move_cooldown = 0.0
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
        if dr == 0 and dc == 0:
            return
        if self.core.level_completed:
            return

        worker = self.player_obj
        if worker is not None and worker.is_moving:
            self._move_queue.append((dr, dc))
            return

        prev_moves = self.core.moves
        self._apply_move(dr, dc)
        if self.core.moves > prev_moves:
            self._move_cooldown = _MOVE_INTERVAL

    def _apply_move(self, dr: int, dc: int) -> None:
        worker = self.player_obj

        prev_pushes = self.core.pushes
        res = self.core.move(dr, dc)

        if res == 'blocked':
            # facing_mode='none' — движок НЕ перетирает worker.angle.
            if worker is not None:
                worker.facing_mode = 'none'
                worker.flip_x = False
                worker.angle = DIR_TO_ANGLE.get(self.core.player_dir, worker.angle)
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

    def _on_worker_arrive(self, worker: TileGameObject) -> None:
        self._set_worker_state(worker, 'idle')

        if self.core.level_completed:
            self._clear_input_state()
            return

        # Сначала — отложенные свайпы/тапы (FIFO).
        if self._move_queue:
            dr, dc = self._move_queue.popleft()
            prev_moves = self.core.moves
            self._apply_move(dr, dc)
            if self.core.moves > prev_moves:
                self._move_cooldown = _MOVE_INTERVAL
            return

        # Если клавиша всё ещё зажата — сразу начинаем следующий шаг,
        # не дожидаясь тика update_world (уберет паузу в один кадр).
        if self._held_dir is not None and not self.core.level_completed:
            dr, dc = self._held_dir
            prev_moves = self.core.moves
            self._apply_move(dr, dc)
            if self.core.moves > prev_moves:
                self._move_cooldown = _MOVE_INTERVAL
            else:
                self._move_cooldown = 0.05

    def _clear_input_state(self) -> None:
        self._move_queue.clear()
        self._held_dir = None
        self._move_cooldown = 0.0

    # ------------------------------------------------------------------ #
    #  Синхронизация визуала
    # ------------------------------------------------------------------ #

    def _set_worker_state(self, worker: TileGameObject, desired: str) -> None:
        if desired in worker.assets:
            worker.state = desired
        elif 'default' in worker.assets:
            worker.state = 'default'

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
                    assets={'boom': 'explosion'},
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

        for r, c in self.core.boxes:
            icon_id = ICON_BOX_ON_TARGET if (r, c) in self.core.targets else ICON_BOX
            self.map.set_tile('icons', r, c, icon_id)

        worker = self.player_obj
        if worker is not None:
            worker.facing_mode = 'none'
            worker.auto_replan = False
            worker.use_terrain_cost = False
            worker.flip_x = False
            worker.speed = 6.5
            worker.angle = DIR_TO_ANGLE.get(self.core.player_dir, 0.0)

            pr, pc = self.core.player_pos
            if step_event in ('', 'reset', 'undo'):
                worker.teleport(pr, pc, self)
                self._set_worker_state(worker, 'idle')
            else:
                self._set_worker_state(worker, 'push' if did_push else 'idle')
                worker.move_along(
                    [(pr, pc)],
                    on_arrive=self._on_worker_arrive,
                    goal_cell=(pr, pc),
                )

    def _emit_state(self, step_event: str) -> None:
        self.emit_event(
            SokobanStateChangedEvent(
                level_index=self.level_index,
                level_count=self.level_count,
                moves=self.core.moves,
                pushes=self.core.pushes,
                can_undo=self.core.can_undo,
                step_event=step_event,
            )
        )