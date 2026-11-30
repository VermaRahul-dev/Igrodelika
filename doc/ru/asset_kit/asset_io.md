# Руководство по слою ввода-вывода ассетов (`AssetIO`)

`AssetIO` — это платформенно-независимый слой для чтения и сохранения ресурсов (текстур, звуков, JSON/TextDic словарей и доменных моделей вроде `Theme`, `Style`, `Menu`). Он изолирует игровой код от конкретного движка (Kivy, Arcade, Pyglet и др.) и работы с файловой системой.

---

## 1. Главный принцип: `Path` vs `str`

Чтобы не запоминать разные названия методов, `AssetIO` определяет режим работы по типу переданного аргумента `target`:

| Тип аргумента `target` | Режим работы | Использует `AssetPathResolver`? | Когда применять |
| :--- | :--- | :--- | :--- |
| **`Path(...)`** | **Прямой доступ (Direct)** — читает или пишет строго по указанному пути на диске. | **Нет** (`kind` можно не указывать). | Генераторы контента (3D-текст, атласы), редакторы уровней, экспорт скриншотов, тесты. |
| **`str`** | **Управляемый доступ (Managed)** — ищет или вычисляет путь по правилам проекта (`assets/<kind>/<lang>/...`). | **Да** (требуется `kind`). | Загрузка и сохранение ресурсов внутри игры по логическому имени. |

---

## 2. Инициализация и настройка (Composition Root)

`AssetIO` не знает о существовании Kivy или другого движка. Конкретные драйверы (`TextureBackend`, `SoundBackend`, `GlyphBackend`) передаются один раз при запуске приложения:

```python
from asset_kit.path_resolver import AssetPathResolver
from asset_kit.io.asset_io import AssetIO
from backend.kivy.asset_backends import (
    KivyTextureBackend,
    KivySoundBackend,
    KivyGlyphBackend,
)

# 1. Инициализируем резолвер путей и драйверы движка
resolver = AssetPathResolver(lang='ru')
io = AssetIO(
    resolver=resolver,
    texture_backend=KivyTextureBackend(),
    sound_backend=KivySoundBackend(),
    glyph_backend=KivyGlyphBackend(),
)

# 2. Регистрируем кодеки для автоматической конвертации dict <-> модель
io.register_codec('themes', Theme.from_dict, Theme.to_dict)
io.register_codec('styles', Style.from_dict, Style.to_dict)
io.register_codec('menus', Menu.from_dict, Menu.to_dict)
```

> **Единый экземпляр:** `AssetIO.shared` автоматически сохраняет ссылку на первый созданный объект, а внутри `AssetManager` он доступен как `assets.io`. Создавать новый экземпляр `AssetIO` для сохранения файлов в коде игры или редактора не нужно.

---

## 3. Примеры использования

### А. Прямое сохранение и загрузка по точному пути (`Path`)

Если инструмент сгенерировал текстуру (например, рендер 3D-текста) и её нужно сохранить в конкретные папки в обход резолвера:

```python
from pathlib import Path

# Сохраняем в папку экспорта и сразу в локализованную папку игры
assets.io.save_texture(text_3d_tex, Path('D:/exports/victory_3d.png'))
assets.io.save_texture(text_3d_tex, Path('assets/textures/ru/victory_3d.png'))

# Загружаем текстуру напрямую с диска
tex, loaded_path = assets.io.load_texture(Path('D:/exports/victory_3d.png'))

# Прямое чтение/запись словаря (.json или отступной TextDic)
assets.io.save_dict({'score': 100, 'name': 'Hero'}, Path('D:/saves/profile.json'))
data, _ = assets.io.load_dict(Path('D:/saves/profile.json'))
```

> **Автосоздание папок:** все методы `save_*` автоматически создают недостающие родительские директории (`mkdir(parents=True, exist_ok=True)`).

### Б. Работа по логическим именам и кодекам (`str`)

Когда нужно загрузить или сохранить ресурс по правилам структуры проекта (с учётом языка `lang`, размера экрана `screen` и плотности `density`):

```python
# Загрузить тему сразу в виде объекта Theme (через зарегистрированный codec)
theme, resolved_path = assets.io.load_object('dark_theme', kind='themes')

# Сохранить изменённую тему обратно в assets/themes/custom_theme.theme
assets.io.save_object(theme, 'custom_theme', kind='themes', fmt='theme')

# Загрузить текстуру с учётом текущего языка и DPI
tex, tex_path = assets.io.load_texture('play_button', kind='textures')
```

### В. Автономный запуск без `AssetManager` (для CLI-утилит)

Если вы пишете отдельный скрипт-генератор без запуска игры, `AssetPathResolver` передавать не обязательно — достаточно работать через `Path`:

```python
from pathlib import Path
from asset_kit.io.asset_io import AssetIO
from backend.kivy.asset_backends import KivyTextureBackend

standalone_io = AssetIO(texture_backend=KivyTextureBackend())
standalone_io.save_texture(generated_tex, Path('output/atlas_01.png'))
```

---

## 4. Важные нюансы

1. **Строгое различие `Path` и `str`:** если передать строку вида `'D:/exports/a.png'` без обёртки `Path(...)`, `AssetIO` воспримет её как логическое имя для `AssetPathResolver`. Для прямых путей всегда оборачивайте строку в `Path(...)`.
2. **Единый тип `Texture`:** все методы чтения текстур (включая `render_glyph` для MDI-иконок) возвращают платформенно-независимый объект `Texture`. Движок-специфичный объект (например, `kivy.graphics.texture.Texture`) скрыт внутри `texture.native`.
3. **Обход кэша при прямом вызове `AssetIO`:** `AssetIO` работает напрямую с диском и **не обновляет `AssetCache`**. Если вы перезаписали файл текстуры через `assets.io.save_texture(...)` во время работы игры и хотите увидеть изменения в сцене — вызовите перезагрузку в `AssetManager`.
4. **Выбор формата сериализации (`TextAssetIO`):**
   * Файлы с расширением `.json` читаются и пишутся стандартным `json` (`UTF-8`, `indent=2`).
   * Любые другие расширения (`.theme`, `.style`, `.menu`, `.lvl`, `.txt`) обрабатываются через `TextDicLoader` / `TextDicSaver`.
5. **Переворот текстур при сохранении в Kivy:** в `KivyTextureBackend.save()` используется `flipped=False`. Если вы сохраняете текстуру, снятую с `FBO` (FrameBuffer Object) в OpenGL/Kivy, и картинка оказывается перевёрнутой по вертикали — учтите это при извлечении текстуры из FBO.
