# AssetPathResolver — Документация

`AssetPathResolver` отвечает за поиск и разрешение путей к игровым, 3D- и UI-ассетам с учетом локализации, параметров экрана/плотности пикселей, приоритетов директорий и сборки через PyInstaller.

---

## 1. Быстрый старт

```python
from asset_kit import AssetPathResolver

# Использование глобального экземпляра (Singleton)
resolver = AssetPathResolver.default()
resolver.lang = 'ru'
resolver.screen = 'large'
resolver.density = 'hdpi'

# Поиск файла (выбросит FileNotFoundError, если файл не найден)
bg_path = resolver.resolve('textures', 'background')

# Безопасный поиск (вернет None, если файл не найден)
icon_path = resolver.find('icons', 'settings')

# Получить список всех доступных имен (stem) для категории
all_levels = resolver.list_assets('levels')
```

---

## 2. Поддерживаемые категории (`kind`) и расширения

Если при вызове `resolve()` не указывать расширение, резолвер автоматически переберет их слева направо по приоритету:

| Категория (`kind`) | Поддерживаемые расширения | Поддержка `screen` / `density` |
| :--- | :--- | :---: |
| `textures` | `.atlas`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.9.png` | Да |
| `images` | `.png`, `.jpg`, `.jpeg`, `.webp`, `.9.png` | Да |
| `icons` | `.png`, `.svg`, `.jpg`, `.jpeg`, `.webp` | Да |
| `music` | `.ogg`, `.mp3`, `.flac`, `.wav` | Нет |
| `sfx` | `.wav`, `.ogg`, `.mp3` | Нет |
| `animations` | `.anim`, `.json`, `.txt` | Нет |
| `levels` | `.json`, `.lvl`, `.map`, `.txt` | Нет |
| `tilesets` | `.tileset`, `.json`, `.txt` | Нет |
| `tilemaps` | `.tilemap`, `.json`, `.txt` | Нет |
| `worlds` | `.world`, `.json`, `.txt` | Нет |
| `models` | `.obj`, `.glb` | Нет |
| `animations3d` | `.glb` | Нет |
| `shaders` | `.shader`, `.vert`, `.frag`, `.glsl` | Нет |
| `lang` | `.json`, `.lang`, `.txt` | Нет |
| `themes` | `.theme`, `.json`, `.txt` | Нет |
| `styles` | `.style`, `.json`, `.txt` | Нет |
| `menus` | `.menu`, `.json`, `.txt` | Нет |
| `fonts` | `.ttf`, `.otf` | Нет |

---

## 3. Структура папок и приоритеты поиска

Резолвер ищет файлы в строгом порядке от более специфичных к общим:

### А. Приоритет базовых директорий (Anchors)
1. **Явно добавленные пути** через `prepend_paths()` или `extra_paths` (высший приоритет, например для демо-сцен).
2. **В собранном билде (PyInstaller):**
   * Папка рядом с исполняемым файлом (`.exe`) — для пользовательских модов, туториалов и оверрайдов.
   * Внутренняя директория сборки (`sys._MEIPASS`) — для вшитых стандартных ассетов.
3. **В режиме разработки (из исходников):**
   * Папка запускаемого скрипта (`__main__`).
   * Текущая рабочая директория (`Path.cwd()`).
   * Корень проекта (`project_root`).

### Б. Приоритет корневых папок
Внутри каждой базовой директории сначала проверяется `assets/<kind>/`, затем `resources/<kind>/`.

### В. Каскад подпапок (Квалификаторы)
Внутри `assets/<kind>/` поиск идет в следующем порядке:
1. `<screen>-<density>/` *(только для `textures`, `images`, `icons`)* — например: `large-hdpi/banner.png`
2. `<screen>/` *(только для `textures`, `images`, `icons`)* — например: `large/banner.png`
3. `<density>/` *(только для `textures`, `images`, `icons`)* — например: `hdpi/banner.png`
4. `<lang>/` *(для всех категорий)* — например: `ru_RU/voice.wav`
5. `<short_lang>/` *(если задана полная локаль)* — например: `ru/voice.wav`
6. Корень категории (fallback) — например: `assets/sfx/voice.wav`

---

## 4. Примеры использования

### Локальные ассеты для отдельной сцены или демки

```python
# Папка demo_dir/assets/... получит высший приоритет
resolver.prepend_paths(Path(__file__).parent)
```

### Смена языка или DPI на лету
Переиндексация при смене параметров не требуется:

```python
resolver.lang = 'en'
voice_en = resolver.resolve('sfx', 'voice')  # Найдет assets/sfx/en/voice.wav или assets/sfx/voice.wav
```

### Получение пути для сохранения пользовательских данных
В собранной игре автоматически вернет путь рядом с `.exe` (а не во временную папку PyInstaller):

```python
save_file = resolver.resolve_save_path('levels', 'custom_tutorial_1', fmt='json')
```

### Горячая перезагрузка кэша директорий
Резолвер кэширует содержимое просканированных папок в памяти (`os.scandir`) и не делает повторных обращений к диску при `resolve()`. Если пользователь добавил, удалил или переместил файлы во время работы программы, сбросьте кэш:

```python
resolver.invalidate_cache()
updated_levels = resolver.list_assets('levels')
```
