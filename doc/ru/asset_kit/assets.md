# Руководство по структуре ассетов и локализации (`AssetPathResolver`)

Система поиска ассетов автоматически находит нужные файлы по их логическому имени, учитывая текущий язык (`lang`), размер экрана (`screen`), плотность пикселей (`density`) и подключённые моды/патчи.

---

## 1. Базовая структура папок

Все ресурсы делятся по типам (`kind`). По умолчанию поиск идёт в корневой папке `assets/` (а если там не найдено — в `resources/`).

```text
project_root/
└── assets/
    ├── textures/      # Игровые текстуры и атласы (.atlas, .png, .jpg, .webp, .9.png)
    ├── images/        # Иллюстрации и фоны (.png, .jpg, .webp, .9.png)
    ├── icons/         # Иконки интерфейса (.png, .svg, .jpg, .webp)
    ├── sfx/           # Звуковые эффекты (.wav, .ogg, .mp3)
    ├── music/         # Фоновая музыка (.ogg, .mp3, .flac, .wav)
    ├── fonts/         # Шрифты (.ttf, .otf)
    ├── lang/          # Файлы текстов и переводов (.json, .lang, .txt)
    ├── levels/        # Уровни и карты (.json, .lvl, .map, .txt)
    ├── tilesets/      # Правила и таблицы тайлов (.tileset, .json, .txt)
    ├── tilemaps/      # Отдельные тайловые карты (.tilemap, .json, .txt)
    ├── worlds/        # Декларативные миры (.world, .json, .txt)
    ├── animations/    # 2D-анимации (.anim, .json, .txt)
    ├── models/        # 3D-модели (.obj, .glb)
    ├── animations3d/  # 3D-скелетные анимации (.glb)
    ├── shaders/       # Шейдеры (.shader, .vert, .frag, .glsl)
    ├── themes/        # Визуальные темы и палитры (.theme, .json, .txt)
    ├── styles/        # Стили отдельных виджетов (.style, .json, .txt)
    └── menus/         # Описания экранов и верстка меню (.menu, .json, .txt)
```

---

## 2. Как добавить локализованную текстуру (RU / EN)

Чтобы текстура менялась при смене языка, положите **базовую (английскую) версию** в корень папки `textures/`, а **локализованные версии** — в подпапки с кодом языка (`ru/`, `en/` и т. д.).

### Пример: кнопка «Играть» (`play_button.png`)

```text
assets/
└── textures/
    ├── play_button.png       <-- 1. Базовая версия (English / Fallback)
    └── ru/
        └── play_button.png   <-- 2. Русская версия
```

### Как это работает в коде

```python
from asset_kit import AssetPathResolver

# Инициализируем резолвер с русским языком
resolver = AssetPathResolver(lang='ru')

# Найдёт: assets/textures/ru/play_button.png
path = resolver.resolve('textures', 'play_button')

# Переключаем язык на английский (или любой другой, для которого нет папки)
resolver.lang = 'en'

# Найдёт: assets/textures/play_button.png (сработает откат на базовую версию)
path = resolver.resolve('textures', 'play_button')
```

> **Совет:** всегда кладите версию по умолчанию (обычно английскую) в корень `assets/<kind>/`. Тогда, если для нового языка (например, немецкого `de`) перевод ещё не готов, игра не упадёт с ошибкой `FileNotFoundError`, а покажет базовый вариант.

---

## 3. Адаптация под экраны и DPI (только для графики)

Для типов `textures`, `images` и `icons` поддерживаются подпапки под разрешение и плотность экрана (`screen` и `density`).

### Порядок поиска внутри `assets/textures/`
Если заданы `screen='large'`, `density='hdpi'`, `lang='ru'`, система проверяет папки строго сверху вниз до первого найденного файла:

1. `assets/textures/large-hdpi/` — точное совпадение экрана и плотности
2. `assets/textures/large/` — только размер экрана
3. `assets/textures/hdpi/` — только плотность пикселей
4. `assets/textures/ru_RU/` — полная локаль (если передано `lang='ru_RU'`)
5. `assets/textures/ru/` — короткий код языка
6. `assets/textures/` — файл по умолчанию (fallback)

> **Важно:** квалификаторы экрана (`large-hdpi/`) имеют **более высокий приоритет**, чем локализация (`ru/`). Если вам нужна и локализация, и адаптация под разные DPI одновременно, лучше разделять текстовые надписи (рендерить шрифтом) и фоновую графику.

---

## 4. Приоритет корней и моды (`prepend_paths`)

Система ищет ассеты в следующем порядке:

1. **Переопределённые пути (`prepend_paths`)** — наивысший приоритет (используется для модов, DLC или ассетов конкретного уровня).
2. **Точки входа (Anchors)** — для каждого пути проверка идёт в трёх местах:
   * Папка запускаемого скрипта (`main.py`)
   * Текущая рабочая директория (`cwd`)
   * Корень проекта (`project_root`)
3. **Папки ресурсов** — сначала `assets/<kind>/`, затем `resources/<kind>/`.

### Пример подключения мода или локального пака уровня

```python
# Подключаем папку с модом — она встанет ПЕРЕД стандартным корнем проекта
resolver.prepend_paths('mods/winter_theme')

# Если в mods/winter_theme/assets/textures/ru/play_button.png есть файл — возьмётся он.
# Если нет — поиск продолжится в стандартной папке assets/.
path = resolver.resolve('textures', 'play_button')
```

---

## 5. Приоритет расширений файлов

Если при вызове `resolve()` не указывать расширение, система перебирает форматы слева направо.

| Тип (`kind`) | Поддерживаемые расширения (в порядке приоритета) |
| :--- | :--- |
| `textures` | `.atlas`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.9.png` |
| `images` | `.png`, `.jpg`, `.jpeg`, `.webp`, `.9.png` |
| `icons` | `.png`, `.svg`, `.jpg`, `.jpeg`, `.webp` |
| `sfx` | `.wav`, `.ogg`, `.mp3` |
| `music` | `.ogg`, `.mp3`, `.flac`, `.wav` |
| `fonts` | `.ttf`, `.otf` |
| `lang` | `.json`, `.lang`, `.txt` |
| `levels` | `.json`, `.lvl`, `.map`, `.txt` |
| `tilesets` | `.tileset`, `.json`, `.txt` |
| `tilemaps` | `.tilemap`, `.json`, `.txt` |
| `worlds` | `.world`, `.json`, `.txt` |
| `animations` | `.anim`, `.json`, `.txt` |
| `models` | `.obj`, `.glb` |
| `animations3d` | `.glb` |
| `shaders` | `.shader`, `.vert`, `.frag`, `.glsl` |
| `themes` | `.theme`, `.json`, `.txt` |
| `styles` | `.style`, `.json`, `.txt` |
| `menus` | `.menu`, `.json`, `.txt` |

**Пример:** если в папке лежат одновременно `hero.png` и `hero.atlas`, вызов `resolver.resolve('textures', 'hero')` вернёт `hero.atlas`. Чтобы получить конкретный файл, укажите расширение явно: `resolver.resolve('textures', 'hero.png')`.
