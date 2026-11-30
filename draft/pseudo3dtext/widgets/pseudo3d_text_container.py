
from kivy.graphics import (  # Важно для изоляции матриц
    ClearBuffers,
    ClearColor,
    Color,
    Fbo,
    Rectangle,
)
from kivy.graphics.texture import Texture
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from PIL import Image as PILImage

from ..vm.pseudo3dtextvm import Pseudo3dTextVM


class Pseudo3dTextContainer(Widget): 
    '''Widget to show pseudo 3d text. 
    It uses 3 hidden Label objects to generate a texture with the text.'''
    def __init__(self, vm: Pseudo3dTextVM=None, **kwargs):
        super().__init__(**kwargs)
        self.vm: Pseudo3dTextVM = None
        # Невидимые доноры текстур для GPU
        self.lbl_front = None  
        self.lbl_shadow = None
        self.lbl_volume = None

        # Создаем скрытые Label в памяти, чтобы брать из них сглаженные буквы
        self.lbl_front = Label(markup=True, bold=True)
        self.lbl_shadow = Label(markup=True, bold=True)
        self.lbl_volume = Label(markup=True, bold=True)

        # Создаем FBO буфер. Размер синхронизируем с размером виджета.
        # with_stencilbuffer нужен, чтобы сглаживание шрифтов Label работало корректно
        self.fbo = Fbo(size=self.size, format ='rgba', with_stencilbuffer=True)

        with self.canvas:
            self.fbo_rect = Rectangle(size=self.size, pos=self.pos, texture=self.fbo.texture)
        
        # Привязываем обновление холста к изменению размеров окна
        #self.bind(size=self.draw_scene, pos=self.draw_scene)
        
        if vm:
            self.set_vm(vm)

        self.update_scene()



    # Синхронизируем размеры FBO, если окно Kivy изменило размер
    def on_size(self, instance, value):
        print("ON SIZE")
       # 1. Если fbo уже существовал, убираем старый прямоугольник с экрана
        if self.fbo_rect and self.fbo_rect in self.canvas.children:
            self.canvas.remove(self.fbo_rect)
            
        # 2. ПЕРЕСОЗДАЕМ FBO с чистого листа под НОВЫЙ размер
        # Это гарантирует, что текстура в памяти выделится пиксель в пиксель
        self.fbo = Fbo(size=value, with_stencilbuffer=True)
        
        # 3. Создаем новый прямоугольник отображения на экране
        with self.canvas:
            self.fbo_rect = Rectangle(size=value, pos=self.pos, texture=self.fbo.texture)
            
        # 4. Запускаем отрисовку сцены в новый буфер
        self.update_scene()

    def on_pos(self, instance, value):
        self.fbo_rect.pos = value

    def set_vm(self, vm):
        self.vm = vm
        
        self.vm.bind(
            user_text=self.update_scene, font_size_val=self.update_scene,
            letter_spacing=self.update_scene, current_font=self.update_scene,
            light_x=self.update_scene, light_y=self.update_scene,
            shadow_alpha=self.update_scene, text_color=self.update_scene,
            volume_color=self.update_scene, layers_count=self.update_scene,
            volume_depth=self.update_scene, is_bold=self.update_scene, is_italic=self.update_scene,
            bg_color=self.update_scene,
            trigger_save_image = self.export_image_data
        )
        
        self.vm.bind(text_data_object=self.on_preset_object_loaded)        
        self.update_scene()

    def on_preset_object_loaded(self, instance, new_model_object):
        if not new_model_object: 
            return
            
        self.vm.load_from_model(new_model_object)
        self.update_scene()


    def get_spaced_text(self):
        """Форматирует текст, добавляя микро-пробелы между буквами через markup-теги"""
        if not self.vm or not self.vm.user_text: 
            return " "
        if self.vm.letter_spacing <= 0.05: 
            return self.vm.user_text
        space_size = int(self.vm.letter_spacing * 15)
        return f"[size={space_size}] [/size]".join(list(self.vm.user_text))

    def create_chessboard_pattern(self) -> Texture:
        p = 190; w = 230
        data = bytes([p,p,p,255, w,w,w,255, w,w,w,255, p,p,p,255])
        tex = Texture.create(size=(2, 2))
        tex.blit_buffer(data, colorfmt="rgba", bufferfmt="ubyte")
        tex.wrap = "repeat"
        tex.uvsize = (self.width / 24, self.height / 24)
        return tex

   
    def update_scene(self, *args ):
        self.draw_scene(fbo=self.fbo, is_exporting=False)

    def draw_scene(self, fbo , is_exporting ):
        """Draw the pseudo 3d text."""
        if not self.vm: 
            return

        if fbo is None:
            fbo = self.fbo

        # подготавливаем невидимые маски шрифтов в памяти
        self._prepare_labels()

        # Если Kivy еще не успел создать текстуру букв при старте, выходим
        if not self.lbl_front.texture:
            print("Label TEXTURE NOT READY")
            return
        
        fbo.clear()
        with fbo:
            
            # очистка fbo в прозрачный цвет
            ClearColor(1, 1, 1, 0)
            ClearBuffers()
            
            # центрируем текст
            tex_size = self.lbl_front.texture.size
            center_x = (self.width  - tex_size[0]) / 2
            center_y = (self.height - tex_size[1]) / 2


            # Рисуем шахматный фон
            if not is_exporting:
                self.chess_color = Color(1, 1, 1, 1)
                self.chess_rect = Rectangle(size=self.size, pos=(0,0))
                self.chess_rect.texture = self.create_chessboard_pattern()

            # Рисуем кастомный цветной фон поверх шахматки
            Color(*self.vm.bg_color)
            Rectangle(size=self.size, pos=self.pos)

            # Рисуем МЯГКУЮ ТЕНЬ (на самом дне)
            Color(0, 0, 0, self.vm.shadow_alpha)
            Rectangle(
                texture=self.lbl_shadow.texture, size=tex_size,
                pos=(center_x - self.vm.light_x * 4, center_y - self.vm.light_y * 4)
            )

            # Рисуем 3D-ОБЪЕМ (послойное наслоение от глубокого к переднему)
            Color(*self.vm.volume_color)
            total_layers = int(self.vm.layers_count)
            for i in range(total_layers):
                factor = (total_layers - i) * self.vm.volume_depth
                Rectangle(
                    texture=self.lbl_volume.texture, size=tex_size,
                    pos=(center_x - self.vm.light_x * factor * 0.1, center_y - self.vm.light_y * factor * 0.1)
                )

            # Рисуем ЛИЦЕВОЙ СЛОЙ (на самом верху стопки)
            Color(*self.vm.text_color)
            Rectangle(texture=self.lbl_front.texture, size=tex_size, pos=(center_x, center_y))
 
            # Color(0,1,0,1)
            #Rectangle(pos=(100,100), size=(100,100))
 
        fbo.draw()

    def _prepare_labels(self):
        '''Preparing invisible font masks in memory.'''
        formatted_text = self.get_spaced_text()
        for lbl in [self.lbl_front, self.lbl_shadow, self.lbl_volume]:
            lbl.text = formatted_text
            lbl.font_size = f"{int(self.vm.font_size_val)}sp"
            lbl.font_name = self.vm.current_font
            lbl.bold = self.vm.is_bold
            lbl.italic = self.vm.is_italic
            # Принудительно заставляем Kivy обновить буфер шрифта
            lbl.texture_update()


    def export_image_data(self, instance, file_path):
        if not file_path or not self.fbo:
            return

        export_size = self.fbo.size
        export_fbo = Fbo(size=export_size, format='rgba', with_stencilbuffer=True)
        self.draw_scene(fbo = export_fbo, is_exporting=True)
        
        # сохраняет прозрачный фон для пнг
        self.save_via_pillow(texture=export_fbo.texture, file_path=file_path,flipped=True)
        
        # прозрачность работает если
        # import os
        # os.environ['KIVY_IMAGE'] = 'pil,sdl2'
        #export_fbo.texture.save("myimage.png", flipped=False) 
        
        export_fbo.clear()


    def save_fbo_to_png(self, instance, file_path):
        square_size = 200
        fbo_size = square_size * 2  # 400
        square_pos = ((fbo_size - square_size) / 2, (fbo_size - square_size) / 2)

        # 1. Явный RGBA формат для FBO
        fbo = Fbo(size=(fbo_size, fbo_size), format='rgba')
        fbo.clear()
        with fbo:
            # 2. КЛЮЧЕВОЙ МОМЕНТ: Очищаем прозрачным БЕЛЫМ (1, 1, 1, 0), а не черным!
            # Это решает проблему отображения альфа-канала в Windows/Linux
            ClearColor(1, 1, 1, 0)
            ClearBuffers()
            
            # Рисуем лазурный квадрат
            Color(1, 0.7, 1, 1)
            Rectangle(pos=square_pos, size=(square_size, square_size))

        # Отрендерить FBO
        fbo.draw()

        # 3. Сохраняем текстуру
        self.save_via_pillow(texture=fbo.texture, file_path=file_path,flipped=True)
        
        
        

    def save_via_pillow(self, texture, file_path, flipped=True):
        # Забираем сырые RGBA пиксели из текстуры Kivy
        raw_bytes = texture.pixels
        
        # Создаем изображение в Pillow
        img = PILImage.frombytes("RGBA", texture.size, raw_bytes)
        
        # Kivy по умолчанию переворачивает текстуру (flipped=True).
        # Отражаем ее по вертикали средствами Pillow, если нужно.
        if flipped:
            img = img.transpose(PILImage.FLIP_TOP_BOTTOM)
            
        # Проверяем формат файла по расширению
        if file_path.lower().endswith(('.jpg', '.jpeg')):
            # Для JPEG создаем белую непрозрачную подложку, 
            # чтобы прозрачные места не стали черными
            bg = PILImage.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[3]) # Изолируем альфа-канал как маску
            bg.save(file_path, "JPEG", quality=95)
            print(f"JPEG успешно сохранен на белом фоне: {file_path}")
        else:
            # Для PNG сохраняем "как есть" с честной прозрачностью
            img.save(file_path, "PNG")
            print(f"PNG успешно сохранен с прозрачностью: {file_path}")

