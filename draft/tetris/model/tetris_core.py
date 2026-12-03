from __future__ import annotations

import random

# 7 классических фигур: (tile_id, список вращений как кортежи локальных (dr, dc))
SHAPES: dict[str, tuple[int, tuple[tuple[tuple[int, int], ...], ...]]] = {
    'I': (1, (
        ((1, 0), (1, 1), (1, 2), (1, 3)),
        ((0, 2), (1, 2), (2, 2), (3, 2)),
        ((2, 0), (2, 1), (2, 2), (2, 3)),
        ((0, 1), (1, 1), (2, 1), (3, 1)),
    )),
    'O': (2, (
        ((0, 1), (0, 2), (1, 1), (1, 2)),
    )),
    'T': (3, (
        ((0, 1), (1, 0), (1, 1), (1, 2)),
        ((0, 1), (1, 1), (1, 2), (2, 1)),
        ((1, 0), (1, 1), (1, 2), (2, 1)),
        ((0, 1), (1, 0), (1, 1), (2, 1)),
    )),
    'S': (4, (
        ((0, 1), (0, 2), (1, 0), (1, 1)),
        ((0, 1), (1, 1), (1, 2), (2, 2)),
        ((1, 1), (1, 2), (2, 0), (2, 1)),
        ((0, 0), (1, 0), (1, 1), (2, 1)),
    )),
    'Z': (5, (
        ((0, 0), (0, 1), (1, 1), (1, 2)),
        ((0, 2), (1, 1), (1, 2), (2, 1)),
        ((1, 0), (1, 1), (2, 1), (2, 2)),
        ((0, 1), (1, 0), (1, 1), (2, 0)),
    )),
    'J': (6, (
        ((0, 0), (1, 0), (1, 1), (1, 2)),
        ((0, 1), (0, 2), (1, 1), (2, 1)),
        ((1, 0), (1, 1), (1, 2), (2, 2)),
        ((0, 1), (1, 1), (2, 0), (2, 1)),
    )),
    'L': (7, (
        ((0, 2), (1, 0), (1, 1), (1, 2)),
        ((0, 1), (1, 1), (2, 1), (2, 2)),
        ((1, 0), (1, 1), (1, 2), (2, 0)),
        ((0, 0), (0, 1), (1, 1), (2, 1)),
    )),
}

LINE_SCORES: dict[int, int] = {1: 100, 2: 300, 3: 500, 4: 800}


