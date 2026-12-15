from __future__ import annotations

from dataclasses import dataclass
import random


@dataclass(slots=True)
class ArenaLayout:
    hard_walls: set[tuple[int, int]]
    soft_blocks: set[tuple[int, int]]
    bonuses: dict[tuple[int, int], str]
    door_pos: tuple[int, int]
    enemy_spawns: list[tuple[int, int]]


class ArenaGenerator:
    """Процедурный генератор уровней для Бомбермена с масштабированием сложности."""

    @classmethod
    def generate(cls, rows: int, cols: int, level: int = 1) -> ArenaLayout:
        hard_walls: set[tuple[int, int]] = set()
        for r in range(rows):
            for c in range(cols):
                if r == 0 or r == rows - 1 or c == 0 or c == cols - 1:
                    hard_walls.add((r, c))
                elif r % 2 == 0 and c % 2 == 0:
                    hard_walls.add((r, c))

        safe_zone = {(1, 1), (1, 2), (2, 1)}
        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if (r, c) not in hard_walls and (r, c) not in safe_zone
        ]
        random.shuffle(candidates)

        # Плотность ящиков слегка растёт с уровнем (от 45% до 62%)
        density = min(0.62, 0.45 + (level - 1) * 0.03)
        soft_count = int(len(candidates) * density)
        soft_blocks = set(candidates[:soft_count])

        # Прячем дверь и бонусы под случайными ящиками
        soft_list = list(soft_blocks)
        random.shuffle(soft_list)
        door_pos = soft_list[0] if soft_list else (rows - 2, cols - 2)
        bonuses: dict[tuple[int, int], str] = {}
        for pos in soft_list[1:3]:
            bonuses[pos] = 'bomb'
        for pos in soft_list[3:5]:
            bonuses[pos] = 'range'

        # Количество врагов растёт с уровнем: 3 + level (макс. 9)
        enemy_count = min(9, 3 + level)
        free_cells = [
            pos for pos in candidates[soft_count:]
            if abs(pos[0] - 1) + abs(pos[1] - 1) >= 6
        ]
        random.shuffle(free_cells)

        return ArenaLayout(
            hard_walls=hard_walls,
            soft_blocks=soft_blocks,
            bonuses=bonuses,
            door_pos=door_pos,
            enemy_spawns=free_cells[:enemy_count],
        )
