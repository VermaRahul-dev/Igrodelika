from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from kivy.app import App

from backend.kivy.kivy_impl import get_kivy_engine
from game_kit.world.collision_resolver import CollisionEvent
from game_kit.world.protocols import WorldEvent
from input_kit.state import InputState
from ui_kit.game.g2d.scene2d_view import Scene2dView

@dataclass(frozen=True, kw_only=True)
class GemCollectedEvent(WorldEvent):
    gem: Any
    points: int

@dataclass(frozen=True, kw_only=True)
class LevelCompletedEvent(WorldEvent):
    total_score: int

class PlatformerDemoApp(App):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.view: Scene2dView | None = None
        self.score: int = 0
        self.completed: bool = False

    def build(self) -> Scene2dView:
        get_kivy_engine()
        self.view = Scene2dView(
            manifest='platformer',
            follow_entity_id='player',
            control_preset='platformer',
            input_handler=self._on_tick,
        )
        self.view.controller.move_speed = 290.0
        self.view.controller.sprint_speed = 430.0
        self.view.controller.jump_impulse = 560.0

        world = self.view.world
        world.on_collision(self._on_collision)
        world.on(GemCollectedEvent, self._handle_gem_collected)
        world.on(LevelCompletedEvent, self._handle_level_completed)

        print(
            '\n[2D Platformer Controls]\n'
            '  A / D (← / →) : Бег влево / вправо (Shift — ускорение)\n'
            '  Space / W / ↑ : Прыжок\n'
            '  F1            : Показать / скрыть коллайдеры\n'
            '  R             : Вернуться на старт\n'
        )
        return self.view

    def _on_collision(self, ev: CollisionEvent) -> None:
        if self.view is None:
            return
        a, b = ev.entity_a, ev.entity_b
        if a is None or b is None or a.destroyed or b.destroyed:
            return

        world = self.view.world
        kinds = {a.kind, b.kind}
        if 'hero' in kinds and 'gem' in kinds:
            gem = a if a.kind == 'gem' else b
            world.emit_event(GemCollectedEvent(gem=gem, points=int(gem.props.get('score', 100))))
        elif 'hero' in kinds and 'goal_portal' in kinds and not self.completed:
            world.emit_event(LevelCompletedEvent(total_score=self.score))

    def _handle_gem_collected(self, ev: GemCollectedEvent) -> None:
        if ev.gem is not None and not ev.gem.destroyed:
            ev.gem.destroy()
            self.score += ev.points
            self.title = f'2D Platformer — Score: {self.score}'

    def _handle_level_completed(self, ev: LevelCompletedEvent) -> None:
        self.completed = True
        self.title = f'2D Platformer — LEVEL COMPLETE! Final Score: {ev.total_score}'
        print(f'[Platformer] Уровень пройден! Счёт: {ev.total_score}')

    def _on_tick(self, _dt: float, state: InputState) -> None:
        if self.view is None:
            return
        world = self.view.world

        if state.is_key_just_pressed('f1'):
            world.debug_colliders = not world.debug_colliders

        player = world.entities.get('player')
        if player is not None and not player.destroyed:
            if state.is_key_just_pressed('r'):
                player.x, player.y = 0.0, 0.0
                self.completed = False
                if player.rigid_body is not None:
                    player.rigid_body.speed_x = 0.0
                    player.rigid_body.speed_y = 0.0

if __name__ == '__main__':
    PlatformerDemoApp().run()
