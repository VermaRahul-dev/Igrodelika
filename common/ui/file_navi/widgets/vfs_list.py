from kivy.clock import Clock
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.properties import (
    BooleanProperty,
)
from kivy.uix.boxlayout import BoxLayout

from ..vm.vfs_list_vm import VfsListViewModel

Builder.load_string('''

<VfsList>:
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


class VfsList(BoxLayout):
    is_panel_active = BooleanProperty(False) # Для подсветки активной рамки

    def __init__(self, vm: VfsListViewModel = None, **kwargs):
        self.vm = vm or VfsListViewModel(engine=None)
        
        super().__init__(**kwargs)
        
        # Полные восстановленные биндинги
        self.vm.bind(ui_items=lambda ins, val: self._update_list(val))
        self.vm.bind(need_update=self._on_update_data)
        self.vm.bind(active_index=lambda ins, val: self.scroll_to_index(val))
        self.vm.bind(is_focused=self.setter('is_panel_active'))
        
        # Перехватываем фокус клавиатуры системы
        Window.bind(on_key_down=self._on_keyboard_down)
        Clock.schedule_once(lambda dt: self._update_list(self.vm.ui_items), 0.1)

    def _on_update_data(self, instance, value):
        if 'rv_container' in self.ids:
            self.ids.rv_container.refresh_from_data()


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
        if self.collide_point(*touch.pos):
            self.is_panel_active = True
            return True
            
        return super().on_touch_down(touch)

    def _on_keyboard_down(self, window, key, scancode, codepoint, modifiers):
        return self.vm.handle_key(key, modifiers)
