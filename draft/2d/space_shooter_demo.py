from __future__ import annotations

import random
from kivy.app import App

from backend.kivy.kivy_impl import get_kivy_engine
from game_kit.world.collision_resolver import CollisionEvent
from input_kit.state import InputState
from ui_kit.game.g2d.scene2d_view import Scene2dView


class SpaceShooterDemoApp(App):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.view: Scene2dView | None = None
        self.spawn_timer: float = 0.0
        self.score: int = 0

    def build(self) -> Scene2dView:
        get_kivy_engine()
        self.view = Scene2dView(
            manifest='space_shooter',
            follow_entity_id='player',
            control_preset='shooter',
            on_shoot=self._on_gallery_click,
            input_handler=self._on_extra_input,
        )
        self.view.controller.on_fire = self._fire_laser
        self.view.world.on_collision(self._on_collision)

        print(
            '\n[SpaceShooter2D Controls]\n'
            '  WASD / Стрелки : Полёт корабля (Shift — ускорение)\n'
            '  Space / J / ЛКМ: Выстрел лазером (или сбить НЛО кликом как в Duck Hunt)\n'
            '  P              : Вселиться / выселиться из корабля (possess / unpossess)\n'
            '  F1             : Показать / скрыть 2D-коллайдеры\n'
        )
        return self.view

    def _fire_laser(self, world, actor, _target_xy) -> None:
        bolt = world.spawn_entity('laser_bolt', position=[actor.x, actor.y + 30.0])
        if bolt is not None and bolt.rigid_body is not None:
            bolt.rigid_body.speed_y = 680.0

    def _on_gallery_click(self, _lx: float, _ly: float, hits: list) -> None:
        for ent in hits:
            if getattr(ent, 'team', None) == 'enemy' and not ent.destroyed:
                self._destroy_enemy(ent)
                break

    def _destroy_enemy(self, enemy) -> None:
        if self.view is None or enemy.destroyed:
            return
        world = self.view.world
        ex, ey = enemy.x, enemy.y
        enemy.destroy()
        world.spawn_entity('explosion', position=[ex, ey])
        if world.active_camera is not None:
            world.active_camera.shake(intensity=7.0, duration=0.18)
        self.score += 100
        self.title = f'2D Space Shooter — Score: {self.score}'

    def _on_collision(self, ev: CollisionEvent) -> None:
        a, b = ev.entity_a, ev.entity_b
        if a is None or b is None or a.destroyed or b.destroyed:
            return
        if {a.kind, b.kind} == {'laser_bolt', 'enemy_ufo'}:
            bolt = a if a.kind == 'laser_bolt' else b
            ufo = b if a.kind == 'laser_bolt' else a
            bolt.destroy()
            self._destroy_enemy(ufo)

    def _on_extra_input(self, dt: float, state: InputState) -> None:
        if self.view is None:
            return
        world = self.view.world

        if state.is_key_just_pressed('f1'):
            world.debug_colliders = not world.debug_colliders

        if state.is_key_just_pressed('p'):
            player = world.entities.get('player')
            if self.view.controller.actor is not None:
                self.view.controller.unpossess(world)
                print('[2D] Режим наблюдателя (unpossess)')
            elif player is not None:
                self.view.controller.possess(world, player, preset='shooter', attach_camera=False)
                print('[2D] Управление кораблём (possess)')

        player = world.entities.get('player')
        if player is not None and not player.destroyed:
            hw = max(100.0, self.view.width * 0.5 - 32.0)
            hh = max(100.0, self.view.height * 0.5 - 32.0)
            player.x = max(-hw, min(hw, player.x))
            player.y = max(-hh, min(hh, player.y))

        self.spawn_timer -= dt
        if self.spawn_timer <= 0.0:
            self.spawn_timer = 0.85
            hw = max(120.0, self.view.width * 0.5 - 40.0)
            hh = max(120.0, self.view.height * 0.5 + 30.0)
            ufo = world.spawn_entity('enemy_ufo', position=[random.uniform(-hw, hw), hh])
            if ufo is not None and ufo.rigid_body is not None:
                ufo.rigid_body.speed_y = -random.uniform(110.0, 190.0)
                ufo.rigid_body.speed_x = random.uniform(-55.0, 55.0)

        min_y = -self.view.height * 0.5 - 60.0
        for ent in list(world.entities):
            if ent.kind == 'enemy_ufo' and ent.y < min_y:
                ent.destroy()


if __name__ == '__main__':
    SpaceShooterDemoApp().run()
