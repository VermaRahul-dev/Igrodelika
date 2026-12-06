from __future__ import annotations

import random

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

BUFFER_TTL: int = 5


class Ghost:
    def __init__(self, row: int, col: int, color: tuple[float, float, float, float]) -> None:
        self.spawn = (row, col)
        self.row = row
        self.col = col
        self.direction = 'up'
        self.color = color

    def reset(self) -> None:
        self.row, self.col = self.spawn
        self.direction = 'up'


class PacmanCore:
    """Чистая модель логики Pac-Man без привязки к захардкоженной карте."""

    def __init__(self) -> None:
        self.rows: int = 15
        self.cols: int = 15

        self._initial_walls: set[tuple[int, int]] = set()
        self._initial_dots: set[tuple[int, int]] = set()
        self._initial_energizers: set[tuple[int, int]] = set()
        self._player_spawn: tuple[int, int] = (11, 7)
        self._ghost_spawns: list[tuple[int, int, tuple[float, float, float, float]]] = []

        self.walls: set[tuple[int, int]] = set()
        self.dots: set[tuple[int, int]] = set()
        self.energizers: set[tuple[int, int]] = set()

        self.player: tuple[int, int] = self._player_spawn
        self.direction: str | None = None
        self._next_direction: str | None = None
        self._buffer_age: int = 0

        self.ghosts: list[Ghost] = []
        self.fright_ticks: int = 0
        self.score: int = 0
        self.lives: int = 3
        self.game_over: bool = False
        self.won: bool = False

    def load_level(
        self,
        *,
        rows: int,
        cols: int,
        walls: set[tuple[int, int]],
        dots: set[tuple[int, int]],
        energizers: set[tuple[int, int]],
        player_spawn: tuple[int, int],
        ghost_spawns: list[tuple[int, int, tuple[float, float, float, float]]],
        keep_progress: bool = False,
    ) -> None:
        """Загрузить геометрию уровня и стартовые точки спавна."""
        self.rows = int(rows)
        self.cols = int(cols)
        self._initial_walls = set(walls)
        self._initial_dots = set(dots)
        self._initial_energizers = set(energizers)
        self._player_spawn = player_spawn
        self._ghost_spawns = list(ghost_spawns)
        self.reset(keep_progress=keep_progress)

    def reset(self, *, keep_progress: bool = False) -> None:
        """Сбросить текущий уровень (при ``keep_progress=True`` сохраняет очки и жизни)."""
        self.walls = set(self._initial_walls)
        self.dots = set(self._initial_dots)
        self.energizers = set(self._initial_energizers)

        if not keep_progress:
            self.score = 0
            self.lives = 3

        self.game_over = False
        self.won = False

        self.ghosts = [Ghost(r, c, color) for r, c, color in self._ghost_spawns]
        self._reset_positions()

    def _reset_positions(self) -> None:
        self._buffer_age = 0
        self.player = self._player_spawn
        self.direction = None
        self._next_direction = None
        self.fright_ticks = 0

        for ghost in self.ghosts:
            ghost.reset()

    def set_direction(self, new_dir: str) -> None:
        if new_dir in DIRECTIONS:
            self._next_direction = new_dir
            self._buffer_age = 0

    def _can_move(self, r: int, c: int, direction: str | None) -> tuple[bool, tuple[int, int]]:
        if not direction:
            return False, (r, c)
        dr, dc = DIRECTIONS[direction]
        nr = (r + dr) % self.rows
        nc = (c + dc) % self.cols
        if (nr, nc) not in self.walls:
            return True, (nr, nc)
        return False, (r, c)

    def step(self) -> str:
        """Один тик игры. Возвращает 'move' | 'eat' | 'power' | 'eat_ghost' | 'hit' | 'win' | 'over'."""
        if self.game_over or self.won:
            return 'win' if self.won else 'over'

        can_turn, next_pos = self._can_move(*self.player, self._next_direction)
        if can_turn:
            self.direction = self._next_direction
            self.player = next_pos
            self._next_direction = None
            self._buffer_age = 0
        else:
            can_go, next_pos = self._can_move(*self.player, self.direction)
            if can_go:
                self.player = next_pos
            if self._next_direction is not None:
                self._buffer_age += 1
                if self._buffer_age > BUFFER_TTL:
                    self._next_direction = None
                    self._buffer_age = 0

        event = 'move'

        if self.player in self.dots:
            self.dots.remove(self.player)
            self.score += 10
            event = 'eat'
        elif self.player in self.energizers:
            self.energizers.remove(self.player)
            self.score += 50
            self.fright_ticks = 30
            event = 'power'

        if not self.dots and not self.energizers:
            self.won = True
            return 'win'

        hit_event = self._check_ghost_collisions()
        if hit_event:
            return hit_event

        if self.fright_ticks > 0:
            self.fright_ticks -= 1

        for ghost in self.ghosts:
            self._move_ghost(ghost)

        hit_event = self._check_ghost_collisions()
        if hit_event:
            return hit_event

        return event

    def _move_ghost(self, ghost: Ghost) -> None:
        possible: list[tuple[str, tuple[int, int]]] = []
        for d_name in DIRECTIONS:
            if d_name == OPPOSITE_DIR.get(ghost.direction):
                continue
            ok, pos = self._can_move(ghost.row, ghost.col, d_name)
            if ok:
                possible.append((d_name, pos))

        if not possible:
            rev = OPPOSITE_DIR.get(ghost.direction)
            ok, pos = self._can_move(ghost.row, ghost.col, rev)
            if ok and rev:
                possible.append((rev, pos))

        if not possible:
            return

        pr, pc = self.player
        if self.fright_ticks > 0:
            possible.sort(key=lambda item: abs(item[1][0] - pr) + abs(item[1][1] - pc), reverse=True)
            chosen_dir, chosen_pos = possible[0] if random.random() < 0.75 else random.choice(possible)
        else:
            possible.sort(key=lambda item: abs(item[1][0] - pr) + abs(item[1][1] - pc))
            chosen_dir, chosen_pos = possible[0] if random.random() < 0.8 else random.choice(possible)

        ghost.direction = chosen_dir
        ghost.row, ghost.col = chosen_pos

    def _check_ghost_collisions(self) -> str | None:
        for ghost in self.ghosts:
            if (ghost.row, ghost.col) == self.player:
                if self.fright_ticks > 0:
                    self.score += 200
                    ghost.reset()
                    return 'eat_ghost'
                self.lives -= 1
                if self.lives <= 0:
                    self.game_over = True
                    return 'over'
                self._reset_positions()
                return 'hit'
        return None
