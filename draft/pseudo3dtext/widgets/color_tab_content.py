from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.colorpicker import ColorPicker
from kivy.uix.widget import Widget

from ..vm.pseudo3dtextvm import Pseudo3dTextVM


class ColorTabContent(BoxLayout):
    '''Widget to control colors (front color of text, volume color of text, 
    background color).'''
    def __init__(self, vm: Pseudo3dTextVM = None,  **kwargs):
        super().__init__(**kwargs)
        self.vm = vm
        self.orientation = "vertical"
        self.padding = 12
        self.spacing = 14
        
        # Кнопка переключения цели покраски
        self.btn_target = Button(text="Красим: ТЕКСТ", bold=True, background_color=[0.2, 0.6, 1, 1], size_hint_y=None, height="40sp")
        self.btn_target.bind(on_release=self.toggle_target)
        self.add_widget(self.btn_target)
        
        # Подписываем кнопку на изменение свойства color_target во ViewModel
        self.vm.bind(color_target=self.on_vm_target_change)
        
        self.picker = ColorPicker(size_hint_y=None, height="240sp")
        
        # Подписываем палитру на изменение цвета: когда мы кликаем по кругу, цвет сразу летит во ViewModel
        self.picker.bind(color=self.on_picker_color_select)
        self.add_widget(self.picker)
        
        # Подписываем пикер на изменения во ViewModel (чтобы колесо само крутилось при загрузке JSON пресета)
        self.vm.bind(text_color=self.sync_picker_from_vm, 
                                 volume_color=self.sync_picker_from_vm, 
                                 bg_color=self.sync_picker_from_vm)
        
        # Первичная синхронизация колеса с дефолтным цветом текста
        self.sync_picker_from_vm()
        
        # Распорка вниз для верхнего выравнивания
        self.add_widget(Widget())

    def toggle_target(self, instance):
        if self.vm.color_target == "text":
            self.vm.color_target = "volume"
        elif self.vm.color_target == "volume":
            self.vm.color_target = "bg"
        else:
            self.vm.color_target = "text"

    def on_vm_target_change(self, instance, value):
        if value == "text":
            self.btn_target.text = "Красим: ТЕКСТ"
            self.btn_target.background_color = [0.2, 0.6, 1, 1]
        elif value == "volume":
            self.btn_target.text = "Красим: ОБЪЕМ"
            self.btn_target.background_color = [0.1, 0.8, 0.3, 1]
        else:
            self.btn_target.text = "Красим: ФОН"
            self.btn_target.background_color = [0.9, 0.4, 0.1, 1]
        self.sync_picker_from_vm()

    def sync_picker_from_vm(self, *args):
        """Синхронизирует колесо палитры с цветом из ViewModel (например, при смене вкладки или загрузке JSON)"""
        active_color = self.vm.text_color if self.vm.color_target == "text" else (self.vm.volume_color if self.vm.color_target == "volume" else self.vm.bg_color)
        
        # Отключаем триггер на время программной установки цвета, чтобы не зациклить bind
        self.picker.unbind(color=self.on_picker_color_select)
        self.picker.color = active_color
        self.picker.bind(color=self.on_picker_color_select)

    def on_picker_color_select(self, instance, color_value):
        """Вызывается реактивно, когда вы водите пальцем или мышкой по цветовому кругу Kivy"""
        if self.vm.color_target == "text":
            self.vm.text_color = color_value
        elif self.vm.color_target == "volume":
            self.vm.volume_color = color_value
        else:
            self.vm.bg_color = color_value