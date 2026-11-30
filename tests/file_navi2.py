from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.event import EventDispatcher
from kivy.factory import Factory
from kivy.lang import Builder
from kivy.properties import (
    BooleanProperty,
    ListProperty,
    NumericProperty,
    ObjectProperty,
    StringProperty,
)
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.recycleview.views import RecycleDataViewBehavior

# ==========================================
# 1. ЖЕСТКАЯ СВЯЗКА РАЗМЕТКИ KV (ИСПРАВЛЕНА ОШИБКА ЦВЕТА)
# ==========================================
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


<VfsPanelWidget>:
    orientation: 'vertical'
    size_hint: 1, 1
    
    # Визуальная рамка активности панели, завязанная на canvas
    canvas.after:
        Color:
            rgba: [0.2, 0.6, 1, 1] if root.is_panel_active else [0.2, 0.2, 0.2, 1]
        Line:
            width: dp(2)
            rectangle: (self.x, self.y, self.width, self.height)
            
    RecycleView:
        id: rv_container
        size_hint: 1, 1
        viewclass: 'FileRow'
        RecycleBoxLayout:
            id: rv_layout
            default_size: None, dp(45)
            default_size_hint: 1, None
            size_hint_y: None
            height: self.minimum_height
            orientation: 'vertical'