class TetrisCore:
    """Чистая модель логики Тетриса (стакан 20x10, 7-bag, wall-kick, ghost piece)."""

    def __init__(self, rows: int = 20, cols: int = 10) -> None:
        self.rows = rows
        self.cols = cols

        self.locked: dict[tuple[int, int], int] = {}
        self._bag: list[str] = []

        self.current_kind: str = 'T'
        self.rotation: int = 0
        self.anchor_r: int = 0
        self.anchor_c: int = 3

        self.score: int = 0
        self.lines: int = 0
        self.level: int = 1
        self.game_over: bool = False
        self.reset()

    def reset(self) -> None:
        self.locked.clear()
        self._bag.clear()
        self.score = 0
        self.lines = 0
        self.level = 1
        self.game_over = False
        self._spawn_next()

    @property
    def drop_interval(self) -> float:
        """Интервал падения в секундах (ускоряется с каждым уровнем)."""
        return max(0.10, 0.72 * (0.86 ** (self.level - 1)))

    @property
    def current_tile_id(self) -> int:
        return SHAPES[self.current_kind][0]

    def get_active_cells(
        self,
        anchor_r: int | None = None,
        anchor_c: int | None = None,
        rotation: int | None = None,
    ) -> list[tuple[int, int]]:
        ar = self.anchor_r if anchor_r is None else anchor_r
        ac = self.anchor_c if anchor_c is None else anchor_c
        rot = self.rotation if rotation is None else rotation
        variants = SHAPES[self.current_kind][1]
        offsets = variants[rot % len(variants)]
        return [(ar + dr, ac + dc) for dr, dc in offsets]

    def get_ghost_cells(self) -> list[tuple[int, int]]:
        """Возвращает координаты тени (куда приземлится фигура при жёстком сбросе)."""
        if self.game_over:
            return []
        ghost_r = self.anchor_r
        while self._is_valid(ghost_r + 1, self.anchor_c, self.rotation):
            ghost_r += 1
        return self.get_active_cells(anchor_r=ghost_r)

    def move_horizontal(self, dc: int) -> bool:
        if self.game_over:
            return False
        if self._is_valid(self.anchor_r, self.anchor_c + dc, self.rotation):
            self.anchor_c += dc
            return True
        return False

    def rotate_cw(self) -> bool:
        """Поворот по часовой стрелке с базовым сдвигом от стен (wall-kick)."""
        if self.game_over:
            return False
        variants = SHAPES[self.current_kind][1]
        next_rot = (self.rotation + 1) % len(variants)
        for kick_c in (0, -1, 1, -2, 2):
            if self._is_valid(self.anchor_r, self.anchor_c + kick_c, next_rot):
                self.anchor_c += kick_c
                self.rotation = next_rot
                return True
        return False

    def step_down(self, *, soft_drop: bool = False) -> tuple[str, list[int]]:
        """
        Опускает фигуру на 1 строку.
        Возвращает (event, cleared_rows), где event: 'moved' | 'locked' | 'over'.
        """
        if self.game_over:
            return 'over', []

        if self._is_valid(self.anchor_r + 1, self.anchor_c, self.rotation):
            self.anchor_r += 1
            if soft_drop:
                self.score += 1
            return 'moved', []

        return self._lock_and_spawn()

    def hard_drop(self) -> tuple[str, list[int]]:
        """Мгновенно роняет фигуру вниз и фиксирует её."""
        if self.game_over:
            return 'over', []

        dropped = 0
        while self._is_valid(self.anchor_r + 1, self.anchor_c, self.rotation):
            self.anchor_r += 1
            dropped += 1
        self.score += dropped * 2
        return self._lock_and_spawn()

    # ------------------------------------------------------------------ #
    #  Внутренние методы
    # ------------------------------------------------------------------ #

    def _is_valid(self, anchor_r: int, anchor_c: int, rotation: int) -> bool:
        for r, c in self.get_active_cells(anchor_r, anchor_c, rotation):
            if c < 0 or c >= self.cols or r >= self.rows:
                return False
            if r >= 0 and (r, c) in self.locked:
                return False
        return True

    def _spawn_next(self) -> None:
        if not self._bag:
            self._bag = list(SHAPES.keys())
            random.shuffle(self._bag)

        self.current_kind = self._bag.pop()
        self.rotation = 0
        self.anchor_r = 0
        self.anchor_c = (self.cols // 2) - 2

        if not self._is_valid(self.anchor_r, self.anchor_c, self.rotation):
            self.game_over = True

    def _lock_and_spawn(self) -> tuple[str, list[int]]:
        tile_id = self.current_tile_id
        for r, c in self.get_active_cells():
            if 0 <= r < self.rows and 0 <= c < self.cols:
                self.locked[(r, c)] = tile_id

        cleared_rows = self._clear_full_lines()
        if cleared_rows:
            cnt = len(cleared_rows)
            self.lines += cnt
            self.score += LINE_SCORES.get(cnt, cnt * 200) * self.level
            self.level = 1 + (self.lines // 10)

        self._spawn_next()
        if self.game_over:
            return 'over', cleared_rows
        return 'locked', cleared_rows

    def _clear_full_lines(self) -> list[int]:
        full_rows = [
            r for r in range(self.rows)
            if all((r, c) in self.locked for c in range(self.cols))
        ]
        if not full_rows:
            return []

        full_set = set(full_rows)
        new_locked: dict[tuple[int, int], int] = {}
        shift = 0
        for r in range(self.rows - 1, -1, -1):
            if r in full_set:
                shift += 1
            else:
                for c in range(self.cols):
                    if (r, c) in self.locked:
                        new_locked[(r + shift, c)] = self.locked[(r, c)]

        self.locked = new_locked
        return full_rows
