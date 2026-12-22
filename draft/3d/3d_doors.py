from __future__ import annotations

from kivy.app import App

from backend.kivy.kivy_impl import get_kivy_engine
from game_kit.worlds.world3d.door3d import Door3D
from input_kit.state import InputState
from ui_kit.game.g3d.scene3d_view import Scene3dView

class Doors3DApp(App):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.peek_mode: bool = False
        self._shift_was_down: bool = False
        self._shift_used_for_run: bool = False
        self.view: Scene3dView | None = None

    def build(self) -> Scene3dView:
        get_kivy_engine()
        self.view = Scene3dView(
            manifest='doors_test',
            follow_entity_id='player',
            camera_mode='third_person',
            control_preset='character',
            input_handler=self._on_input,
        )
        return self.view

    def _find_nearest_door(self, max_dist: float = 2.8) -> Door3D | None:
        if self.view is None or self.view.world is None:
            return None
        player = self.view.world.entities.get('player')
        if player is None:
            return None
        px, py, pz = float(player.x), float(player.y), float(player.z)
        best: Door3D | None = None
        best_d2 = max_dist * max_dist
        for ent in self.view.world.entities:
            if isinstance(ent, Door3D) and not ent.destroyed:
                ax, ay, az = ent.anchor_pos
                d2 = (ax - px) ** 2 + (az - pz) ** 2
                if d2 <= best_d2 and abs(ay - py) <= ent.door_height:
                    best_d2 = d2
                    best = ent
        return best

    def _on_input(self, dt: float, inp: InputState) -> None:
        if self.view is None or self.view.world is None:
            return

        shift_held = any(inp.is_key_down(k) for k in ('shift', 'lshift', 'rshift'))
        moving = any(inp.is_key_down(k) for k in ('w', 'a', 's', 'd', 'up', 'down', 'left', 'right'))
        if shift_held and not self._shift_was_down:
            self._shift_used_for_run = False
        elif shift_held and moving:
            self._shift_used_for_run = True
        elif not shift_held and self._shift_was_down:
            if not self._shift_used_for_run:
                self.peek_mode = not self.peek_mode
                lbl = 'ПРИОТКРЫТИЕ (55%)' if self.peek_mode else 'ПОЛНОЕ ОТКРЫТИЕ (100%)'
                print(f'[3D Doors] Режим дверей: {lbl}')
            self._shift_used_for_run = False
        self._shift_was_down = shift_held

        if inp.is_key_just_pressed('e') and self.peek_mode:
            door = self._find_nearest_door()
            if door is not None:
                # Компенсируем стандартный toggle контроллера и ставим peek_ratio=0.55
                door.interact(peek=True, peek_ratio=0.55)

if __name__ == '__main__':
    Doors3DApp().run()
