from __future__ import annotations

import random

# Классический компактный лабиринт 15x15
# '#' - стена, '.' - точка (10 очков), 'o' - энерджайзер (50 очков + режим страха), ' ' - пусто
DEFAULT_MAP: list[str] = [
    "###############",
    "#o.....#.....o#",
    "#.##.#.#.#.##.#",
    "#.............#",
    "#.##.###.###.##",
    "#....#...#....#",
    "####.#.#.#.####",
    "   #...#...#   ",
    "####.#.#.#.####",
    "#....#...#....#",
    "#.##.###.###.##",
    "#.............#",
    "#.##.#.#.#.##.#",
    "#o.....#.....o#",
    "###############",
]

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
    """Чистая модель логики Pac-Man."""

    def __init__(self) -> None:
        self.rows = len(DEFAULT_MAP)
        self.cols = len(DEFAULT_MAP[0])
        self.walls: set[tuple[int, int]] = set()
        self.dots: set[tuple[int, int]] = set()
        self.energizers: set[tuple[int, int]] = set()

        self.player: tuple[int, int] = (11, 7)
        self.direction: str | None = None
        self._next_direction: str | None = None

        self.ghosts: list[Ghost] = []
        self.fright_ticks: int = 0
        self.score: int = 0
        self.lives: int = 3
        self.game_over: bool = False
        self.won: bool = False
        self.reset()

    def reset(self) -> None:
        self.walls.clear()
        self.dots.clear()
        self.energizers.clear()
        self._buffer_age = 0

        for r, row_str in enumerate(DEFAULT_MAP):
            for c, ch in enumerate(row_str):
                if ch == '#':
                    self.walls.add((r, c))
                elif ch == '.':
                    self.dots.add((r, c))
                elif ch == 'o':
                    self.energizers.add((r, c))

        self.score = 0
        self.lives = 3
        self.game_over = False
        self.won = False

        self.ghosts = [
            Ghost(7, 6, (0.95, 0.25, 0.25, 1.0)),  # Красный (Блинки)
            Ghost(7, 8, (0.25, 0.85, 0.95, 1.0)),  # Голубой (Инки)
            Ghost(5, 7, (0.98, 0.65, 0.20, 1.0)),  # Оранжевый (Клайд)
        ]
        self._reset_positions()

    def _reset_positions(self) -> None:
        self._buffer_age = 0

        self.player = (11, 7)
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
        nr = r + dr
        nc = (c + dc) % self.cols  # Горизонтальный туннель по краям экрана
        if 0 <= nr < self.rows and (nr, nc) not in self.walls:
            return True, (nr, nc)
        return False, (r, c)

    def step(self) -> str:
        """Один тик игры. Возвращает 'move' | 'eat' | 'power' | 'eat_ghost' | 'hit' | 'win' | 'over'."""
        if self.game_over or self.won:
            return 'win' if self.won else 'over'

        # 1. Движение Пэкмана (сначала проверяем буферизованный поворот)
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

        # 2. Поедание точек и энерджайзеров
        if self.player in self.dots:
            self.dots.remove(self.player)
            self.score += 10
            event = 'eat'
        elif self.player in self.energizers:
            self.energizers.remove(self.player)
            self.score += 50
            self.fright_ticks = 30  # ~6 секунд страха при тике 0.2с
            event = 'power'

        if not self.dots and not self.energizers:
            self.won = True
            return 'win'

        # 3. Проверка столкновения с привидениями ДО их хода
        hit_event = self._check_ghost_collisions()
        if hit_event:
            return hit_event

        # 4. Движение привидений
        if self.fright_ticks > 0:
            self.fright_ticks -= 1

        for ghost in self.ghosts:
            self._move_ghost(ghost)

        # 5. Проверка столкновения ПОСЛЕ хода привидений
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

        # Если тупик — разрешаем разворот
        if not possible:
            rev = OPPOSITE_DIR.get(ghost.direction)
            ok, pos = self._can_move(ghost.row, ghost.col, rev)
            if ok and rev:
                possible.append((rev, pos))

        if not possible:
            return

        pr, pc = self.player
        if self.fright_ticks > 0:
            # В режиме страха привидения убегают (выбирают клетку дальше от игрока)
            possible.sort(key=lambda item: abs(item[1][0] - pr) + abs(item[1][1] - pc), reverse=True)
            chosen_dir, chosen_pos = possible[0] if random.random() < 0.75 else random.choice(possible)
        else:
            # Преследуют игрока по манхэттенскому расстоянию с небольшим рандомом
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
