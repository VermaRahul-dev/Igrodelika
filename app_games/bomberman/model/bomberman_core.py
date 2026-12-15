from __future__ import annotations

from dataclasses import dataclass
import random
from app_games.bomberman.model.arena_generator import ArenaGenerator

@dataclass
class BombState:
    uid: int
    r: int
    c: int
    timer: float = 2.4
    blast_range: int = 2


@dataclass
class EnemyState:
    uid: int
    r: int
    c: int
    dr: int = 0
    dc: int = 1


class BombermanCore:
    """Чистая модель Бомбермена (арена 13x15, цепные взрывы крестом, бонусы и патрульные)."""

    DIRS: tuple[tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))

    def __init__(self, rows: int = 13, cols: int = 15) -> None:
        self.level: int = 1

        self.rows = rows
        self.cols = cols

        self.hard_walls: set[tuple[int, int]] = set()
        self.soft_blocks: set[tuple[int, int]] = set()
        self.bonuses: dict[tuple[int, int], str] = {}  # 'bomb' | 'range'
        self.door_pos: tuple[int, int] = (rows - 2, cols - 2)

        self.player_pos: tuple[int, int] = (1, 1)
        self.player_dir: tuple[int, int] = (1, 0)
        self.max_bombs: int = 1
        self.blast_range: int = 2

        self.bombs: list[BombState] = []
        self.enemies: list[EnemyState] = []
        self.active_flames: dict[tuple[int, int], float] = {}

        self.score: int = 0
        self.game_over: bool = False
        self.won: bool = False

        self._uid_seq: int = 0
        self._enemy_move_accum: float = 0.0
        self.reset()

    def _next_uid(self) -> int:
        self._uid_seq += 1
        return self._uid_seq

    @property
    def is_door_unlocked(self) -> bool:
        return len(self.enemies) == 0

    def reset(self, *, keep_progress: bool = False) -> None:
        self.bombs.clear()
        self.enemies.clear()
        self.active_flames.clear()

        if not keep_progress:
            self.level = 1
            self.max_bombs = 1
            self.blast_range = 2
            self.score = 0

        self.player_pos = (1, 1)
        self.player_dir = (1, 0)
        self.game_over = False
        self.won = False
        self._enemy_move_accum = 0.0

        layout = ArenaGenerator.generate(self.rows, self.cols, level=self.level)
        self.hard_walls = layout.hard_walls
        self.soft_blocks = layout.soft_blocks
        self.bonuses = layout.bonuses
        self.door_pos = layout.door_pos

        for r, c in layout.enemy_spawns:
            dr, dc = random.choice(self.DIRS)
            self.enemies.append(EnemyState(uid=self._next_uid(), r=r, c=c, dr=dr, dc=dc))


    def next_level(self) -> None:
        self.level += 1
        self.reset(keep_progress=True)


    def move_player(self, dr: int, dc: int) -> str:
        """
        Шаг игрока на (dr, dc).
        Возвращает 'blocked' | 'moved' | 'pickup' | 'win' | 'dead'.
        """
        if self.game_over or self.won or (dr == 0 and dc == 0):
            return 'blocked'

        self.player_dir = (dr, dc)
        nr = self.player_pos[0] + dr
        nc = self.player_pos[1] + dc
        next_pos = (nr, nc)

        if next_pos in self.hard_walls or next_pos in self.soft_blocks:
            return 'blocked'
        if any(b.r == nr and b.c == nc for b in self.bombs):
            return 'blocked'

        self.player_pos = next_pos

        # Шагнули в огонь или на врага
        if next_pos in self.active_flames or any((e.r, e.c) == next_pos for e in self.enemies):
            self.game_over = True
            return 'dead'

        # Подбор бонуса (только если ящик над ним уже сгорел)
        if next_pos in self.bonuses and next_pos not in self.soft_blocks:
            kind = self.bonuses.pop(next_pos)
            self.score += 50
            if kind == 'bomb':
                self.max_bombs += 1
            elif kind == 'range':
                self.blast_range += 1
            return 'pickup'

        # Вход в открытую дверь после победы над всеми врагами
        if next_pos == self.door_pos and next_pos not in self.soft_blocks and self.is_door_unlocked:
            self.won = True
            self.score += 200
            return 'win'

        return 'moved'

    def place_bomb(self) -> bool:
        """Ставит бомбу под игроком, если не превышен лимит max_bombs."""
        if self.game_over or self.won:
            return False
        if len(self.bombs) >= self.max_bombs:
            return False
        pr, pc = self.player_pos
        if any(b.r == pr and b.c == pc for b in self.bombs):
            return False

        self.bombs.append(
            BombState(
                uid=self._next_uid(),
                r=pr,
                c=pc,
                timer=2.4,
                blast_range=self.blast_range,
            )
        )
        return True

    def step(self, dt: float) -> tuple[list[tuple[int, int]], str]:
        """
        Обновляет таймеры огня, бомб и патрульных врагов.
        Возвращает (новые_взорванные_клетки, event: '' | 'boom' | 'dead').
        """
        if self.game_over or self.won:
            return [], ''

        dt_clamped = min(dt, 0.05)

        # 1. Затухание следов пламени
        for pos in list(self.active_flames.keys()):
            self.active_flames[pos] -= dt_clamped
            if self.active_flames[pos] <= 0.0:
                del self.active_flames[pos]

        # 2. Таймеры бомб и цепная детонация
        for bomb in self.bombs:
            bomb.timer -= dt_clamped

        blasted_cells: list[tuple[int, int]] = []
        triggered = [b for b in self.bombs if b.timer <= 0.0]
        if triggered:
            blasted_cells = self._detonate_chain(triggered)

        # 3. Движение врагов каждые 0.42 сек
        self._enemy_move_accum += dt_clamped
        if self._enemy_move_accum >= 0.42:
            self._enemy_move_accum %= 0.42
            self._step_enemies()

        # 4. Проверка гибели игрока от пламени или касания врага
        if self.player_pos in self.active_flames or any((e.r, e.c) == self.player_pos for e in self.enemies):
            self.game_over = True
            return blasted_cells, 'dead'

        return blasted_cells, ('boom' if blasted_cells else '')

    # ------------------------------------------------------------------ #
    #  Внутренние методы взрывов и ИИ врагов
    # ------------------------------------------------------------------ #

    def _detonate_chain(self, initial_bombs: list[BombState]) -> list[tuple[int, int]]:
        queue = list(initial_bombs)
        exploded_uids: set[int] = set()
        all_blasted: set[tuple[int, int]] = set()

        while queue:
            bomb = queue.pop(0)
            if bomb.uid in exploded_uids:
                continue
            exploded_uids.add(bomb.uid)

            # Центр взрыва
            cells = [(bomb.r, bomb.c)]
            # 4 луча пламени крестом
            for dr, dc in self.DIRS:
                for dist in range(1, bomb.blast_range + 1):
                    nr = bomb.r + dr * dist
                    nc = bomb.c + dc * dist
                    pos = (nr, nc)

                    if pos in self.hard_walls:
                        break
                    cells.append(pos)
                    if pos in self.soft_blocks:
                        self.soft_blocks.remove(pos)
                        self.score += 10
                        break

            for pos in cells:
                all_blasted.add(pos)
                self.active_flames[pos] = 0.45

                # Цепная реакция: задели другую бомбу -> взрывается сразу
                for other in self.bombs:
                    if other.uid not in exploded_uids and (other.r, other.c) == pos:
                        queue.append(other)

        self.bombs = [b for b in self.bombs if b.uid not in exploded_uids]

        # Уничтожаем врагов, попавших под взрыв
        survived_enemies: list[EnemyState] = []
        for enemy in self.enemies:
            if (enemy.r, enemy.c) in all_blasted:
                self.score += 100
            else:
                survived_enemies.append(enemy)
        self.enemies = survived_enemies

        return list(all_blasted)

    def _step_enemies(self) -> None:
        bomb_cells = {(b.r, b.c) for b in self.bombs}
        for enemy in self.enemies:
            nr = enemy.r + enemy.dr
            nc = enemy.c + enemy.dc
            if self._is_walkable_for_enemy(nr, nc, bomb_cells):
                enemy.r = nr
                enemy.c = nc
            else:
                choices = [
                    (dr, dc) for dr, dc in self.DIRS
                    if self._is_walkable_for_enemy(enemy.r + dr, enemy.c + dc, bomb_cells)
                ]
                if choices:
                    enemy.dr, enemy.dc = random.choice(choices)
                    enemy.r += enemy.dr
                    enemy.c += enemy.dc

    def _is_walkable_for_enemy(self, r: int, c: int, bomb_cells: set[tuple[int, int]]) -> bool:
        pos = (r, c)
        return (
            pos not in self.hard_walls
            and pos not in self.soft_blocks
            and pos not in bomb_cells
            and pos not in self.active_flames
        )
