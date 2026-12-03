from __future__ import annotations

import random

FLEET_SIZES: tuple[int, ...] = (4, 3, 3, 2, 2, 2, 1, 1, 1, 1)


class Ship:
    def __init__(self, cells: list[tuple[int, int]]) -> None:
        self.cells: set[tuple[int, int]] = set(cells)
        self.hits: set[tuple[int, int]] = set()

    @property
    def is_sunk(self) -> bool:
        return self.hits >= self.cells

    @property
    def length(self) -> int:
        return len(self.cells)

    @property
    def is_horizontal(self) -> bool:
        if len(self.cells) <= 1:
            return True
        return len({r for r, _ in self.cells}) == 1


class BoardState:
    def __init__(self, size: int = 10) -> None:
        self.size = size
        self.ships: list[Ship] = []
        self.cell_to_ship: dict[tuple[int, int], Ship] = {}
        self.shots: set[tuple[int, int]] = set()
        self.hits: set[tuple[int, int]] = set()
        self.misses: set[tuple[int, int]] = set()
        self.place_random_fleet()

    def clear_all(self) -> None:
        self.ships.clear()
        self.cell_to_ship.clear()
        self.shots.clear()
        self.hits.clear()
        self.misses.clear()

    def get_ship_cells(self, r0: int, c0: int, length: int, horizontal: bool) -> list[tuple[int, int]]:
        return [
            (r0 + (0 if horizontal else i), c0 + (i if horizontal else 0))
            for i in range(length)
        ]

    def can_place_ship(self, r0: int, c0: int, length: int, horizontal: bool) -> bool:
        cells = self.get_ship_cells(r0, c0, length, horizontal)
        for r, c in cells:
            if not (0 <= r < self.size and 0 <= c < self.size):
                return False
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if (r + dr, c + dc) in self.cell_to_ship:
                        return False
        return True

    def add_ship(self, r0: int, c0: int, length: int, horizontal: bool) -> bool:
        if not self.can_place_ship(r0, c0, length, horizontal):
            return False
        cells = self.get_ship_cells(r0, c0, length, horizontal)
        ship = Ship(cells)
        self.ships.append(ship)
        for cell in cells:
            self.cell_to_ship[cell] = ship
        return True

    def remove_ship_at(self, r: int, c: int) -> Ship | None:
        ship = self.cell_to_ship.get((r, c))
        if ship is None:
            return None
        self.ships.remove(ship)
        for cell in ship.cells:
            self.cell_to_ship.pop(cell, None)
        return ship

    def place_random_fleet(self) -> None:
        self.clear_all()
        for length in FLEET_SIZES:
            placed = False
            for _ in range(500):
                horizontal = random.choice((True, False))
                max_r = self.size - (1 if horizontal else length)
                max_c = self.size - (length if horizontal else 1)
                r0 = random.randint(0, max_r)
                c0 = random.randint(0, max_c)
                if self.add_ship(r0, c0, length, horizontal):
                    placed = True
                    break
            if not placed:
                self.place_random_fleet()
                return

    def receive_shot(self, r: int, c: int) -> str:
        """Обрабатывает выстрел. Возвращает 'invalid' | 'miss' | 'hit' | 'sunk'."""
        pos = (r, c)
        if not (0 <= r < self.size and 0 <= c < self.size) or pos in self.shots:
            return 'invalid'

        self.shots.add(pos)
        ship = self.cell_to_ship.get(pos)
        if ship is None:
            self.misses.add(pos)
            return 'miss'

        self.hits.add(pos)
        ship.hits.add(pos)
        if ship.is_sunk:
            for sr, sc in ship.cells:
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        nr, nc = sr + dr, sc + dc
                        if 0 <= nr < self.size and 0 <= nc < self.size and (nr, nc) not in self.shots:
                            self.shots.add((nr, nc))
                            self.misses.add((nr, nc))
            return 'sunk'
        return 'hit'

    @property
    def alive_ships_count(self) -> int:
        return sum(1 for s in self.ships if not s.is_sunk)


