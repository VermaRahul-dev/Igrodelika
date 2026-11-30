from __future__ import annotations

import random

# Классические 7 фигур Тетриса (тетрамино) и их коды цветов (1..7)
SHAPES: dict[int, list[tuple[int, int]]] = {
    1: [(0, -1), (0, 0), (0, 1), (0, 2)],   # I (Голубой)
    2: [(0, 0), (0, 1), (1, 0), (1, 1)],    # O (Жёлтый)
    3: [(0, -1), (0, 0), (0, 1), (1, 0)],   # T (Фиолетовый)
    4: [(0, 0), (0, 1), (1, -1), (1, 0)],   # S (Зелёный)
    5: [(0, -1), (0, 0), (1, 0), (1, 1)],   # Z (Красный)
    6: [(0, -1), (0, 0), (0, 1), (1, -1)],  # J (Синий)
    7: [(0, -1), (0, 0), (0, 1), (1, 1)],   # L (Оранжевый)
}


class TetrisCore:
    """Чистая модель логики Тетриса (поле 20x10)."""

    def __init__(self, rows: int = 20, cols: int = 10) -> None:
        self.rows = rows
        self.cols = cols
        self.grid: list[list[int]] = []
        self.piece_id: int = 1
        self.piece_cells: list[tuple[int, int]] = []
        self.pivot_r: int = 0
        self.pivot_c: int = 0
        self.score: int = 0
        self.lines: int = 0
        self.game_over: bool = False
        self.reset()

    def reset(self) -> None:
        self.grid = [[0] * self.cols for _ in range(self.rows)]
        self.score = 0
        self.lines = 0
        self.game_over = False
        self._spawn_piece()

    def _spawn_piece(self) -> None:
        self.piece_id = random.randint(1, 7)
        self.pivot_r = 0
        self.pivot_c = self.cols // 2 - 1
        self.piece_cells = [(self.pivot_r + dr, self.pivot_c + dc) for dr, dc in SHAPES[self.piece_id]]

        if not self._is_valid(self.piece_cells):
            self.game_over = True

    def _is_valid(self, cells: list[tuple[int, int]]) -> bool:
        for r, c in cells:
            if not (0 <= r < self.rows and 0 <= c < self.cols):
                return False
            if self.grid[r][c] != 0:
                return False
        return True

    def move(self, dr: int, dc: int) -> bool:
        """Сдвигает фигуру. Возвращает True, если сдвиг удался."""
        if self.game_over:
            return False
        candidate = [(r + dr, c + dc) for r, c in self.piece_cells]
        if self._is_valid(candidate):
            self.piece_cells = candidate
            self.pivot_r += dr
            self.pivot_c += dc
            return True
        return False

    def rotate(self) -> bool:
        """Поворачивает фигуру на 90° по часовой стрелке с wall-kick (сдвигом от стен)."""
        if self.game_over or self.piece_id == 2:  # Квадрат O не вращаем
            return False

        rotated = [
            (self.pivot_r + (c - self.pivot_c), self.pivot_c - (r - self.pivot_r))
            for r, c in self.piece_cells
        ]
        # Пробуем поворот на месте и небольшие сдвиги влево/вправо от стен
        for kick_c in (0, -1, 1, -2, 2):
            candidate = [(r, c + kick_c) for r, c in rotated]
            if self._is_valid(candidate):
                self.piece_cells = candidate
                self.pivot_c += kick_c
                return True
        return False

    def hard_drop(self) -> str:
        """Мгновенно роняет фигуру вниз и фиксирует её."""
        if self.game_over:
            return 'over'
        while self.move(1, 0):
            self.score += 1
        return self._lock_and_clear()

    def step(self) -> str:
        """Один тик гравитации. Возвращает 'fall' | 'lock' | 'clear' | 'over'."""
        if self.game_over:
            return 'over'
        if self.move(1, 0):
            return 'fall'
        return self._lock_and_clear()

    def _lock_and_clear(self) -> str:
        for r, c in self.piece_cells:
            if 0 <= r < self.rows and 0 <= c < self.cols:
                self.grid[r][c] = self.piece_id

        # Проверяем заполненные горизонтальные линии
        new_grid = [row for row in self.grid if any(cell == 0 for cell in row)]
        cleared = self.rows - len(new_grid)

        if cleared > 0:
            self.grid = [[0] * self.cols for _ in range(cleared)] + new_grid
            self.lines += cleared
            self.score += (0, 100, 300, 500, 800)[min(cleared, 4)]

        self._spawn_piece()
        if self.game_over:
            return 'over'
        return 'clear' if cleared > 0 else 'lock'
