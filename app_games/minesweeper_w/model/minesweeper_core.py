from __future__ import annotations

from collections import deque
import random


class MinesweeperCore:
    def __init__(self, rows: int, cols: int, mines_count: int):
        self.rows = rows
        self.cols = cols
        # Оставляем минимум 9 клеток под безопасную стартовую зону 3x3
        self.mines_count = min(mines_count, rows * cols - 9)

        self.mines: set[tuple[int, int]] = set()
        self.revealed: set[tuple[int, int]] = set()
        self.flagged: set[tuple[int, int]] = set()
        self.numbers: dict[tuple[int, int], int] = {}

        self.first_click: bool = True
        self.game_over: bool = False
        self.won: bool = False
        self.exploded_cell: tuple[int, int] | None = None

    def neighbors(self, r: int, c: int):
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                nr, nc = r + dr, c + dc
                if 0 <= nr < self.rows and 0 <= nc < self.cols:
                    yield nr, nc

    def _generate_field(self, safe_r: int, safe_c: int) -> None:
        """Расставляет мины после первого клика, гарантируя безопасную зону 3x3."""
        safe_zone = {(safe_r, safe_c)} | set(self.neighbors(safe_r, safe_c))
        candidates = [
            (r, c)
            for r in range(self.rows)
            for c in range(self.cols)
            if (r, c) not in safe_zone
        ]
        self.mines = set(random.sample(candidates, self.mines_count))

        for r in range(self.rows):
            for c in range(self.cols):
                if (r, c) not in self.mines:
                    self.numbers[(r, c)] = sum(
                        1 for n in self.neighbors(r, c) if n in self.mines
                    )

    @property
    def remaining_mines(self) -> int:
        return self.mines_count - len(self.flagged)

    def toggle_flag(self, r: int, c: int) -> list[tuple[int, int]]:
        if self.game_over or (r, c) in self.revealed:
            return list()
        if (r, c) in self.flagged:
            self.flagged.remove((r, c))
        else:
            self.flagged.add((r, c))
        return [(r, c)]

    def reveal(self, r: int, c: int) -> tuple[str, list[tuple[int, int]]]:
        """Возвращает (статус, список_изменённых_клеток): 'ignored' | 'continue' | 'boom' | 'win'."""
        if self.game_over or (r, c) in self.flagged:
            return 'ignored', list()

        # Если клетка уже открыта — пробуем выполнить аккорд-клик
        if (r, c) in self.revealed:
            return self._chord(r, c)

        if self.first_click:
            self._generate_field(r, c)
            self.first_click = False

        # Подрыв на мине
        if (r, c) in self.mines:
            self.game_over = True
            self.won = False
            self.exploded_cell = (r, c)
            changed = list(self.mines | self.flagged)
            self.revealed.update(self.mines)
            return 'boom', changed

        # Итеративное каскадное раскрытие пустых клеток (BFS)
        changed: list[tuple[int, int]] = list()
        queue = deque([(r, c)])
        while queue:
            cr, cc = queue.popleft()
            if (cr, cc) in self.revealed or (cr, cc) in self.flagged:
                continue

            self.revealed.add((cr, cc))
            changed.append((cr, cc))

            if self.numbers.get((cr, cc), 0) == 0:
                for nr, nc in self.neighbors(cr, cc):
                    if (nr, nc) not in self.revealed and (nr, nc) not in self.flagged:
                        queue.append((nr, nc))

        # Проверка победы: открыты все безопасные клетки
        if len(self.revealed) == self.rows * self.cols - self.mines_count:
            self.game_over = True
            self.won = True
            auto_flagged = list(self.mines - self.flagged)
            self.flagged.update(auto_flagged)
            changed.extend(auto_flagged)
            return 'win', changed

        return 'continue', changed

    def _chord(self, r: int, c: int) -> tuple[str, list[tuple[int, int]]]:
        """Открывает соседей цифры, если вокруг стоит нужное число флагов."""
        target = self.numbers.get((r, c), 0)
        if target == 0:
            return 'ignored', list()

        adj = list(self.neighbors(r, c))
        if sum(1 for n in adj if n in self.flagged) != target:
            return 'ignored', list()

        all_changed: list[tuple[int, int]] = list()
        final_status = 'ignored'
        for nr, nc in adj:
            if (nr, nc) not in self.revealed and (nr, nc) not in self.flagged:
                status, changed = self.reveal(nr, nc)
                all_changed.extend(changed)
                if status == 'boom':
                    return 'boom', all_changed
                if status == 'win':
                    final_status = 'win'
                elif status == 'continue' and final_status != 'win':
                    final_status = 'continue'

        return final_status, all_changed

    def get_cell_token(self, r: int, c: int) -> str:
        """Преобразует внутреннее состояние клетки в абстрактный ключ для рендера."""
        if self.game_over and not self.won:
            if (r, c) in self.flagged and (r, c) not in self.mines:
                return 'wrong_flag'
            if (r, c) == self.exploded_cell:
                return 'mine_exploded'
            if (r, c) in self.mines:
                return 'mine'

        if (r, c) in self.flagged:
            return 'flag'
        if (r, c) not in self.revealed:
            return 'closed'

        count = self.numbers.get((r, c), 0)
        return f'number_{count}' if count > 0 else 'empty'
