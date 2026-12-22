## Виджет 3D-вьюпорта (`Scene3dView`)

Класс `Scene3dView` (`ui_kit.game.world3d.scene3d_view.Scene3dView`) — готовый Kivy-виджет (`AutoSizeMixin + Widget`) для встраивания 3D-сцен в интерфейс приложения. Он автоматически связывает `World3D`, рендерер `Scene3DRenderer`, контроллер ввода `Player3DInputController` и игровой цикл `Engine.loop`, ограничивает отрисовку по границам виджета через `Stencil` и поддерживает экранные оверлеи (камеры наблюдения, прицелы, очки ночного видения и вспышки урона).

---

### 1. Основные свойства (`Properties`)

| Свойство | Тип | По умолчанию | Описание |
| :--- | :--- | :--- | :--- |
| `world` | `World3D \| None` | `None` | Экземпляр 3D-мира, отображаемый во вьюпорте. |
| `manifest` | `str` | `''` | Имя YAML-манифеста сцены из `AssetManager` (при указании автоматически загружает и строит `World3D`). |
| `background_color` | `list[float]` | `[0.08, 0.10, 0.14, 1.0]` | Фоновый цвет заливки вьюпорта `(R, G, B, A)` под 3D-сценой. |
| `lit_shader` | `str` | `'lit3d'` | Имя основного шейдера освещения для статичной геометрии и обычных моделей. |
| `skinned_shader` | `str` | `'skinned3d'` | Имя шейдера для скелетных моделей с GPU-скиннингом. |
| `overlay_shader` | `str` | `''` | Имя экранного оверлей-шейдера поверх 3D-сцены (например, `'crt_scanlines'`, `'night_vision'`). |
| `overlay_color` | `list[float]` | `[0.0, 0.0, 0.0, 0.0]` | Базовый цветовой фильтр / вспышка `(R, G, B, A)` поверх 3D-рендера. |
| `follow_entity_id` | `str \| None` | `None` | `entity_id` сущности, за которой следит камера и которой управляет `controller` (например, `'player'`). |
| `camera_mode` | `str` | `'third_person'` | Режим камеры (`'first_person'`, `'third_person'`, `'orbit'`, `'free'`). |
| `control_preset` | `str` | `'character'` | Режим работы встроенного контроллера (`'character'`, `'spectator'`, `'camera_view'`, `'locked'`). |
| `camera_controls` | `bool` | `True` | Включить или отключить встроенную обработку ввода контроллером `view.controller`. |
| `camera_speed` | `float` | `6.0` | Скорость полёта свободной камеры в режиме `'spectator'` (м/с). |
| `mouse_sensitivity` | `float` | `0.12` | Чувствительность вращения камеры при перетаскивании мышью (в 3-м лице / орбите). |
| `fp_mouse_sensitivity` | `float` | `0.05` | Чувствительность свободного обзора мышью (Mouse Look) в режиме `'first_person'`. |
| `invert_y` / `invert_x` | `bool` | `False` | Инверсия вертикальной и горизонтальной осей мыши. |
| `auto_tick` | `bool` | `True` | Автоматически запускать и привязывать игровой цикл `Engine.loop`. |
| `auto_step` | `bool` | `True` | Автоматически вызывать `world.update(dt)` на каждом кадре. |
| `target_fps` | `float` | `60.0` | Целевая частота кадров для `Engine.loop` при `auto_tick=True`. |
| `input_handler` | `Callable \| None` | `None` | Пользовательский колбэк `fn(dt, input_state)`, вызываемый каждый кадр перед обновлением мира. |

#### Встроенные атрибуты экземпляра:
* `view.controller` (`Player3DInputController`) — встроенный контроллер управления персонажем и камерой.
* `view.renderer` (`Scene3DRenderer`) — 3D-рендерер сцены.
* `view.g3d` (`Graphic3D`) — низкоуровневый графический контекст.
* `view.assets` (`AssetManager`) — менеджер ресурсов.

---

### 2. Использование в декларативном UI (KV / YAML-дерево)

`Scene3dView` поддерживает `AutoSizeMixin`, поэтому его можно размещать в любых контейнерах (`BoxLayout`, `FloatLayout`, `GridLayout`) рядом с панелями интерфейса, инвентарём и мини-картой:

```yaml
BoxLayout:
  orientation: horizontal

  # 3D-вьюпорт занимает 75% ширины экрана
  Scene3dView:
    id: main_3d_view
    manifest: scene_3d
    follow_entity_id: player
    camera_mode: third_person
    control_preset: character
    size_hint_x: 0.75

  # Боковая панель интерфейса (25% ширины)
  BoxLayout:
    orientation: vertical
    size_hint_x: 0.25
    # Кнопки, статы персонажа, слоты инвентаря
```

Пример вьюпорта в **режиме редактора / спектатора** (свободный полёт без привязки к персонажу):

```yaml
Scene3dView:
  id: level_editor_view
  manifest: scene_3d
  camera_mode: free
  control_preset: spectator
  camera_speed: 8.0
```

---

### 3. Программное создание и управление

#### Вариант А: Быстрый запуск из манифеста (минимальное приложение)
```python
from kivy.app import App
from backend.kivy.kivy_impl import get_kivy_engine
from ui_kit.game.world3d.scene3d_view import Scene3dView

class Game3DApp(App):
    def build(self) -> Scene3dView:
        get_kivy_engine()
        view = Scene3dView(
            manifest="scene_3d",
            follow_entity_id="player",
            camera_mode="third_person",
            control_preset="character",
        )
        return view

if __name__ == "__main__":
    Game3DApp().run()
```

#### Вариант Б: Подключение заранее созданного `World3D` и перехват кадров
```python
from game_kit.worlds.world3d.world3d import World3D
from ui_kit.game.world3d.scene3d_view import Scene3dView

world = World3D()
# ... программное наполнение мира сущностями и светом ...

def on_extra_input(dt, input_state):
    if input_state.is_key_just_pressed("h"):
        print("Нажата клавиша H!")

view = Scene3dView(
    world=world,
    follow_entity_id="player",
    input_handler=on_extra_input,
)
```

---

### 4. Особенности работы

* **Обрезка по границам виджета (`Stencil`):** 3D-сцена и экранные оверлеи строго обрезаются по `pos` и `size` виджета — геометрия не вылезает на соседние панели интерфейса при любом изменении размера окна.
* **Автоматический Pointer Lock в 1-м лице:** при переключении в `camera_mode == 'first_person'` (клавиша `V`) системный курсор автоматически скрывается и удерживается в центре окна, обеспечивая бесконечный обзор на `360°`. При выходе в `third_person`, открытии меню (`control_preset = 'locked'`) или потере фокуса окна (`Window.focus == False`) курсор автоматически возвращается.
* **Автоподхват оверлеев камеры и мира:** `Scene3dView` каждый кадр проверяет активную камеру (`cam.overlay_shader`, `cam.overlay_color`) и мир (`world.screen_overlay_shader`, `world.screen_flash_color`), автоматически переключая пост-эффекты без необходимости править код UI.
