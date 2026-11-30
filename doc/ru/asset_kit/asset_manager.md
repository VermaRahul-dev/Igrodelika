# Руководство по экранным метрикам (`ScreenMetrics`)

`ScreenMetrics` — платформенно-независимый модуль для хранения параметров дисплея (`width`, `height`, `density`, `font_scale`, `dpi`), конвертации физических/плотностных единиц (`dp`, `sp`, `pt`, `cm`, `mm`, `in`) в пиксели и определения квалификаторов экрана (`screen`, `density`) для `AssetPathResolver`.

---

## 1. Подключение и синхронизация с движком

Сам `ScreenMetrics` не импортирует Kivy или другой графический движок. Реальные параметры экрана снимаются при старте через адаптер бэкенда:

```python
from backend.kivy.metrics_adapter import sync_kivy_metrics
from asset_kit.metrics import ScreenMetrics

# Считывает Window.size, Metrics.density, Metrics.fontscale и Metrics.dpi из Kivy
metrics = sync_kivy_metrics()

# Экземпляр автоматически доступен глобально через ScreenMetrics.shared
print(metrics.width, metrics.height, metrics.density)
```

Для тестов или CLI-инструментов можно создать метрики вручную без запуска окна:

```python
metrics = ScreenMetrics(width=1280, height=720, density=2.0, font_scale=2.0, dpi=192.0)
```

---

## 2. Конвертация единиц измерения

Модуль предоставляет как методы экземпляра `ScreenMetrics`, так и удобные функции уровня модуля (делегирующие в `ScreenMetrics.shared`):

```python
from asset_kit.metrics import (
    resolve_metric,
    resolve_metric_deep,
    resolve_relative_metric,
)

# 1. Строковые литералы из кода
padding_px = resolve_metric('16dp')      # -> float (16 * density)
font_px = resolve_metric('14sp')         # -> float (14 * font_scale)
cm_px = resolve_metric('2.5cm')          # -> float в пикселях

# 2. Кортежи из парсера TextDicLoader
val = resolve_metric((12, 'dp'))         # -> float в пикселях
rel = resolve_metric((50, '%'))          # -> (50, '%') — относительные единицы не трогаются

# 3. Голые числа с единицей по умолчанию (удобно для шкал в Theme)
icon_size = resolve_metric(24, default_unit='dp')

# 4. Рекурсивная обработка списков и вложенных кортежей
paddings = resolve_metric_deep(['10dp', (20, 'dp'), '5px'])
```

### Относительные единицы (`%`, `vw`, `vh`, `em`, `rem`)
Относительные единицы вычисляются через `resolve_relative_metric` с передачей контекста контейнера:

```python
px = resolve_relative_metric(
    (50, '%'),
    base_size=400.0,
    viewport_size=(1920.0, 1080.0),
    font_size=16.0,
)  # -> 200.0
```

---

## 3. Автоопределение квалификаторов экрана (`detect_qualifiers`)

Метод `metrics.detect_qualifiers()` переводит разрешение и плотность в стандартные бакеты для поиска папок в `AssetPathResolver`:

### Таблица порогов плотности (`density`)

| Коэффициент `density` | Бакет |
| :--- | :--- |
| `< 1.0` | `'ldpi'` |
| `1.0 – 1.49` | `'mdpi'` |
| `1.5 – 1.99` | `'hdpi'` |
| `2.0 – 2.99` | `'xhdpi'` |
| `>= 3.0` | `'xxhdpi'` |

### Таблица порогов размера экрана (`screen`)
Вычисляется по меньшей стороне экрана в `dp` (`min(width, height) / density`):

| Меньшая сторона в `dp` | Бакет |
| :--- | :--- |
| `< 360 dp` | `'small'` |
| `360 – 599 dp` | `'normal'` |
| `600 – 719 dp` | `'large'` |
| `>= 720 dp` | `'xlarge'` |

---

## 4. Важные нюансы

1. **Порядок инициализации:** вызывайте `sync_kivy_metrics()` (или передавайте `metrics=...` в `AssetManager`) **до** загрузки тем и стилей, чтобы все правила с `dp`/`sp` сразу рассчитались под реальную плотность экрана.
2. **Обновление при ресайзе окна:** если в игре меняется размер окна на десктопе или переключается профиль разрешения в дебаг-меню, обновляйте метрики через `assets.update_metrics(width=..., height=..., density=...)` — это обновит и `ScreenMetrics.shared`, и папки поиска текстур в `AssetPathResolver`.
