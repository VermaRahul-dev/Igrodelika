import json

from kivy.event import EventDispatcher
from kivy.properties import (
    BooleanProperty,
    ListProperty,
    NumericProperty,
    ObjectProperty,
    StringProperty,
)

from ..model.pseudo3dtext import Pseudo3dText


class Pseudo3dTextVM(EventDispatcher):
    light_x = NumericProperty(-3.0)
    light_y = NumericProperty(-3.0)
    shadow_alpha = NumericProperty(0.4)
    user_text = StringProperty("MVVM 3D")
    layers_count = NumericProperty(25)
    volume_depth = NumericProperty(0.6)
    letter_spacing = NumericProperty(0.0)
    font_size_val = NumericProperty(60.0)
    current_font = StringProperty("Roboto")
    
    is_bold = BooleanProperty(True)       
    is_italic = BooleanProperty(False)    
    
    text_color = ListProperty([1.0, 1.0, 1.0, 1.0])
    volume_color = ListProperty([0.2, 0.2, 0.2, 1.0])
    bg_color = ListProperty([0.0, 0.0, 0.0, 0.0])
    color_target = StringProperty("text")
    text_data_object = ObjectProperty(None, force_dispatch=True)

    trigger_save_image = StringProperty("", force_dispatch=True)
    

    is_exporitng = BooleanProperty(False)       
    

    def load_from_model(self, model: Pseudo3dText):
        '''Set current state from the given Pseudo3dText object.'''
        self.light_x = model.light_x
        self.light_y = model.light_y
        self.shadow_alpha = model.shadow_alpha
        self.user_text = model.user_text
        self.layers_count = model.layers_count
        self.volume_depth = model.volume_depth
        self.letter_spacing = model.letter_spacing
        self.font_size_val = model.font_size_val
        self.current_font = model.current_font
        self.text_color = list(model.text_color)
        self.volume_color = list(model.volume_color)
        self.bg_color = list(model.bg_color)
        self.is_bold = model.is_bold
        self.is_italic = model.is_italic

    def update_model(self, model: Pseudo3dText):
        '''Save current state to the given Pseudo3dText object.'''
        model.light_x = self.light_x
        model.light_y = self.light_y
        model.shadow_alpha = self.shadow_alpha
        model.user_text = self.user_text
        model.layers_count = int(self.layers_count)
        model.volume_depth = self.volume_depth
        model.letter_spacing = self.letter_spacing
        model.font_size_val = self.font_size_val
        model.current_font = self.current_font
        model.text_color = list(self.text_color)
        model.volume_color = list(self.volume_color)
        model.bg_color = list(self.bg_color)
        model.is_bold = self.is_bold
        model.is_italic = self.is_italic
    
    def save_preset_to_file(self, file_path):
        model = Pseudo3dText()
        self.update_model(model)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(model.to_dict(), f, indent=4, ensure_ascii=False)
    

    def load_preset_from_file(self, file_path):
        with open(file_path, "r", encoding="utf-8") as f:
            loaded_data = json.load(f)
        model = Pseudo3dText()
        model.from_dict(loaded_data)
        self.text_data_object = model # Триггерим глобальное обновление GUI

    # def export_image(self, viewer_widget, file_path, is_jpg=False):
    #     # 1. Переопределяем метод draw_scene на время экспорта, чтобы он пропустил шахматку
    #     def draw_scene_clean(*args):
    #         viewer_widget.canvas.clear()
    #         formatted_text = viewer_widget.get_spaced_text()
    #         for lbl in [viewer_widget.lbl_front, viewer_widget.lbl_shadow, viewer_widget.lbl_volume]:
    #             lbl.text = formatted_text; lbl.font_size = f"{int(self.font_size_val)}sp"
    #             lbl.font_name = self.current_font; lbl.bold = self.is_bold; lbl.italic = self.is_italic
    #             lbl.texture_update()
    #         if not viewer_widget.lbl_front.texture: return
            
    #         tex_size = viewer_widget.lbl_front.texture.size
            
    #         center_x = viewer_widget.x + viewer_widget.width / 2 - tex_size[0] / 2
    #         center_y = viewer_widget.y + viewer_widget.height / 2 - tex_size[1] / 2
            
    #         with viewer_widget.canvas:
    #             # Рисуем ТОЛЬКО цветной фон (белый для JPG или пользовательский)
    #             if is_jpg and sum(self.bg_color[:3]) < 0.05:
    #                 Color(1, 1, 1, 1)
    #             else:
    #                 Color(*self.bg_color)
    #             Rectangle(size=viewer_widget.size, pos=viewer_widget.pos)
                
    #             # Рисуем тень, объем и лицо
    #             Color(0, 0, 0, self.shadow_alpha)
    #             Rectangle(texture=viewer_widget.lbl_shadow.texture, size=tex_size, pos=(center_x - self.light_x * 4, center_y - self.light_y * 4))
    #             Color(*self.volume_color)
    #             for i in range(int(self.layers_count)):
    #                 factor = (int(self.layers_count) - i) * self.volume_depth
    #                 Rectangle(texture=viewer_widget.lbl_volume.texture, size=tex_size, pos=(center_x - self.light_x * factor * 0.1, center_y - self.light_y * factor * 0.1))
    #             Color(*self.text_color)
    #             Rectangle(texture=viewer_widget.lbl_front.texture, size=tex_size, pos=(center_x, center_y))

    #     # 2. Генерируем чистый кадр без шахматки
    #     draw_scene_clean()
        
    #     # 3. Делаем снимок экрана
    #     viewer_widget.export_to_png(file_path)
        
    #     # 4. Возвращаем стандартную отрисовку с шахматкой обратно
    #     viewer_widget.draw_scene()
    #     print(f"[VM] Графика успешно экспортирована: {file_path}")
