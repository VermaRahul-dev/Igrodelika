from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.slider import Slider
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from common.ui.file_dialogs import FileDialogs

from ..vm.pseudo3dtextvm import Pseudo3dTextVM


class TextTabContent(BoxLayout):
    '''Widget to control text properties.'''

    def __init__(self, vm: Pseudo3dTextVM,  **kwargs):
        super().__init__(**kwargs)
        self.vm = vm
        self.orientation = "vertical"
        self.padding = 12
        self.spacing = 14
        
        # Строка 1: Поле ввода текста и кнопка выбора шрифта
        row_text_input = BoxLayout(orientation="horizontal", size_hint_y=None, height="40sp", spacing="8sp")
        self.txt_input = TextInput(text=self.vm.user_text, multiline=False, hint_text="Текст заголовка...")
        self.txt_input.bind(text=lambda inst, val: setattr(self.vm, "user_text", val if val else " "))
        
        btn_font = Button(text="ШРИФТ", bold=True, background_color=[0.6, 0.2, 0.8, 1], size_hint_x=0.3)
        btn_font.bind(on_release=lambda i: FileDialogs.select_file_to_load(lambda path: setattr(self.vm, "current_font", path), "font" ))
        
        row_text_input.add_widget(self.txt_input)
        row_text_input.add_widget(btn_font)
        self.add_widget(row_text_input)
        
        # Строка 2: Кнопки Жирность (Bold) и Скос (Italic)
        row_styles = BoxLayout(orientation="horizontal", size_hint_y=None, height="40sp", spacing="10sp")
        
        self.btn_bold = Button(text="ЖИРНЫЙ: ВКЛ", bold=True, background_color=[0.2, 0.6, 1, 1])
        self.btn_bold.bind(on_release=self.toggle_bold)
        
        self.btn_italic = Button(text="СКОС: ВЫКЛ", bold=True, background_color=[0.5, 0.5, 0.5, 1])
        self.btn_italic.bind(on_release=self.toggle_italic)
        
        row_styles.add_widget(self.btn_bold)
        row_styles.add_widget(self.btn_italic)
        self.add_widget(row_styles)
        
        # Ползунки геометрии
        self.slider_size = self.create_slider("Размер букв", 20.0, 150.0, self.vm.font_size_val, lambda s, v: setattr(self.vm, "font_size_val", v))
        self.slider_spacing = self.create_slider("Интервал букв", 0.0, 4.0, self.vm.letter_spacing, lambda s, v: setattr(self.vm, "letter_spacing", v))
        self.slider_layers = self.create_slider("Качество/Слои", 5.0, 60.0, self.vm.layers_count, lambda s, v: setattr(self.vm, "layers_count", int(v)))
        
        # Реактивная синхронизация UI с изменениями во ViewModel (включая загрузку пресетов!)
        self.vm.bind(user_text=lambda inst, val: setattr(self.txt_input, "text", val),
                     font_size_val=lambda inst, val: setattr(self.slider_size, "value", val),
                     letter_spacing=lambda inst, val: setattr(self.slider_spacing, "value", val),
                     layers_count=lambda inst, val: setattr(self.slider_layers, "value", val),
                     is_bold=self.sync_bold_button,
                     is_italic=self.sync_italic_button)
        
        self.add_widget(Widget())

    def toggle_bold(self, instance):
        self.vm.is_bold = not self.vm.is_bold

    def toggle_italic(self, instance):
        self.vm.is_italic = not self.vm.is_italic

    def sync_bold_button(self, instance, value):
        if value:
            self.btn_bold.text = "ЖИРНЫЙ: ВКЛ"
            self.btn_bold.background_color = [0.2, 0.6, 1, 1] # Синий (активный)
        else:
            self.btn_bold.text = "ЖИРНЫЙ: ВЫКЛ"
            self.btn_bold.background_color = [0.5, 0.5, 0.5, 1] # Серый (пассивный)

    def sync_italic_button(self, instance, value):
        if value:
            self.btn_italic.text = "СКОС: ВКЛ"
            self.btn_italic.background_color = [0.1, 0.8, 0.3, 1] # Зеленый (активный)
        else:
            self.btn_italic.text = "СКОС: ВЫКЛ"
            self.btn_italic.background_color = [0.5, 0.5, 0.5, 1] # Серый (пассивный)

    def create_slider(self, label_text, min_v, max_v, default_val, bind_func):
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height="26sp")
        lbl = Label(text=label_text, size_hint_x=0.25, text_size=(None, None), halign="left")
        lbl.bind(size=lambda s, w: setattr(lbl, 'text_size', (lbl.width, lbl.height)))
        sld = Slider(min=min_v, max=max_v, value=default_val)
        sld.bind(value=bind_func)
        row.add_widget(lbl)
        row.add_widget(sld)
        self.add_widget(row)
        return sld