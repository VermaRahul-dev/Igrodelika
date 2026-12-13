from __future__ import annotations

from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window

from asset_kit.factories.model_factory import ModelFactory
from asset_kit.manager.asset_manager import AssetManager
from game_kit.worlds.world3d import GameObject3D, World3D
from ui_kit.game.world3d_view import World3DView


UV_SCALE_WALL = 0.5
UV_SCALE_FLOOR = 0.5
UV_SCALE_CEILING = 0.5


def build_rooms_geometry(assets: AssetManager, view: World3DView) -> None:
    """Build two connected rooms using ModelFactory and register them as static scene geometry."""
    H, W, D = 3.0, 8.0, 6.0
    DOOR_W, DOOR_H = 2.4, 2.2

    def load_rep(name: str):
        tex = assets.load_texture(name)
        if tex is not None:
            tex.set_wrap("repeat")
        return tex

    wall_tex = load_rep("brick")
    floor_tex = load_rep("wood")
    ceil_tex = load_rep("metal")

    white = (1.0, 1.0, 1.0, 1.0)
    floor_color = white if floor_tex else (0.45, 0.45, 0.48, 1.0)
    ceil_color = white if ceil_tex else (0.88, 0.85, 0.78, 1.0)
    wall_color = white if wall_tex else (0.42, 0.25, 0.14, 1.0)

    floor_m = ModelFactory.plane(
        W, D, axis="xz", uv_scale=UV_SCALE_FLOOR, texture=floor_tex, color=floor_color
    )
    ceil_m = ModelFactory.plane(
        W, D, axis="xz", uv_scale=UV_SCALE_CEILING, texture=ceil_tex, color=ceil_color
    )
    end_wall = ModelFactory.plane(
        W, H, axis="xy", uv_scale=UV_SCALE_WALL, texture=wall_tex, color=wall_color
    )
    side_wall = ModelFactory.plane(
        D, H, axis="zy", uv_scale=UV_SCALE_WALL, texture=wall_tex, color=wall_color
    )
    door_wall = ModelFactory.wall_with_door(
        W,
        H,
        door_width=DOOR_W,
        door_height=DOOR_H,
        uv_scale=UV_SCALE_WALL,
        texture=wall_tex,
        color=wall_color,
    )

    # Room 1 (Z: 0..+6)
    view.renderer.add_static_model(floor_m, pos=(0.0, 0.0, 3.0))
    view.renderer.add_static_model(ceil_m, pos=(0.0, H, 3.0))
    view.renderer.add_static_model(end_wall, pos=(0.0, H * 0.5, 6.0))
    view.renderer.add_static_model(side_wall, pos=(-W * 0.5, H * 0.5, 3.0))
    view.renderer.add_static_model(side_wall, pos=(W * 0.5, H * 0.5, 3.0))

    # Partition with doorway (Z = 0)
    view.renderer.add_static_model(door_wall, pos=(0.0, H * 0.5, 0.0))

    # Room 2 (Z: -6..0)
    view.renderer.add_static_model(floor_m, pos=(0.0, 0.0, -3.0))
    view.renderer.add_static_model(ceil_m, pos=(0.0, H, -3.0))
    view.renderer.add_static_model(end_wall, pos=(0.0, H * 0.5, -6.0))
    view.renderer.add_static_model(side_wall, pos=(-W * 0.5, H * 0.5, -3.0))
    view.renderer.add_static_model(side_wall, pos=(W * 0.5, H * 0.5, -3.0))


class Demo3DApp(App):
    def build(self):
        assets = AssetManager.default()
        assets.prepend_paths(Path(__file__).resolve().parent)

        world = World3D()
        world_spec = assets.load_world_bundle("room3d")
        world.build(world_spec)

        view = World3DView(world=world, assets=assets)
        build_rooms_geometry(assets, view)
        view.renderer.rebuild()

        hero = world.entities.get("hero")
        if isinstance(hero, GameObject3D) and hero.clip_names:
            mode = "GPU" if hero.is_skinned_gpu else "CPU"
            print(f"[3D Demo] Персонаж загружен ({mode}). Анимации (1..0): {hero.clip_names}")

        def on_key_down(_window, key, *_args):
            if not isinstance(hero, GameObject3D) or not hero.clip_names:
                return
            idx = (key - 49) if 49 <= key <= 57 else (9 if key == 48 else -1)
            if 0 <= idx < len(hero.clip_names):
                clip = hero.clip_names[idx]
                hero.play_clip(clip)
                print(f"[3D Demo] Анимация [{(idx + 1) % 10}]: {clip}")

        Window.bind(on_key_down=on_key_down)
        Clock.schedule_interval(view.update, 1.0 / 60.0)
        return view


if __name__ == "__main__":
    Demo3DApp().run()
