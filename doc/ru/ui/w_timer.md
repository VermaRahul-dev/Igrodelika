# Игровой таймер (`StyledTimer`)

`StyledTimer` — виджет отсчёта времени на базе `StyledSegmentDisplay`. Наследует все три режима отображения (`'label'`, `'led_red'`, `'vfd_green'`) и добавляет логику секундомера и обратного отсчёта, работу с игровым циклом `update(dt)` и автоматическое мигание при малом остатке времени.

---

## 1. Основные свойства

| Свойство | Тип / По умолчанию | Описание |
| :--- | :--- | :--- |
| `seconds` | `float` (`0.0`) | Текущее значение времени в секундах. |
| `start_seconds` | `float` (`0.0`) | Начальное значение времени, используемое при сбросе (`reset()`) и перезапуске обратного отсчёта. |
| `count_mode` | `'up'` \| `'down'` | Направление отсчёта: секундомер (`'up'`) или обратный отсчёт (`'down'`). |
| `display_format` | `'seconds'` *(по умолчанию)* | Целые секунды (`05`, `42` — минимальное число знаков задаётся через `min_digits`, по умолчанию `2`). |
| | `'mm_ss'` | Минуты и секунды (`01:25`). |
| | `'hh_mm_ss'` | Часы, минуты и секунды (`01:25:00`). |
| | `'mm_ss_ms'` | Минуты, секунды и десятые доли секунды (`01:25.4`). |
| `running` | `bool` (`False`) | Идёт ли отсчёт в данный момент. |
| `auto_tick` | `bool` (`True`) | `True` — тикает сам через внутренний `Clock`; `False` — обновляется только при ручном вызове `timer.update(dt)`. |
| `time_scale` | `float` (`1.0`) | Множитель скорости течения времени (для ускорения или замедления в игре). |
| `blink_under` | `float` (`0.0`) | Порог в секундах: если `> 0` и `count_mode == 'down'`, таймер автоматически включает мигание (`blinking = True`), когда остаётся `<= blink_under` секунд. |

---

## 2. Методы и коллбэки

* `start(seconds=None)` — запустить отсчёт (при передаче `seconds` предварительно устанавливает время).
* `pause()` — поставить таймер на паузу, сохранив текущее `seconds`.
* `stop()` — остановить отсчёт и вернуть значение на `start_seconds` (для `'down'`) или `0.0` (для `'up'`).
* `reset(seconds=None)` — сбросить время без изменения состояния `running`.
* `update(dt)` — продвинуть таймер на `dt * time_scale` секунд (используется в игровом цикле при `auto_tick=False`).
* `on_tick(seconds)` — коллбэк, вызываемый на каждом шаге обновления.
* `on_finish()` — коллбэк, срабатывающий при достижении `0.0` в режиме `count_mode='down'`.

---

## 3. Примеры использования

### Обратный отсчёт с автоматическим миганием в конце
```python
from ui.widgets.styled_timer import StyledTimer

bomb_timer = StyledTimer(
    render_mode='led_red',
    display_format='mm_ss',
    count_mode='down',
    start_seconds=30,
    seconds=30,
    blink_under=10,  # начнёт мигать за 10 секунд до нуля
    size_x=200,
    size_y=68,
    on_finish=lambda: print('Время вышло!'),
)
bomb_timer.start()
```

### Привязка к игровому циклу (`auto_tick=False`)
```python
round_timer = StyledTimer(
    render_mode='vfd_green',
    display_format='mm_ss_ms',
    count_mode='down',
    seconds=60,
    auto_tick=False,
    running=True,
    size_x=230,
    size_y=68,
)

# В игровом цикле:
def on_game_update(dt: float):
    if not game_paused:
        round_timer.update(dt)
```

### Текстовый таймер в стиле `StyledLabel`
```python
hud_timer = StyledTimer(
    render_mode='label',
    display_format='mm_ss',
    count_mode='up',
    font_size='36sp',
    bold=True,
    color='primary',
)
hud_timer.start()
```
