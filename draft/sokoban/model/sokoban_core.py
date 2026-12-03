from __future__ import annotations

# Стандартный формат XSB:
# '#' — стена, '.' — цель, '$' — ящик, '*' — ящик на цели, '@' — игрок, '+' — игрок на цели
LEVELS: tuple[tuple[str, ...], ...] = (
    # Уровень 1 — Разминка (7x8)
    (
        '########',
        '#   .  #',
        '#  $   #',
        '# .@$  #',
        '#  $ . #',
        '#      #',
        '########',
    ),
    # Уровень 2 — Складской коридор (8x9)
    (
        '#########',
        '#  . .  #',
        '# # # # #',
        '#  $$$  #',
        '##  @  ##',
        '#  .    #',
        '#       #',
        '#########',
    ),
)


class SokobanCore:
    """Чистая модель Сокобана (множества стен, целей и ящиков + стек отмены хода Undo)."""

    def __init__(self, levels: tuple[tuple[str, ...], ...] = LEVELS) -> None:
        self.levels = levels
        self.level_index: int = 0

        self.rows: int = 0
        self.cols: int = 0
        self.walls: set[tuple[int, int]] = set()
        self.targets: set[tuple[int, int]] = set()
        self.boxes: set[tuple[int, int]] = set()
        self.player_pos: tuple[int, int] = (1, 1)
        self.player_dir: tuple[int, int] = (0, 1)

        self.moves: int = 0
        self.pushes: int = 0
        self.level_completed: bool = False
        self._history: list[tuple[tuple[int, int], tuple[int, int], frozenset[tuple[int, int]], int, int]] = []

        self.load_level(0)

    @property
    def level_count(self) -> int:
        return len(self.levels)

    @property
    def has_next_level(self) -> bool:
        return self.level_index + 1 < len(self.levels)

    @property
    def can_undo(self) -> bool:
        return len(self._history) > 0 and not self.level_completed

    def load_level(self, index: int) -> None:
        self.level_index = max(0, min(len(self.levels) - 1, index))
        raw = self.levels[self.level_index]

        self.rows = len(raw)
        self.cols = max(len(row) for row in raw)
        self.walls.clear()
        self.targets.clear()
        self.boxes.clear()
        self._history.clear()

        for r, line in enumerate(raw):
            for c, ch in enumerate(line):
                pos = (r, c)
                if ch == '#':
                    self.walls.add(pos)
                elif ch == '.':
                    self.targets.add(pos)
                elif ch == '$':
                    self.boxes.add(pos)
                elif ch == '*':
                    self.targets.add(pos)
                    self.boxes.add(pos)
                elif ch == '@':
                    self.player_pos = pos
                elif ch == '+':
                    self.targets.add(pos)
                    self.player_pos = pos

        self.player_dir = (0, 1)
        self.moves = 0
        self.pushes = 0
        self.level_completed = False

    def reset_level(self) -> None:
        self.load_level(self.level_index)

    def next_level(self) -> bool:
        if not self.has_next_level:
            return False
        self.load_level(self.level_index + 1)
        return True

    def move(self, dr: int, dc: int) -> str:
        """
        Делает шаг игрока на (dr, dc).
        Возвращает 'blocked' | 'moved' | 'pushed' | 'win'.
        """
        if self.level_completed or (dr == 0 and dc == 0):
            return 'blocked'

        self.player_dir = (dr, dc)
        nr = self.player_pos[0] + dr
        nc = self.player_pos[1] + dc
        next_pos = (nr, nc)

        if next_pos in self.walls:
            return 'blocked'

        # Если впереди ящик — проверяем клетку за ним
        if next_pos in self.boxes:
            box_nr = nr + dr
            box_nc = nc + dc
            box_next = (box_nr, box_nc)
            if box_next in self.walls or box_next in self.boxes:
                return 'blocked'

            self._save_snapshot()
            self.boxes.remove(next_pos)
            self.boxes.add(box_next)
            self.player_pos = next_pos
            self.moves += 1
            self.pushes += 1

            if self.boxes == self.targets:
                self.level_completed = True
                return 'win'
            return 'pushed'

        # Свободный пол
        self._save_snapshot()
        self.player_pos = next_pos
        self.moves += 1
        return 'moved'

    def undo(self) -> bool:
        """Отменяет последний шаг (включая сдвиг ящика)."""
        if not self._history or self.level_completed:
            return False
        prev_pos, prev_dir, prev_boxes, prev_moves, prev_pushes = self._history.pop()
        self.player_pos = prev_pos
        self.player_dir = prev_dir
        self.boxes = set(prev_boxes)
        self.moves = prev_moves
        self.pushes = prev_pushes
        return True

    def _save_snapshot(self) -> None:
        self._history.append((
            self.player_pos,
            self.player_dir,
            frozenset(self.boxes),
            self.moves,
            self.pushes,
        ))
