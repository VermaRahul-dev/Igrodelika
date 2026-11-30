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


class BoardState:
    def __init__(self, size: int = 10) -> None:
        self.size = size
        self.ships: list[Ship] = []
        self.cell_to_ship: dict[tuple[int, int], Ship] = {}
        self.shots: set[tuple[int, int]] = set()
        self.hits: set[tuple[int, int]] = set()
        self.misses: set[tuple[int, int]] = set()
        self.place_random_fleet()

    def place_random_fleet(self) -> None:
        self.ships.clear()
        self.cell_to_ship.clear()
        self.shots.clear()
        self.hits.clear()
        self.misses.clear()

        forbidden: set[tuple[int, int]] = set()

        for length in FLEET_SIZES:
            placed = False
            for _ in range(500):
                horizontal = random.choice((True, False))
                max_r = self.size - (1 if horizontal else length)
                max_c = self.size - (length if horizontal else 1)
                r0 = random.randint(0, max_r)
                c0 = random.randint(0, max_c)

                cells = [
                    (r0 + (0 if horizontal else i), c0 + (i if horizontal else 0))
                    for i in range(length)
                ]
                if any(cell in forbidden for cell in cells):
                    continue

                ship = Ship(cells)
                self.ships.append(ship)
                for cell in cells:
                    self.cell_to_ship[cell] = ship
                    # Блокируем саму клетку и все 8 соседних
                    for dr in (-1, 0, 1):
                        for dc in (-1, 0, 1):
                            nr, nc = cell[0] + dr, cell[1] + dc
                            if 0 <= nr < self.size and 0 <= nc < self.size:
                                forbidden.add((nr, nc))
                placed = True
                break

            if not placed:
                # На редкий случай неудачной генерации запускаем заново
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
            # Автоматически помечаем ореол вокруг потопленного корабля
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
    """Модель игры Морской бой (Игрок против Бота с добиванием)."""

    def __init__(self, size: int = 10) -> None:
        self.size = size
        self.player_board = BoardState(size)
        self.enemy_board = BoardState(size)
        self.started: bool = False
        self.game_over: bool = False
        self.player_won: bool = False
        self._bot_targets: list[tuple[int, int]] = []

    def reset(self) -> None:
        self.player_board.place_random_fleet()
        self.enemy_board.place_random_fleet()
        self.started = False
        self.game_over = False
        self.player_won = False
        self._bot_targets.clear()

    def reshuffle_player(self) -> bool:
        if self.started:
            return False
        self.player_board.place_random_fleet()
        return True

    def player_shoot(self, r: int, c: int) -> str:
        """Выстрел игрока по полю врага. Возвращает 'invalid' | 'miss' | 'hit' | 'sunk' | 'win'."""
        if self.game_over:
            return 'invalid'
        res = self.enemy_board.receive_shot(r, c)
        if res == 'invalid':
            return 'invalid'

        self.started = True
        if self.enemy_board.alive_ships_count == 0:
            self.game_over = True
            self.player_won = True
            return 'win'
        return res

    def bot_shoot(self) -> tuple[int, int, str]:
        """Ход бота. Возвращает (r, c, результат)."""
        if self.game_over:
            return 0, 0, 'invalid'

        # Чистим цели, куда уже стреляли (например, после автообводки)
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
            # Добавляем соседние клетки по кресту для добивания
            neighbors = [(r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)]
            random.shuffle(neighbors)
            for nr, nc in neighbors:
                if 0 <= nr < self.size and 0 <= nc < self.size and (nr, nc) not in self.player_board.shots:
                    self._bot_targets.insert(0, (nr, nc))
        elif res == 'sunk':
            self._bot_targets.clear()

        if self.player_board.alive_ships_count == 0:
            self.game_over = True
            self.player_won = False
            return r, c, 'lose'

        return r, c, res