# пример смешивания

         #Blending(source_factor='src_alpha', dest_factor='one_minus_src_alpha')
            # # Включаем аддитивное смешивание для последующих объектов
            #Callback(lambda instr: glBlendFunc(GL_SRC_ALPHA, GL_ONE))
            ## Возвращаем стандартное смешивание Kivy для порядка
            #Callback(lambda instr: glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA))

            # СОХРАНЯЕМ МАТРИЦУ ОКНА И ЗАДАЕМ ОРТО-ПРОЕКЦИЮ ПОД РАЗМЕР FBO
            #PushMatrix()
            # Инструкция создает правильную 2D-систему координат строго от 0 до self.width и self.height
            #self.fbo['projection_mat'] = Matrix().view_clip(0, self.width, 0, self.height, -1, 1, 0)
           


        # with fbo:
        #     # Очистка fbo в прозрачный цвет
        #     ClearColor(1, 1, 1, 0)
        #     ClearBuffers()
            
        #     # Центрируем текст
        #     tex_size = self.lbl_front.texture.size
        #     center_x = (fbo_w - tex_size[0]) / 2
        #     center_y = (fbo_h - tex_size[1]) / 2

        #     # Рисуем шахматный фон
        #     if not is_exporting:
        #         Color(1, 1, 1, 1)
        #         Rectangle(size=fbo.size, pos=(0,0), texture=self.create_chessboard_pattern())

        #     # Параметр толщины шрифта в пикселях (можно вынести в self.vm.font_thickness)
        #     # 0 — обычный шрифт, 1-3 — постепенное утолщение
        #     thickness = int(getattr(self.vm, 'font_thickness', 2))

        #     # Вспомогательная функция для отрисовки «жирного» слоя
        #     def draw_bold_layer(texture, base_x, base_y):
        #         if thickness <= 0:
        #             # Если утолщение не требуется, рисуем просто один раз
        #             Rectangle(texture=texture, size=tex_size, pos=(base_x, base_y))
        #         else:
        #             # Рисуем подложку со смещением во все 8 сторон для создания толщины
        #             for dx in range(-thickness, thickness + 1):
        #                 for dy in range(-thickness, thickness + 1):
        #                     Rectangle(texture=texture, size=tex_size, pos=(base_x + dx, base_y + dy))

        #     # 1. Рисуем МЯГКУЮ ТЕНЬ (с учетом толщины)
        #     Color(0, 0, 0, self.vm.shadow_alpha)
        #     shadow_x = center_x - self.vm.light_x * 4
        #     shadow_y = center_y - self.vm.light_y * 4
        #     draw_bold_layer(self.lbl_shadow.texture, shadow_x, shadow_y)

        #     # 2. Рисуем 3D-ОБЪЕМ (послойное наслоение с учетом толщины)
        #     Color(*self.vm.volume_color)
        #     total_layers = int(self.vm.layers_count)
        #     for i in range(total_layers):
        #         factor = (total_layers - i) * self.vm.volume_depth
        #         vol_x = center_x - self.vm.light_x * factor * 0.1
        #         vol_y = center_y - self.vm.light_y * factor * 0.1
        #         draw_bold_layer(self.lbl_volume.texture, vol_x, vol_y)

        #     # 3. Рисуем ЛИЦЕВОЙ СЛОЙ (на самом верху с учетом толщины)
        #     Color(*self.vm.text_color)
        #     draw_bold_layer(self.lbl_front.texture, center_x, center_y)


