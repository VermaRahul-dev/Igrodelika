from kivy.properties import ObjectProperty
from kivy.uix.button import Button
from kivy.uix.stacklayout import StackLayout


class ToolBar(StackLayout):
    vm = ObjectProperty(None)

    def __init__(self, **kwargs):
        kwargs.setdefault('orientation', 'lr-tb')
        kwargs.setdefault('size_hint_y', None)
        kwargs.setdefault('height', '0dp') # Начальная высота панели
        kwargs.setdefault('spacing', '8dp')
        kwargs.setdefault('padding', ['8dp', '4dp', '8dp', '4dp'])
        
        super().__init__(**kwargs)
        self.bind(minimum_height=self.setter('height'))

    def add_tool(self, text, cb, **kwargs):
        kwargs.setdefault('size_hint', (None, None))
        kwargs.setdefault('height', '44dp') # Комфортная высота для клика пальцем/мышкой
        
        btn = Button(text=text, **kwargs)

        def resize_btn(instance, texture_size):
            instance.width = texture_size[0] + 40

        btn.bind(texture_size=resize_btn)
        if cb:
            btn.bind(on_release=lambda instance: cb(self.vm))

        self.add_widget(btn)
