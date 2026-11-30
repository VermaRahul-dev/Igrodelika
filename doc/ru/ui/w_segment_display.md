# Цифровое табло и индикатор (`StyledSegmentDisplay`)

`StyledSegmentDisplay` — виджет на базе `StyledLabel` для вывода цифр, времени и коротких статусов в трёх визуальных режимах: как обычный текст, как заводское красное светодиодное табло или как экран старого вакуумно-люминесцентного (ВЛИ) калькулятора. Поддерживает эффект мигания во всех режимах.

---

## 1. Режимы отображения (`render_mode`)

| Значение | Описание |
| :--- | :--- |
| `'label'` *(по умолчанию)* | Стандартный рендер `StyledLabel` с поддержкой стилей темы, шрифтов (`font_size`, `bold`, `italic`) и токенов палитры. |
| `'led_red'` | Промышленные / вокзальные электронные часы: острые 7-сегментные красные палочки на тёмном корпусе. |
| `'vfd_green'` | Старый калькулятор (ВЛИ / VFD): «пузатые» округлые бирюзово-зелёные сегменты с мягким ореолом свечения. |

---

## 2. Основные свойства

| Свойство | Тип / По умолчанию | Описание |
| :--- | :--- | :--- |
| `display_text` | `str` (`''`) | Строка для отображения. В ретро-режимах поддерживаются цифры `0–9`, разделители `:` и `.`, символы `-`, `_` и заглавные буквы (`A, B, C, D, E, F, H, L, O, P, R, S, U` — например, `'Err'`, `'OFF'`, `'88:88'`). |
| `render_mode` | `'label'` \| `'led_red'` \| `'vfd_green'` | Стиль отрисовки индикатора. |
| `blinking` | `bool` (`False`) | Включает периодическое мигание (пульсация прозрачности в `'label'` или гашение активных сегментов в ретро-режимах). |
| `blink_interval` | `float` (`0.45`) | Интервал переключения фазы мигания в секундах. |
| `segment_on_color` | `ColorProperty` (`None`) | Переопределение цвета активных сегментов. |
| `segment_off_color` | `ColorProperty` (`None`) | Переопределение цвета потушенных сегментов. |
| `segment_bg_color` | `ColorProperty` (`None`) | Переопределение цвета подложки ретро-табло. |

---

## 3. Примеры использования

### В Python
```python
from ui.widgets.styled_timer import StyledSegmentDisplay

# 1. Экран старого зелёного калькулятора:
calc_screen = StyledSegmentDisplay(
    display_text='12.34',
    render_mode='vfd_green',
    size_x=180,
    size_y=64,
)

# 2. Заводские настенные часы (статическое время 14:35):
wall_clock = StyledSegmentDisplay(
    display_text='14:35',
    render_mode='led_red',
    size_x=180,
    size_y=64,
)

# 3. Мигающее предупреждение в обычном текстовом стиле:
alert_label = StyledSegmentDisplay(
    display_text='LOW FUEL',
    render_mode='label',
    blinking=True,
    blink_interval=0.4,
    color='error',
    bold=True,
)
```

### В `.kv`-разметке
```kv
StyledSegmentDisplay:
    display_text: '08:45'
    render_mode: 'led_red'
    blinking: True
    size_x: 180
    size_y: 64
```
