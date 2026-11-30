# Иконки (`StyledIcon`)

`StyledIcon` — унифицированный виджет для отображения как векторных шрифтовых иконок Material Design Icons (MDI), так и растровых изображений (PNG/JPG) с поддержкой тем, ролей палитры, перекрашивания и автоматического фолбэка.

---

## 1. Зачем нужен `asset` (отличие от `source`)

`StyledIcon` наследуется от стандартного `kivy.uix.image.Image`, у которого свойство `source` жёстко привязано к загрузке файла с диска по прямому пути.

Свойство **`asset`** выступает единой точкой входа, которая:
* **Не вызывает ошибок загрузки**, когда передано имя глифа шрифта (например, `'map-outline'` или `'mdi:plus'`) вместо пути к файлу.
* **Ищет файлы через `AssetManager`** в папках иконок (`resources/icons`, `assets/icons` и др.), позволяя писать короткое имя `'sword.png'` вместо полного пути.
* **Автоматически переключается на шрифт MDI**, если файл на диске не найден, и подставляет `fallback_icon`, если иконка отсутствует и в шрифте.

> При инициализации в Python и `.kv` можно передавать как `asset='...'`, так и `source='...'` (или первым позиционным аргументом `StyledIcon('home')`) — конструктор автоматически перенаправит значение в `asset`.

---

## 2. Основные свойства

| Свойство | Тип / По умолчанию | Описание |
| :--- | :--- | :--- |
| `asset` | `str` (`''`) | Имя глифа MDI (`'cog-outline'`, `'mdi:cog-outline'`) или имя/путь файла в папке иконок (`'shield.png'`). Если пусто — виджет скрывается (`opacity = 0`). |
| `icon_size` | `NumericProperty` (`24dp`) | Размер иконки в пикселях (автоматически задаёт `size = (icon_size, icon_size)`). Поддерживает строковые метрики (`'20dp'`). |
| `icon_color` | `ColorProperty` (`[1, 1, 1, 1]`) | Цвет иконки (принимает RGBA, HEX, CSS-имя или токен палитры через `StyleThemeMixin`). |
| `role` | `str` (`''`) | Имя роли из палитры текущей темы (`'primary'`, `'on_surface_variant'`, `'error'` и др.). Имеет приоритет над `icon_color`. |
| `fallback_icon` | `str` | Резервная иконка MDI, если указанный глиф или файл не найдены. |

---

## 3. Примеры использования

### В Python
```python
from ui.widgets.styled_icon import StyledIcon

# 1. Иконка из шрифта MDI с привязкой к роли палитры:
settings_icon = StyledIcon(
    asset='cog-outline',
    icon_size='24dp',
    role='primary',
)

# 2. Короткий вызов (позиционный аргумент + произвольный цвет):
star_icon = StyledIcon('star', icon_size='20dp', icon_color='#FFB300')

# 3. Растровая PNG-иконка из ресурсов (перекрасится в цвет роли при размере <= 48dp):
item_icon = StyledIcon(
    asset='potion_red.png',
    icon_size='32dp',
    role='on_surface',
)
```

### В `.kv`-разметке
```kv
StyledIcon:
    asset: 'map-outline'
    icon_size: '28dp'
    role: 'on_surface_variant'
```

---

## 4. Как работает рендеринг и перекрашивание

1. **Поиск файла**: проверяется наличие файла в директории `icons` через `AssetManager.default().find_icon(...)` (если `asset` не начинается с `'mdi:'`).
2. **HiDPI-перекрашивание PNG**: если файл найден и `icon_size <= 48dp`, `IconTextures.recolor_png` генерирует чёткую перекрашенную текстуру в нужный размер без артефактов масштабирования. Для крупных изображений (`> 48dp`) применяется стандартное тонирование через `Image.color`.
3. **Шрифт MDI и фолбэк**: если файл не найден, имя передаётся в `AssetManager.default().resolve_texture('mdi:...@...')` для растеризации глифа из иконочного шрифта (с подстановкой `fallback_icon` при отсутствии глифа).

---

## 5. Использование внутри составных виджетов (проброс цвета и имени)

Когда `StyledIcon` встраивается внутрь другого виджета на базе `StyledWidgetMixin` (например, в `StyledButton`, `StyledListItem` или `StyledSection`), его цвет и источник не нужно синхронизировать вручную через дополнительные методы:

* **Источник и размер** привязываются в `__init__` родителя через стандартный `bind`:
  ```python
  self.bind(
      icon=self._icon.setter('asset'),
      icon_size=self._icon.setter('icon_size'),
  )
  ```
* **Цвет контента** пробрасывается в переопределённом хуке `_apply_content_color()` родительского виджета — `StyledWidgetMixin` сам вызывает его при инициализации стиля, смене темы (`Light` / `Dark`) и переключении состояний (`hover`, `disabled`, `selected`):
  ```python
  class CustomCardHeader(StyledWidgetMixin, BoxLayout):
      icon = StringProperty('')
      icon_size = NumericProperty(20)

      def __init__(self, **kwargs):
          super().__init__(**kwargs)
          self._icon = StyledIcon(asset=self.icon, icon_size=self.icon_size)
          self.add_widget(self._icon)
          self.bind(
              icon=self._icon.setter('asset'),
              icon_size=self._icon.setter('asset'),
          )

      def _apply_content_color(self):
          self._icon.icon_color = self._state_content_color()
  ```
