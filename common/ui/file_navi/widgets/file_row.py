from kivy.factory import Factory
from kivy.lang import Builder
from kivy.properties import (
    BooleanProperty,
    ListProperty,
    StringProperty,
)
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.recycleview.views import RecycleDataViewBehavior

Builder.load_string('''
<FileRow>:
    orientation: 'horizontal'
    size_hint_y: None
    height: '45dp'
    padding: '5dp'
    spacing: '10dp'
    
    canvas.before:
        Color:
            rgba: root.bg_color
        Rectangle:
            pos: self.pos
            size: self.size

    Image:
        id: icon_widget
        size_hint_x: None
        width: '32dp'
        allow_stretch: True
        keep_ratio: True
        source: root.icon_source
        color: root.icon_color

    Label:
        id: label_widget      # Добавили ID, чтобы управлять текстом из Python без багов KV
        text: root.label_text
        bold: root.is_bold
        halign: 'left'
        valign: 'middle'
        text_size: self.size
''')


class FileRow(RecycleDataViewBehavior, BoxLayout):
    bg_color = ListProperty([0.15, 0.15, 0.15, 1])
    icon_source = StringProperty("")
    icon_color = ListProperty([0, 0, 0, 0])
    label_text = StringProperty("")
    is_bold = BooleanProperty(False)
    
    is_selected = BooleanProperty(False)
    is_active = BooleanProperty(False)

    def refresh_view_attrs(self, rv, index, data):
        self.index = index
        self.vm = data.get('vm')
        node = data.get('node')
        style = data.get('style')
        
        self.label_text = getattr(node, 'name', 'Unknown')
        self.is_bold = style.is_bold
        self.icon_source = style.icon_source
        
        # БЕЗОПАСНАЯ УСТАНОВКА ЦВЕТА ТЕКСТА: Напрямую в объект виджета, минуя KV-парсер
        if 'label_widget' in self.ids:
            # Если во ViewModel прилетел кривой цвет, принудительно ставим белый [1, 1, 1, 1]
            valid_color = style.text_color if (style.text_color and len(style.text_color) == 4) else [1, 1, 1, 1]
            self.ids.label_widget.color = valid_color
        
        # Логика скрытия пустых иконок
        if self.icon_source == "":
            self.icon_color = [0, 0, 0, 0]
        else:
            self.icon_color = [0, 0, 0, 0]  # Скрыто, пока картинок нет физически на диске

        is_selected = data.get('is_selected', False)
        is_active = data.get('is_active', False)

        if is_selected and is_active:
            self.bg_color = style.bg_selected_active
        elif is_active:
            self.bg_color = style.bg_active
        elif is_selected:
            self.bg_color = style.bg_selected
        else:
            self.bg_color = style.bg_alternate if index % 2 == 0 else style.bg_normal

        return super().refresh_view_attrs(rv, index, data)

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            if touch.is_double_tap:
                self.vm.open_current_active()
            else:
                self.vm.set_active_index(self.index)
            return True
        return super().on_touch_down(touch)

Factory.register('FileRow', cls=FileRow)