class BattleshipCore:
    """Модель игры Морской бой с фазой расстановки ('setup') и боем ('battle')."""

    def __init__(self, size: int = 10) -> None:
        self.size = size
        self.player_board = BoardState(size)
        self.enemy_board = BoardState(size)

        self.phase: str = 'setup'  # 'setup' | 'battle' | 'over'
        self.player_won: bool = False
        self.player_turn: bool = True

        self.holding_length: int | None = None
        self.holding_horizontal: bool = True
        self.hover_cell: tuple[int, int] | None = None

        self._bot_targets: list[tuple[int, int]] = []

    @property
    def is_fleet_ready(self) -> bool:
        return self.holding_length is None and len(self.player_board.ships) == len(FLEET_SIZES)

    def reset(self) -> None:
        self.player_board.place_random_fleet()
        self.enemy_board.place_random_fleet()
        self.phase = 'setup'
        self.player_won = False
        self.player_turn = True
        self.holding_length = None
        self.holding_horizontal = True
        self.hover_cell = None
        self._bot_targets.clear()

    def reshuffle_player(self) -> bool:
        if self.phase != 'setup':
            return False
        self.holding_length = None
        self.hover_cell = None
        self.player_board.place_random_fleet()
        return True

    def rotate_holding_ship(self) -> bool:
        if self.phase != 'setup' or self.holding_length is None:
            return False
        self.holding_horizontal = not self.holding_horizontal
        return True

    def handle_setup_click(self, r: int, c: int) -> str:
        """Клик по своему полю в фазе расстановки: снимает или ставит корабль."""
        if self.phase != 'setup':
            return ''

        if self.holding_length is None:
            ship = self.player_board.remove_ship_at(r, c)
            if ship is not None:
                self.holding_length = ship.length
                self.holding_horizontal = ship.is_horizontal
                self.hover_cell = (r, c)
                return 'picked'
            return ''

        if self.player_board.add_ship(r, c, self.holding_length, self.holding_horizontal):
            self.holding_length = None
            return 'placed'
        return 'invalid'

    def start_battle(self) -> bool:
        if self.phase != 'setup' or not self.is_fleet_ready:
            return False
        self.phase = 'battle'
        self.player_turn = True
        self.hover_cell = None
        return True

    def player_shoot(self, r: int, c: int) -> str:
        """Выстрел игрока по полю врага. Если бой ещё не начат, но флот готов — стартует бой автоматически."""
        if self.phase == 'setup' and self.is_fleet_ready:
            self.start_battle()

        if self.phase != 'battle' or not self.player_turn:
            return 'invalid'

        res = self.enemy_board.receive_shot(r, c)
        if res == 'invalid':
            return 'invalid'

        if self.enemy_board.alive_ships_count == 0:
            self.phase = 'over'
            self.player_won = True
            return 'win'

        if res == 'miss':
            self.player_turn = False
        return res

    def bot_shoot(self) -> tuple[int, int, str]:
        """Ход бота с добиванием по кресту."""
        if self.phase != 'battle' or self.player_turn:
            return 0, 0, 'invalid'

        self._bot_targets = [p for p in self._bot_targets if p not in self.player_board.shots]

        if self._bot_targets:
            r, c = self._bot_targets.pop(0)
        else:
            free = [
                (r, c)
                for r in range(self.size)
                for c in range(self.size)
                if (r, c) not in self.player_board.shots
            ]
            r, c = random.choice(free)

        res = self.player_board.receive_shot(r, c)
        if res == 'hit':
            neighbors = [(r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)]
            random.shuffle(neighbors)
            for nr, nc in neighbors:
                if 0 <= nr < self.size and 0 <= nc < self.size and (nr, nc) not in self.player_board.shots:
                    self._bot_targets.insert(0, (nr, nc))
        elif res == 'sunk':
            self._bot_targets.clear()

        if self.player_board.alive_ships_count == 0:
            self.phase = 'over'
            self.player_won = False
            return r, c, 'lose'

        if res == 'miss':
            self.player_turn = True
        return r, c, res