''')

# ==========================================
# 2. КЛАСС СТИЛЯ (ДАННЫЕ ОДНОГО СТИЛЯ)
# ==========================================
class FileStyle:
    def __init__(self, 
                 icon_source: str = "", 
                 text_color: list = None, 
                 is_bold: bool = False,
                 bg_normal: list = None,
                 bg_alternate: list = None,
                 bg_active: list = None,
                 bg_selected: list = None,
                 bg_selected_active: list = None):
        
        self.icon_source = icon_source
        self.text_color = text_color if (text_color and len(text_color) == 4) else [1, 1, 1, 1]  # Жесткая защита от []
        self.is_bold = is_bold
        
        self.bg_normal = bg_normal or [0.14, 0.14, 0.14, 1]
        self.bg_alternate = bg_alternate or [0.18, 0.18, 0.18, 1]
        self.bg_active = bg_active or [0.1, 0.4, 0.6, 1]
        self.bg_selected = bg_selected or [0.3, 0.3, 0.3, 1]
        self.bg_selected_active = bg_selected_active or [0.2, 0.5, 0.8, 1]


# ==========================================
# 3. ЛОГИКА СТРОКИ СПИСКА
# ==========================================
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





# ==========================================
# 4. ПОЛНЫЙ ВНЕДРЯЕМЫЙ ВИДЖЕТ ПАНЕЛИ ФАЙЛОВ
# ==========================================
class VfsPanelWidget(BoxLayout):
    is_panel_active = BooleanProperty(False) # Для подсветки активной рамки

    def __init__(self, vm, **kwargs):
        self.vm = vm
        super().__init__(**kwargs)
        
        # Полные восстановленные биндинги
        self.vm.bind(ui_items=lambda ins, val: self._update_list(val))
        self.vm.bind(active_index=lambda ins, val: self.scroll_to_index(val))
        self.vm.bind(is_focused=self.setter('is_panel_active'))
        
        # Перехватываем фокус клавиатуры системы
        Window.bind(on_key_down=self._on_keyboard_down)
        Clock.schedule_once(lambda dt: self._update_list(self.vm.ui_items), 0.1)

    def _update_list(self, values):
        if 'rv_container' in self.ids:
            self.ids.rv_container.data = values
            self.ids.rv_container.refresh_from_data()

    def scroll_to_index(self, index):
        if index < 0 or 'rv_container' not in self.ids or not self.ids.rv_container.data:
            return
        
        rv = self.ids.rv_container
        total_items = len(rv.data)
        if total_items <= 1:
            return

        row_height = 45
        visible_count = int(rv.height / row_height) if rv.height > row_height else 9
        
        if total_items <= visible_count:
            rv.scroll_y = 1.0
            return

        max_scroll_index = total_items - visible_count
        current_top_index = (1.0 - rv.scroll_y) * max_scroll_index
        current_top_index = max(0, current_top_index)
        current_bottom_index = current_top_index + visible_count - 1

        if index <= current_top_index:
            target_top = max(0, index)
            rv.scroll_y = 1.0 - (target_top / max_scroll_index)
        elif index >= current_bottom_index:
            target_top = min(max_scroll_index, index - visible_count + 1)
            rv.scroll_y = 1.0 - (target_top / max_scroll_index)
            
        rv.scroll_y = max(0.0, min(1.0, rv.scroll_y))

    def on_touch_down(self, touch):
        # КЛИК МЫШЬЮ: Перехватываем клик по панели для передачи ей фокуса
        if self.collide_point(*touch.pos):
            App.get_running_app().switch_active_panel(self)
        return super().on_touch_down(touch)

    def _on_keyboard_down(self, window, key, scancode, codepoint, modifiers):
        return self.vm.handle_key(key)


# ==========================================
# 5. VIEW MODEL С ПОЛНОЙ ЛОГИКОЙ ФОКУСА И TAB
# ==========================================
class FilePanelViewModel(EventDispatcher):
    ui_items = ListProperty([])
    active_index = NumericProperty(-1)
    opened_node = ObjectProperty(None, force_dispatch=True, allownone=True)
    is_focused = BooleanProperty(False) # Флаг активности этой панели

    def __init__(self, engine, **kwargs):
        super().__init__(**kwargs)
        self.engine = engine
        self.selected_indices = set()
        
        self.styles = {
            'directory': FileStyle(icon_source="icons/folder.png", text_color=[1, 0.85, 0.4, 1], is_bold=True),
            'default_file': FileStyle(icon_source="", text_color=[0.9, 0.9, 0.9, 1]),
            'text_file': FileStyle(icon_source="icons/text_file.png", text_color=[0.4, 0.8, 1, 1]),
            'archive': FileStyle(icon_source="icons/archive.png", text_color=[1, 0.4, 0.4, 1])
        }
        self.refresh_state()
        if self.ui_items:
            self.active_index = 0

    def _get_style_for_node(self, node):
        if getattr(node, 'is_directory', False): 
            return self.styles['directory']
        name = getattr(node, 'name', '').lower()
        if name.endswith('.txt'): 
            return self.styles['text_file']
        if name.endswith('.zip') or name.endswith('.rar'): 
            return self.styles['archive']
        return self.styles['default_file']

    def refresh_state(self):
        nodes = self.engine.get_content()
        formatted_items = []
        for i, node in enumerate(nodes):
            node_style = self._get_style_for_node(node)
            formatted_items.append({
                'node': node,
                'vm': self,
                'style': node_style,
                'is_active': (i == self.active_index),
                'is_selected': (i in self.selected_indices)
            })
        self.ui_items = formatted_items

    def set_active_index(self, index):
        if 0 <= index < len(self.ui_items):
            self.active_index = index
            self.refresh_state()

    def toggle_selection_at_current(self):
        if 0 <= self.active_index < len(self.ui_items):
            if self.active_index in self.selected_indices:
                self.selected_indices.remove(self.active_index)
            else:
                self.selected_indices.add(self.active_index)
            self.refresh_state()

    def open_current_active(self):
        if 0 <= self.active_index < len(self.ui_items):
            current_node = self.ui_items[self.active_index]['node']
            self.opened_node = current_node

    def handle_key(self, key_code):
        # ЗАЩИТА: Не реагируем на клавиши, если у панели нет фокуса
        if not self.is_focused:
            return False

        total = len(self.ui_items)
        if total == 0:
            return False

        # Перехват клавиши TAB (код клавиши 9)
        if key_code == 9:
            # Сбрасываем фокус с себя, вызывая событие переключения в App
            self.is_focused = False
            return True

        if key_code == 273:    # ВВЕРХ
            self.active_index = max(0, self.active_index - 1)
            self.refresh_state()
            return True        
        elif key_code == 274:  # ВНИЗ
            self.active_index = min(total - 1, self.active_index + 1)
            self.refresh_state()
            return True        
        elif key_code == 32:   # ПРОБЕЛ
            self.toggle_selection_at_current()
            return True
        elif key_code == 13:   # ENTER
            self.open_current_active()
            return True
        elif key_code == 278:  # HOME
            self.active_index = 0
            self.refresh_state()
            return True
        elif key_code == 279:  # END
            self.active_index = total - 1
            self.refresh_state()
            return True
            
        return False


# ==========================================
# 6. ТЕСТОВЫЙ НАБОР ДАННЫХ
# ==========================================
class MockEngine:
    def __init__(self, prefix):
        self.prefix = prefix
    def get_content(self):
        class Node:
            def __init__(self, name, is_dir):
                self.name, self.is_directory = name, is_dir
        unique_nodes = []
        for i in range(1, 26):
            unique_nodes.append(Node(f"{self.prefix}_Папка_{i}", True))
            unique_nodes.append(Node(f"{self.prefix}_Текст_{i}.txt", False))
            unique_nodes.append(Node(f"{self.prefix}_Архив_{i}.zip", False))
        return unique_nodes


# ==========================================
# 7. ДВУХПАНЕЛЬНОЕ ПРИЛОЖЕНИЕ (TOTAL COMMANDER)
# ==========================================
class StyleDemoApp(App):
    def build(self):
        main_layout = BoxLayout(orientation='horizontal', padding=10, spacing=10)

        # 1. ЛЕВАЯ ПАНЕЛЬ
        engine_left = MockEngine("Левый")
        self.vm_left = FilePanelViewModel(engine_left)
        self.panel_left = VfsPanelWidget(vm=self.vm_left)
        
        # 2. ПРАВАЯ ПАНЕЛЬ
        engine_right = MockEngine("Правый")
        self.vm_right = FilePanelViewModel(engine_right)
        self.panel_right = VfsPanelWidget(vm=self.vm_right)

        # Стартовый фокус на левую панель
        self.vm_left.is_focused = True
        self.vm_right.is_focused = False

        # Добавляем панели бок о бок в интерфейс
        main_layout.add_widget(self.panel_left)
        main_layout.add_widget(self.panel_right)

        # Вешаем событие автоматического переключения по TAB
        self.vm_left.bind(is_focused=self._handle_tab_switch)
        self.vm_right.bind(is_focused=self._handle_tab_switch)

        # Пример подписок на события открытия файлов
        self.vm_left.bind(opened_node=self.on_user_open_item)
        self.vm_right.bind(opened_node=self.on_user_open_item)

        return main_layout

    def switch_active_panel(self, clicked_panel):
        """Переключение фокуса по клику мыши"""
        if clicked_panel == self.panel_left:
            self.vm_left.is_focused = True
            self.vm_right.is_focused = False
        else:
            self.vm_left.is_focused = False
            self.vm_right.is_focused = True

    def _handle_tab_switch(self, instance, value):
        """Автоматическое переключение панелей при нажатии TAB"""
        if instance == self.vm_left and not value and not self.vm_right.is_focused:
            self.vm_right.is_focused = True
        elif instance == self.vm_right and not value and not self.vm_left.is_focused:
            self.vm_left.is_focused = True

    def on_user_open_item(self, instance, node):
        if node:
            print(f"\n[ОТКРЫТИЕ ФАЙЛА] Из ViewModel {id(instance)} открыт: {node.name}")


if __name__ == '__main__':
    StyleDemoApp().run()
