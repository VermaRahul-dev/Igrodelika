from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Any

from kivy.app import App

from backend.kivy.kivy_impl import get_kivy_engine
from game_kit.world.collision_resolver import CollisionEvent
from game_kit.world.protocols import WorldEvent
from input_kit.state import InputState
from ui_kit.game.g2d.scene2d_view import Scene2dView


@dataclass(frozen=True, kw_only=True)
class AsteroidHitEvent(WorldEvent):
    """Событие попадания лазера в астероид."""

    asteroid: Any
    laser: Any


@dataclass(frozen=True, kw_only=True)
class ShipCrashedEvent(WorldEvent):
    """Событие гибели корабля (столкновение с астероидом или вылет за пределы экрана)."""

    ship: Any
    reason: str = 'collision'


class AsteroidsDemoApp(App):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.view: Scene2dView | None = None
        self.score: int = 0
        self.fire_cd: float = 0.0
        self.wave_timer: float = 4.0

    def build(self) -> Scene2dView:
        get_kivy_engine()
        self.view = Scene2dView(
            manifest='asteroids',
            follow_entity_id=None,
            control_preset='gallery',
            on_shoot=self._on_click,
            input_handler=self._on_tick,
        )

        world = self.view.world
        world.on_collision(self._on_collision)
        world.on(AsteroidHitEvent, self._handle_asteroid_hit)
        world.on(ShipCrashedEvent, self._handle_ship_crashed)

        self._spawn_wave(5)

        print(
            '\n[Asteroids 2D Controls]\n'
            '  W / Up         : Включить постоянный ход вперёд\n'
            '  S / Down       : Выключить двигатель и остановиться\n'
            '  A / D (← / →)  : Поворот корабля (вектор движения поворачивается вместе с носом)\n'
            '  Space / ЛКМ    : Выстрел лазером\n'
            '  F1             : Показать / скрыть 2D-коллайдеры\n'
            '  R              : Перезапуск корабля в центр\n'
        )
        return self.view

    @staticmethod
    def _heading_vec(angle_deg: float) -> tuple[float, float]:
        # В иконке mdi:navigation нос смотрит вверх (angle = 0 -> (0, 1))
        rad = math.radians(angle_deg)
        return (-math.sin(rad), math.cos(rad))

    def _arena_half_extents(self) -> tuple[float, float]:
        if self.view is None or self.view.width <= 120 or self.view.height <= 120:
            return (460.0, 320.0)
        return (self.view.width * 0.5, self.view.height * 0.5)

    def _spawn_wave(self, count: int) -> None:
        if self.view is None:
            return
        world = self.view.world
        hw, hh = self._arena_half_extents()

        for _ in range(count):
            # Спавн по периметру внутри экрана, подальше от центра
            if random.choice((True, False)):
                sx = random.choice((-1.0, 1.0)) * (hw - 48.0)
                sy = random.uniform(-hh + 48.0, hh - 48.0)
            else:
                sx = random.uniform(-hw + 48.0, hw - 48.0)
                sy = random.choice((-1.0, 1.0)) * (hh - 48.0)

            ast = world.spawn_entity('asteroid_large', position=[sx, sy], angle=random.uniform(0.0, 360.0))
            if ast is not None and ast.rigid_body is not None:
                v_ang = random.uniform(0.0, 2.0 * math.pi)
                spd = random.uniform(60.0, 115.0)
                ast.rigid_body.speed_x = math.cos(v_ang) * spd
                ast.rigid_body.speed_y = math.sin(v_ang) * spd
                ast.props['spin'] = random.uniform(-65.0, 65.0)

    def _fire_laser(self) -> 'None':
        if self.view is None or self.fire_cd != 0.0:
            return
        world = self.view.world
        ship = world.entities.get('player')
        if ship is None or ship.destroyed:
            return

        self.fire_cd = 0.16
        fx, fy = self._heading_vec(ship.angle)
        bolt = world.spawn_entity(
            'laser',
            position=[ship.x + fx * 26.0, ship.y + fy * 26.0],
            angle=ship.angle,
        )
        if bolt is not None and bolt.rigid_body is not None:
            bolt.rigid_body.speed_x = fx * 680.0
            bolt.rigid_body.speed_y = fy * 680.0

    def _on_click(self, _lx: float, _ly: float, _hits: list) -> 'None':
        self._fire_laser()

    # ------------------------------------------------------------------ #
    #  Collision & World Event Handlers
    # ------------------------------------------------------------------ #

    def _on_collision(self, ev: CollisionEvent) -> None:
        if self.view is None:
            return
        a, b = ev.entity_a, ev.entity_b
        if a is None or b is None or a.destroyed or b.destroyed:
            return

        world = self.view.world
        kinds = {a.kind, b.kind}
        if 'laser' in kinds and ('asteroid_large' in kinds or 'asteroid_small' in kinds):
            bolt = a if a.kind == 'laser' else b
            ast = b if a.kind == 'laser' else a
            world.emit_event(AsteroidHitEvent(asteroid=ast, laser=bolt))
        elif 'ship' in kinds and ('asteroid_large' in kinds or 'asteroid_small' in kinds):
            ship = a if a.kind == 'ship' else b
            world.emit_event(ShipCrashedEvent(ship=ship, reason='asteroid'))

    def _handle_asteroid_hit(self, ev: AsteroidHitEvent) -> None:
        if self.view is None:
            return
        world = self.view.world
        ast = ev.asteroid
        bolt = ev.laser

        if bolt is not None and not bolt.destroyed:
            bolt.destroy()
        if ast is None or ast.destroyed:
            return

        ax, ay = ast.x, ast.y
        tier = int(ast.props.get('size_tier', 1))
        self.score += int(ast.props.get('score', 50))
        self.title = f'Asteroids 2D — Score: {self.score}'

        ast.destroy()
        world.spawn_entity('explosion', position=[ax, ay])

        if tier >= 2:
            for _ in range(2):
                small = world.spawn_entity(
                    'asteroid_small',
                    position=[ax + random.uniform(-14.0, 14.0), ay + random.uniform(-14.0, 14.0)],
                    angle=random.uniform(0.0, 360.0),
                )
                if small is not None and small.rigid_body is not None:
                    v_ang = random.uniform(0.0, 2.0 * math.pi)
                    spd = random.uniform(100.0, 160.0)
                    small.rigid_body.speed_x = math.cos(v_ang) * spd
                    small.rigid_body.speed_y = math.sin(v_ang) * spd
                    small.props['spin'] = random.uniform(-120.0, 120.0)

    def _handle_ship_crashed(self, ev: ShipCrashedEvent) -> None:
        if self.view is None:
            return
        ship = ev.ship
        if ship is None or ship.destroyed:
            return

        world = self.view.world
        world.spawn_entity('explosion', position=[ship.x, ship.y])
        ship.props['thrust_on'] = False
        ship.x, ship.y, ship.angle = 0.0, 0.0, 0.0
        if ship.rigid_body is not None:
            ship.rigid_body.speed_x = 0.0
            ship.rigid_body.speed_y = 0.0

    # ------------------------------------------------------------------ #
    #  Boundary & Per-Tick Logic
    # ------------------------------------------------------------------ #

    def _bounce_off_edges(self, ent) -> None:
        hw, hh = self._arena_half_extents()
        rad = float(getattr(ent, 'width', 40.0)) * 0.45
        rb = ent.rigid_body
        if rb is None:
            return

        if ent.x - rad < -hw:
            ent.x = -hw + rad
            rb.speed_x = abs(rb.speed_x)
        elif ent.x + rad > hw:
            ent.x = hw - rad
            rb.speed_x = -abs(rb.speed_x)

        if ent.y - rad < -hh:
            ent.y = -hh + rad
            rb.speed_y = abs(rb.speed_y)
        elif ent.y + rad > hh:
            ent.y = hh - rad
            rb.speed_y = -abs(rb.speed_y)

    def _on_tick(self, dt: float, state: InputState) -> None:
        if self.view is None:
            return
        world = self.view.world
        self.fire_cd = max(0.0, self.fire_cd - dt)

        # Камера строго неподвижна в центре экрана
        if world.active_camera is not None:
            world.active_camera.x = 0.0
            world.active_camera.y = 0.0
            world.active_camera.shake_offset = (0.0, 0.0)

        if state.is_key_just_pressed('f1'):
            world.debug_colliders = not world.debug_colliders

        hw, hh = self._arena_half_extents()
        ship = world.entities.get('player')
        if ship is not None and not ship.destroyed:
            if state.is_key_just_pressed('r'):
                ship.x, ship.y, ship.angle = 0.0, 0.0, 0.0
                ship.props['thrust_on'] = False
                if ship.rigid_body is not None:
                    ship.rigid_body.speed_x = 0.0
                    ship.rigid_body.speed_y = 0.0

            # 1. Включение / выключение постоянного хода вперёд
            if state.is_key_down('w') or state.is_key_down('up'):
                ship.props['thrust_on'] = True
            elif state.is_key_down('s') or state.is_key_down('down'):
                ship.props['thrust_on'] = False

            # 2. Поворот корабля влево / вправо
            turn_spd = float(ship.props.get('turn_speed', 195.0))
            if state.is_key_down('a') or state.is_key_down('left'):
                ship.angle = (ship.angle + turn_spd * dt) % 360.0
            if state.is_key_down('d') or state.is_key_down('right'):
                ship.angle = (ship.angle - turn_spd * dt) % 360.0

            # 3. Поддержание скорости по текущему направлению носа
            rb = ship.rigid_body
            if rb is not None and ship.props.get('thrust_on', False):
                cruise = float(ship.props.get('cruise_speed', 250.0))
                if state.is_key_down('shift'):
                    cruise *= 1.55
                fx, fy = self._heading_vec(ship.angle)
                rb.speed_x = fx * cruise
                rb.speed_y = fy * cruise

            if state.is_key_down('space'):
                self._fire_laser()

            # 4. Если корабль полностью улетел за край экрана — взрыв и респавн в центре
            ship_half = float(ship.width) * 0.5
            if abs(ship.x) > hw + ship_half or abs(ship.y) > hh + ship_half:
                world.emit_event(ShipCrashedEvent(ship=ship, reason='out_of_bounds'))

        # Вращение и отскок астероидов от границ экрана
        active_asteroids = 0
        for ent in list(world.entities):
            if ent.destroyed:
                continue
            if ent.kind in ('asteroid_large', 'asteroid_small'):
                active_asteroids += 1
                ent.angle = (ent.angle + float(ent.props.get('spin', 0.0)) * dt) % 360.0
                self._bounce_off_edges(ent)

        # Периодический спавн новых астероидов (или сразу, если экран зачищен)
        self.wave_timer -= dt
        if active_asteroids == 0 or (self.wave_timer <= 0.0 and active_asteroids < 10):
            self.wave_timer = 5.5
            self._spawn_wave(3 if active_asteroids > 0 else 5)


if __name__ == '__main__':
    AsteroidsDemoApp().run()
