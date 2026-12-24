from __future__ import annotations

from kivy.app import App

from backend.kivy.kivy_impl import get_kivy_engine
from input_kit.state import InputState
from ui_kit.game.g3d.scene3d_view import Scene3dView  # при необходимости поправь импорт, если папка 3d через importlib

class Demo3DApp(App):
    def build(self) -> Scene3dView:
        get_kivy_engine()
        view = Scene3dView(
            manifest='scene_3d',
            follow_entity_id='player',
            camera_mode='third_person',
            control_preset='character',
            input_handler=self._on_extra_input,
        )
        # Настраиваем переключение камер по Tab: игрок -> NPC -> свободный полёт
        if view.world is not None:
            player = view.world.entities.get('player')
            hero = view.world.entities.get('hero')
            view.controller.watch_targets = [player, hero, None]
        return view

    @staticmethod
    def _on_extra_input(dt: float, state: InputState) -> None:
        # Дополнительные горячие клавиши демки (например, смена клипов NPC по 1..0)
        pass

if __name__ == '__main__':
    Demo3DApp().run()