# Пример скоса

# from kivy.graphics import Fbo, MatrixInstruction, PopMatrix, PushMatrix, Rectangle
# from kivy.graphics.transformation import Matrix


# def render_skewed_text(self, label_texture):
#     # 1. Создаем FBO под размер текстуры текста
#     self.fbo = Fbo(size=label_texture.size)

#     with self.fbo:
#         # Сохраняем текущее состояние матрицы
#         PushMatrix()

#         # Создаем инструкцию матрицы
#         mat_instr = MatrixInstruction()

#         # Вычисляем коэффициент скоса (например, 0.2 — легкий наклон вправо)
#         skew_factor = 0.2

#         # Создаем кастомную матрицу сдвига (Shear Matrix)
#         shear_matrix = Matrix()
#         shear_matrix.set(
#             array=[
#                 1.0,
#                 skew_factor,
#                 0.0,
#                 0.0,
#                 0.0,
#                 1.0,
#                 0.0,
#                 0.0,
#                 0.0,
#                 0.0,
#                 1.0,
#                 0.0,
#                 0.0,
#                 0.0,
#                 0.0,
#                 1.0,
#             ]
#         )

#         # Применяем матрицу к контексту FBO
#         mat_instr.matrix = shear_matrix

#         # Рисуем саму текстуру Label (она отрендерится уже со скосом)
#         Rectangle(texture=label_texture, size=label_texture.size)

#         # Восстанавливаем матрицу обратно
#         PopMatrix()
