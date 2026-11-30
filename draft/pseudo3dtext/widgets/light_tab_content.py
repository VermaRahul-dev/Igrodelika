from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.slider import Slider
from kivy.uix.widget import Widget

from ..vm.pseudo3dtextvm import Pseudo3dTextVM


class LightTabContent(BoxLayout):
    '''Widget to control light and shadow.'''
    def __init__(self, vm: Pseudo3dTextVM, **kwargs):
        super().__init__(**kwargs)
        self.vm = vm
        self.orientation = "vertical"
        self.padding = 12
        self.spacing = 14
        
        self.slider_light_x = self.create_slider("Свет X", -12.0, 12.0, self.vm.light_x, lambda s, v: setattr(self.vm, "light_x", v))
        self.slider_light_y = self.create_slider("Свет Y", -12.0, 12.0, self.vm.light_y, lambda s, v: setattr(self.vm, "light_y", v))
        self.slider_shadow = self.create_slider("Интенсивность тени", 0.0, 1.0, self.vm.shadow_alpha, lambda s, v: setattr(self.vm, "shadow_alpha", v))
        
        self.vm.bind(light_x=lambda inst, val: setattr(self.slider_light_x, "value", val),
                     light_y=lambda inst, val: setattr(self.slider_light_y, "value", val),
                     shadow_alpha=lambda inst, val: setattr(self.slider_shadow, "value", val))
        self.add_widget(Widget())

    def create_slider(self, label_text, min_v, max_v, default_val, bind_func):
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height="26sp")
        lbl = Label(text=label_text, size_hint_x=0.25, text_size=(None, None), halign="left")
        lbl.bind(size=lambda s, w: setattr(lbl, "text_size", (lbl.width, lbl.height)))
        sld = Slider(min=min_v, max=max_v, value=default_val)
        sld.bind(value=bind_func)
        row.add_widget(lbl)
        row.add_widget(sld)
        self.add_widget(row)
        return sld
