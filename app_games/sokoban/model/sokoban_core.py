from __future__ import annotations

from game_kit.worlds.tile.map.tile_map import TileMap

TILE_FLOOR = 0
TILE_WALL = 1
TILE_TARGET_FLOOR = 2

ICON_EMPTY = 0
ICON_TARGET = 1
ICON_BOX = 2
ICON_BOX_ON_TARGET = 3


class SokobanCore:
    """Чистая модель Сокобана (стены, цели, ящики, детектор тупика + стек отмены Undo)."""

    def __init__(self) -> None:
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
        self.level_deadlocked: bool = False
        self._history: list[tuple[tuple[int, int], tuple[int, int], frozenset[tuple[int, int]], int, int]] = []

    @property
    def can_undo(self) -> bool:
        return len(self._history) > 0 and not self.level_completed

    def load_from_map(self, tmap: TileMap, player_pos: tuple[int, int]) -> None:
        """Считывает геометрию уровня из стартовых слоёв TileMap."""
        self.rows = tmap.rows
        self.cols = tmap.cols
        self.walls.clear()
        self.targets.clear()
        self.boxes.clear()
        self._history.clear()

        board = tmap.visual_layers['board'].data
        icons = tmap.visual_layers['icons'].data

        for r in range(self.rows):
            for c in range(self.cols):
                b_val = int(board[r, c])
                i_val = int(icons[r, c])
                pos = (r, c)
                if b_val == TILE_WALL:
                    self.walls.add(pos)
                elif b_val == TILE_TARGET_FLOOR or i_val in (ICON_TARGET, ICON_BOX_ON_TARGET):
                    self.targets.add(pos)
                if i_val in (ICON_BOX, ICON_BOX_ON_TARGET):
                    self.boxes.add(pos)

        self.player_pos = player_pos
        self.player_dir = (0, 1)
        self.moves = 0
        self.pushes = 0
        self.level_completed = False
        self.level_deadlocked = False

    def is_deadlocked(self) -> bool:
        """Проверяет, есть ли на поле ящик не на цели, который невозможно сдвинуть."""
        solid = self.walls | self.boxes

        for r, c in self.boxes:
            if (r, c) in self.targets:
                continue

            up = (r - 1, c) in self.walls
            down = (r + 1, c) in self.walls
            left = (r, c - 1) in self.walls
            right = (r, c + 1) in self.walls

            # 1. Угловой тупик (две перпендикулярные стены)
            if (up or down) and (left or right):
                return True

            # 2. Квадрат 2x2 из стен/ящиков (ни один элемент блока не сдвинется)
            for dr in (-1, 0):
                for dc in (-1, 0):
                    quad = {
                        (r + dr, c + dc),
                        (r + dr + 1, c + dc),
                        (r + dr, c + dc + 1),
                        (r + dr + 1, c + dc + 1),
                    }
                    if quad <= solid and any(pos in self.boxes and pos not in self.targets for pos in quad):
                        return True

        return False

    def move(self, dr: int, dc: int) -> str:
        """
        Делает шаг игрока на (dr, dc).
        Возвращает 'blocked' | 'moved' | 'pushed' | 'deadlock' | 'win'.
        """
        if self.level_completed or (dr == 0 and dc == 0):
            return 'blocked'

        self.player_dir = (dr, dc)
        nr = self.player_pos[0] + dr
        nc = self.player_pos[1] + dc
        next_pos = (nr, nc)

        if next_pos in self.walls:
            return 'blocked'

        if next_pos in self.boxes:
            box_next = (nr + dr, nc + dc)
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
                self.level_deadlocked = False
                return 'win'

            if self.is_deadlocked():
                self.level_deadlocked = True
                return 'deadlock'

            self.level_deadlocked = False
            return 'pushed'

        self._save_snapshot()
        self.player_pos = next_pos
        self.moves += 1
        return 'moved'

    def undo(self) -> bool:
        """Отменяет последний шаг (включая сдвиг ящика и состояние тупика)."""
        if not self._history or self.level_completed:
            return False
        prev_pos, prev_dir, prev_boxes, prev_moves, prev_pushes = self._history.pop()
        self.player_pos = prev_pos
        self.player_dir = prev_dir
        self.boxes = set(prev_boxes)
        self.moves = prev_moves
        self.pushes = prev_pushes
        self.level_deadlocked = self.is_deadlocked()
        return True

    def _save_snapshot(self) -> None:
        self._history.append((
            self.player_pos,
            self.player_dir,
            frozenset(self.boxes),
            self.moves,
            self.pushes,
        ))
