from __future__ import annotations

from dataclasses import dataclass
import math
import random

from math_kit.geometry2d import collide_circle_aabb, reflect_vector

BONUS_TYPES: tuple[str, ...] = ('wide', 'sticky', 'laser', 'multi')


@dataclass
class BallState:
    uid: int
    r: float
    c: float
    vel_r: float = 0.0
    vel_c: float = 0.0
    stuck_offset: float | None = 0.0  # None — в полёте, float — смещение от центра биты


@dataclass
class BonusDrop:
    uid: int
    r: float
    c: float
    kind: str


@dataclass
class LaserBolt:
    uid: int
    r: float
    c: float


class ArkanoidCore:
    """Чистая модель логики Арканоида с бонусами (wide, sticky, laser, multi)."""

    BONUS_DURATION: float = 15.0
    BASE_PADDLE_HALF_W: float = 1.5
    WIDE_PADDLE_HALF_W: float = 2.25

    def __init__(self, rows: int = 18, cols: int = 12) -> None:
        self.rows = rows
        self.cols = cols

        self.bricks: dict[tuple[int, int], int] = {}

        # Платформа (бита)
        self.paddle_row: float = float(rows - 1.5)
        self.paddle_col: float = cols / 2.0
        self.paddle_half_w: float = self.BASE_PADDLE_HALF_W
        self.paddle_half_h: float = 0.20

        # Мячи, падающие капсулы и лазерные выстрелы
        self.ball_radius: float = 0.32
        self.ball_speed: float = 9.5
        self.balls: list[BallState] = []
        self.drops: list[BonusDrop] = []
        self.lasers: list[LaserBolt] = []

        # Активные таймеры бонусов: {'wide': sec, 'sticky': sec, 'laser': sec}
        self.active_timers: dict[str, float] = {}
        self._laser_cooldown: float = 0.0
        self._entity_seq: int = 0

        self.score: int = 0
        self.lives: int = 3
        self.game_over: bool = False
        self.won: bool = False
        self.reset()

    def _next_uid(self) -> int:
        self._entity_seq += 1
        return self._entity_seq

    @property
    def has_launched_balls(self) -> bool:
        return any(b.stuck_offset is None for b in self.balls)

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
        self._reset_ball_and_effects()

    def _reset_ball_and_effects(self) -> None:
        self.active_timers.clear()
        self.drops.clear()
        self.lasers.clear()
        self._laser_cooldown = 0.0
        self.paddle_half_w = self.BASE_PADDLE_HALF_W
        self.paddle_col = self.cols / 2.0

        start_r = self.paddle_row - self.paddle_half_h - self.ball_radius
        self.balls = [
            BallState(
                uid=self._next_uid(),
                r=start_r,
                c=self.paddle_col,
                vel_r=0.0,
                vel_c=0.0,
                stuck_offset=0.0,
            )
        ]

    def move_paddle_to(self, target_col: float) -> None:
        min_c = self.paddle_half_w
        max_c = self.cols - self.paddle_half_w
        self.paddle_col = max(min_c, min(max_c, target_col))

        for ball in self.balls:
            if ball.stuck_offset is not None:
                ball.c = self.paddle_col + ball.stuck_offset

    def launch_or_fire(self) -> str:
        """Запускает приклеенные мячи или стреляет лазером. Возвращает 'launch' | 'laser' | ''."""
        if self.game_over or self.won:
            return ''

        # 1. Если есть мячи на бите — запускаем их
        stuck_balls = [b for b in self.balls if b.stuck_offset is not None]
        if stuck_balls:
            for ball in stuck_balls:
                if abs(ball.stuck_offset or 0.0) < 1e-3:
                    angle = random.uniform(-0.40, 0.40)
                else:
                    offset = max(-0.90, min(0.90, (ball.stuck_offset or 0.0) / self.paddle_half_w))
                    angle = offset * 1.12
                ball.vel_r = -self.ball_speed * math.cos(angle)
                ball.vel_c = self.ball_speed * math.sin(angle)
                ball.stuck_offset = None
            return 'launch'

        # 2. Если активен бонус лазера — делаем парный залп
        if 'laser' in self.active_timers and self._laser_cooldown <= 0.0:
            self._laser_cooldown = 0.26
            bolt_r = self.paddle_row - self.paddle_half_h - 0.15
            offset_x = self.paddle_half_w - 0.25
            self.lasers.append(LaserBolt(uid=self._next_uid(), r=bolt_r, c=self.paddle_col - offset_x))
            self.lasers.append(LaserBolt(uid=self._next_uid(), r=bolt_r, c=self.paddle_col + offset_x))
            return 'laser'

        return ''


    def step(self, dt: float) -> list[tuple[str, int, int]]:
        """Обновляет таймеры бонусов, лазеры, капсулы и физику всех мячей."""
        events: list[tuple[str, int, int]] = []
        if self.game_over or self.won:
            return events

        dt_clamped = min(dt, 0.033)
        self._update_timers(dt_clamped)
        self._update_lasers(dt_clamped, events)
        if self.won:
            return events

        self._update_drops(dt_clamped, events)

        if not self.has_launched_balls:
            return events

        sub_steps = 4
        sub_dt = dt_clamped / sub_steps

        for _ in range(sub_steps):
            lost_balls: list[BallState] = []

            for ball in self.balls:
                if ball.stuck_offset is not None:
                    continue

                ball.r += ball.vel_r * sub_dt
                ball.c += ball.vel_c * sub_dt

                # 1. Левая и правая стены
                if ball.c - self.ball_radius <= 0.0:
                    ball.c = self.ball_radius
                    ball.vel_c = abs(ball.vel_c)
                elif ball.c + self.ball_radius >= self.cols:
                    ball.c = self.cols - self.ball_radius
                    ball.vel_c = -abs(ball.vel_c)

                # 2. Потолок
                if ball.r - self.ball_radius <= 0.0:
                    ball.r = self.ball_radius
                    ball.vel_r = abs(ball.vel_r)

                # 3. Падение вниз
                if ball.r - self.ball_radius >= self.rows:
                    lost_balls.append(ball)
                    continue

                # 4. Коллизия мяча с битой (AABB)
                hit_p, nx, ny, pen = collide_circle_aabb(
                    ball.c,
                    ball.r,
                    self.ball_radius,
                    self.paddle_col - self.paddle_half_w,
                    self.paddle_row - self.paddle_half_h,
                    self.paddle_col + self.paddle_half_w,
                    self.paddle_row + self.paddle_half_h,
                )
                if hit_p:
                    ball.c += nx * pen
                    ball.r += ny * pen

                    if ball.vel_r > 0:
                        if 'sticky' in self.active_timers:
                            # Приклеиваем мяч к бите
                            raw_off = ball.c - self.paddle_col
                            max_off = max(0.2, self.paddle_half_w - self.ball_radius)
                            ball.stuck_offset = max(-max_off, min(max_off, raw_off))
                            ball.r = self.paddle_row - self.paddle_half_h - self.ball_radius
                            ball.vel_r = 0.0
                            ball.vel_c = 0.0
                            events.append(('sticky_catch', int(self.paddle_row), int(self.paddle_col)))
                        else:
                            offset = (ball.c - self.paddle_col) / self.paddle_half_w
                            offset = max(-0.90, min(0.90, offset))
                            bounce_angle = offset * 1.12
                            ball.vel_r = -self.ball_speed * math.cos(bounce_angle)
                            ball.vel_c = self.ball_speed * math.sin(bounce_angle)
                            events.append(('paddle', int(self.paddle_row), int(self.paddle_col)))

                # 5. Коллизия мяча с кирпичами
                hit_brick = self._check_ball_brick_collision(ball)
                if hit_brick is not None:
                    br, bc, destroyed = hit_brick
                    events.append(('brick_break' if destroyed else 'brick_hit', br, bc))
                    if not self.bricks:
                        self.won = True
                        events.append(('win', br, bc))
                        return events

            # Удаляем упавшие мячи
            for b in lost_balls:
                miss_c = int(max(0, min(self.cols - 1, b.c)))
                self.balls.remove(b)
                if not self.balls:
                    events.append(('miss', self.rows - 1, miss_c))
                    self.lives -= 1
                    if self.lives <= 0:
                        self.lives = 0
                        self.game_over = True
                        events.append(('over', self.rows - 1, miss_c))
                    else:
                        self._reset_ball_and_effects()
                    return events

        return events
    # ------------------------------------------------------------------ #
    #  Внутренние методы бонусов и коллизий
    # ------------------------------------------------------------------ #

    def _update_timers(self, dt: float) -> None:
        self._laser_cooldown = max(0.0, self._laser_cooldown - dt)
        if not self.active_timers:
            return

        expired: list[str] = []
        for kind in list(self.active_timers.keys()):
            self.active_timers[kind] -= dt
            if self.active_timers[kind] <= 0.0:
                expired.append(kind)

        for kind in expired:
            del self.active_timers[kind]
            if kind == 'wide':
                self.paddle_half_w = self.BASE_PADDLE_HALF_W
                self.move_paddle_to(self.paddle_col)
            elif kind == 'sticky':
                self.launch_or_fire()

    def _update_lasers(self, dt: float, events: list[tuple[str, int, int]]) -> None:
        if not self.lasers:
            return

        laser_speed = 18.0
        remaining: list[LaserBolt] = []

        for bolt in self.lasers:
            bolt.r -= laser_speed * dt
            if bolt.r < 0.0:
                continue

            br = int(math.floor(bolt.r))
            bc = int(math.floor(bolt.c))
            if (br, bc) in self.bricks:
                destroyed = self._damage_brick(br, bc)
                events.append(('brick_break' if destroyed else 'brick_hit', br, bc))
                if not self.bricks:
                    self.won = True
                    events.append(('win', br, bc))
                    self.lasers.clear()
                    return
                continue

            remaining.append(bolt)

        self.lasers = remaining

    def _update_drops(self, dt: float, events: list[tuple[str, int, int]]) -> None:
        if not self.drops:
            return

        drop_speed = 4.2
        drop_half = 0.35
        remaining: list[BonusDrop] = []

        p_top = self.paddle_row - self.paddle_half_h
        p_bot = self.paddle_row + self.paddle_half_h
        p_left = self.paddle_col - self.paddle_half_w
        p_right = self.paddle_col + self.paddle_half_w

        for drop in self.drops:
            drop.r += drop_speed * dt
            if drop.r - drop_half > self.rows:
                continue

            caught = (
                drop.r + drop_half >= p_top
                and drop.r - drop_half <= p_bot
                and drop.c + drop_half >= p_left
                and drop.c - drop_half <= p_right
            )
            if caught:
                self._apply_bonus(drop.kind)
                events.append(('bonus_catch', int(self.paddle_row), int(self.paddle_col)))
                continue

            remaining.append(drop)

        self.drops = remaining

    def _apply_bonus(self, kind: str) -> None:
        self.score += 30
        if kind == 'wide':
            self.active_timers['wide'] = self.BONUS_DURATION
            self.paddle_half_w = self.WIDE_PADDLE_HALF_W
            self.move_paddle_to(self.paddle_col)
        elif kind == 'sticky':
            self.active_timers['sticky'] = self.BONUS_DURATION
        elif kind == 'laser':
            self.active_timers['laser'] = self.BONUS_DURATION
        elif kind == 'multi':
            if not self.balls:
                return
            if not self.has_launched_balls:
                self.launch_or_fire()
            source = next((b for b in self.balls if b.stuck_offset is None), self.balls[0])
            while len(self.balls) < 3:
                spread = -0.38 if len(self.balls) == 1 else 0.38
                base_angle = math.atan2(source.vel_c, -source.vel_r) + spread
                base_angle = max(-1.15, min(1.15, base_angle))
                self.balls.append(
                    BallState(
                        uid=self._next_uid(),
                        r=source.r,
                        c=source.c,
                        vel_r=-self.ball_speed * math.cos(base_angle),
                        vel_c=self.ball_speed * math.sin(base_angle),
                        stuck_offset=None,
                    )
                )

    def _damage_brick(self, r: int, c: int) -> bool:
        self.bricks[(r, c)] -= 1
        if self.bricks[(r, c)] <= 0:
            del self.bricks[(r, c)]
            self.score += 20
            if random.random() < 0.30 and len(self.drops) < 3:
                self.drops.append(
                    BonusDrop(
                        uid=self._next_uid(),
                        r=r + 0.5,
                        c=c + 0.5,
                        kind=random.choice(BONUS_TYPES),
                    )
                )
            return True
        self.score += 5
        return False

    def _check_ball_brick_collision(self, ball: BallState) -> tuple[int, int, bool] | None:
        min_r = max(0, int(math.floor(ball.r - self.ball_radius)))
        max_r = min(self.rows - 1, int(math.floor(ball.r + self.ball_radius)))
        min_c = max(0, int(math.floor(ball.c - self.ball_radius)))
        max_c = min(self.cols - 1, int(math.floor(ball.c + self.ball_radius)))

        best_hit: tuple[int, int, float, float, float] | None = None

        for r in range(min_r, max_r + 1):
            for c in range(min_c, max_c + 1):
                if (r, c) not in self.bricks:
                    continue

                hit, nx, ny, pen = collide_circle_aabb(
                    ball.c,
                    ball.r,
                    self.ball_radius,
                    float(c),
                    float(r),
                    float(c + 1),
                    float(r + 1),
                )
                if hit and (best_hit is None or pen > best_hit[4]):
                    best_hit = (r, c, nx, ny, pen)

        if best_hit is None:
            return None

        r, c, nx, ny, pen = best_hit
        ball.c += nx * pen
        ball.r += ny * pen
        ball.vel_c, ball.vel_r = reflect_vector(ball.vel_c, ball.vel_r, nx, ny)

        cur_speed = math.hypot(ball.vel_c, ball.vel_r)
        if cur_speed > 1e-5:
            scale = self.ball_speed / cur_speed
            ball.vel_c *= scale
            ball.vel_r *= scale

        destroyed = self._damage_brick(r, c)
        return r, c, destroyed
