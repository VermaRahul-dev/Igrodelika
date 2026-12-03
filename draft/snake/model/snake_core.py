from __future__ import annotations

from collections import deque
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
        self.started: bool = False
        self.game_over: bool = False
        self.won: bool = False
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
        self.started = False
        self.game_over = False
        self.won = False
        self._spawn_food()

    def set_direction(self, new_dir: str) -> None:
        if new_dir in DIRECTIONS and OPPOSITE_DIR[new_dir] != self.direction:
            self._next_direction = new_dir
            self.started = True

    def step(self) -> str:
        """Один тик игры. Возвращает 'idle' | 'move' | 'eat' | 'win' | 'dead'."""
        if self.game_over or self.won:
            return 'win' if self.won else 'dead'
        
        if not self.started:
            return 'idle'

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
            if self.food is None:
                self.won = True
                return 'win'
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
