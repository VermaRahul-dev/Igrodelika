from __future__ import annotations

import math
import random


class ArkanoidCore:
    """Чистая модель логики Арканоида в координатах сетки [0.0 .. cols]."""

    def __init__(self, rows: int = 18, cols: int = 12) -> None:
        self.rows = rows
        self.cols = cols

        # Кирпичи: {(r, c): hp (1..3)}
        self.bricks: dict[tuple[int, int], int] = {}

        # Платформа (бита): ширина ровно 3.0 клетки (half_w = 1.5)
        self.paddle_row: float = float(rows - 1.5)
        self.paddle_col: float = cols / 2.0
        self.paddle_half_w: float = 1.5

        # Мяч
        self.ball_r: float = self.paddle_row - 0.65
        self.ball_c: float = self.paddle_col
        self.ball_radius: float = 0.32
        self.ball_speed: float = 9.5
        self.vel_r: float = 0.0
        self.vel_c: float = 0.0
        self.ball_launched: bool = False

        self.score: int = 0
        self.lives: int = 3
        self.game_over: bool = False
        self.won: bool = False
        self.reset()

    def reset(self) -> None:
        self.bricks.clear()
        for r in range(2, 7):
            hp = 3 if r == 2 else (2 if r in (3, 4) else 1)
            for c in range(1, self.cols - 1):
                self.bricks[(r, c)] = hp

        self.score = 0
        self.lives = 3
        self.game_over = False
        self.won = False
        self._reset_ball()

    def _reset_ball(self) -> None:
        self.paddle_col = self.cols / 2.0
        self.ball_r = self.paddle_row - 0.65
        self.ball_c = self.paddle_col
        self.vel_r = 0.0
        self.vel_c = 0.0
        self.ball_launched = False

    def move_paddle_to(self, target_col: float) -> None:
        """Перемещает центр биты в пределах [paddle_half_w .. cols - paddle_half_w]."""
        min_c = self.paddle_half_w
        max_c = self.cols - self.paddle_half_w
        self.paddle_col = max(min_c, min(max_c, target_col))
        if not self.ball_launched:
            self.ball_c = self.paddle_col

    def launch_ball(self) -> None:
        if self.ball_launched or self.game_over or self.won:
            return
        angle = random.uniform(-0.45, 0.45)
        self.vel_r = -self.ball_speed * math.cos(angle)
        self.vel_c = self.ball_speed * math.sin(angle)
        self.ball_launched = True

    def step(self, dt: float) -> list[tuple[str, int, int]]:
        """Обновляет физику за dt секунд."""
        events: list[tuple[str, int, int]] = []
        if self.game_over or self.won or not self.ball_launched:
            return events

        sub_steps = 3
        sub_dt = min(dt, 0.033) / sub_steps

        for _ in range(sub_steps):
            self.ball_r += self.vel_r * sub_dt
            self.ball_c += self.vel_c * sub_dt

            # 1. Отскок от левой и правой стен (0.0 и cols)
            if self.ball_c - self.ball_radius <= 0.0:
                self.ball_c = self.ball_radius
                self.vel_c = abs(self.vel_c)
            elif self.ball_c + self.ball_radius >= self.cols:
                self.ball_c = self.cols - self.ball_radius
                self.vel_c = -abs(self.vel_c)

            # 2. Отскок от потолка (0.0)
            if self.ball_r - self.ball_radius <= 0.0:
                self.ball_r = self.ball_radius
                self.vel_r = abs(self.vel_r)

            # 3. Падение вниз (потеря жизни)
            if self.ball_r - self.ball_radius >= self.rows:
                miss_c = int(max(0, min(self.cols - 1, self.ball_c)))
                events.append(('miss', self.rows - 1, miss_c))
                self.lives -= 1
                if self.lives <= 0:
                    self.game_over = True
                    events.append(('over', self.rows - 1, miss_c))
                else:
                    self._reset_ball()
                return events

            # 4. Отскок от платформы (биты)
            if self.vel_r > 0:
                p_top = self.paddle_row - 0.25
                p_bot = self.paddle_row + 0.25
                p_left = self.paddle_col - self.paddle_half_w
                p_right = self.paddle_col + self.paddle_half_w

                if (p_top <= self.ball_r + self.ball_radius <= p_bot + 0.3
                        and p_left - self.ball_radius <= self.ball_c <= p_right + self.ball_radius):
                    offset = (self.ball_c - self.paddle_col) / self.paddle_half_w
                    offset = max(-0.92, min(0.92, offset))
                    bounce_angle = offset * 1.15

                    self.vel_r = -self.ball_speed * math.cos(bounce_angle)
                    self.vel_c = self.ball_speed * math.sin(bounce_angle)
                    self.ball_r = p_top - self.ball_radius
                    events.append(('paddle', int(self.paddle_row), int(self.paddle_col)))

            # 5. Столкновение с кирпичами
            hit_brick = self._check_brick_collision()
            if hit_brick is not None:
                br, bc, destroyed = hit_brick
                events.append(('brick_break' if destroyed else 'brick_hit', br, bc))
                if not self.bricks:
                    self.won = True
                    events.append(('win', br, bc))
                    return events

        return events

    def _check_brick_collision(self) -> tuple[int, int, bool] | None:
        min_r = max(0, int(self.ball_r - self.ball_radius))
        max_r = min(self.rows - 1, int(self.ball_r + self.ball_radius))
        min_c = max(0, int(self.ball_c - self.ball_radius))
        max_c = min(self.cols - 1, int(self.ball_c + self.ball_radius))

        for r in range(min_r, max_r + 1):
            for c in range(min_c, max_c + 1):
                if (r, c) not in self.bricks:
                    continue

                # Клетка (r, c) занимает [r .. r + 1] и [c .. c + 1]
                closest_r = max(float(r), min(self.ball_r, float(r + 1)))
                closest_c = max(float(c), min(self.ball_c, float(c + 1)))
                dist_r = self.ball_r - closest_r
                dist_c = self.ball_c - closest_c

                if dist_r * dist_r + dist_c * dist_c <= self.ball_radius * self.ball_radius:
                    overlap_r = (0.5 + self.ball_radius) - abs(self.ball_r - (r + 0.5))
                    overlap_c = (0.5 + self.ball_radius) - abs(self.ball_c - (c + 0.5))

                    if overlap_r < overlap_c:
                        self.vel_r = -self.vel_r
                    else:
                        self.vel_c = -self.vel_c

                    self.bricks[(r, c)] -= 1
                    destroyed = self.bricks[(r, c)] <= 0
                    if destroyed:
                        del self.bricks[(r, c)]
                        self.score += 20
                    else:
                        self.score += 5
                    return r, c, destroyed
        return None
