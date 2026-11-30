import os

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.textinput import TextInput


class FileManagerService:
    # TODO переделать аргументы, чтобы было просто выбрать файл для сохранения
    @staticmethod
    def show_save_dialog(export_type, on_success_callback):
        """Статический метод: открывает окно сохранения"""
        content = BoxLayout(orientation="vertical", spacing="8sp", padding="10sp")
        
        # ИСПРАВЛЕНО: Убран root_filter из конструктора, чтобы не было краша!
        file_chooser = FileChooserListView(path=os.getcwd(), filters=[f"*.{export_type}"])
        file_chooser.root_filter = True  # Включаем кэширование папок отдельной строкой
        content.add_widget(file_chooser)
        
        default_names = {"png": "3d_headline.png", "jpg": "3d_headline.jpg", "json": "preset.json"}
        row_name = BoxLayout(orientation="horizontal", size_hint_y=None, height="40sp")
        row_name.add_widget(Label(text="Имя файла:", size_hint_x=0.25))
        input_name = TextInput(text=default_names[export_type], multiline=False)
        row_name.add_widget(input_name)
        content.add_widget(row_name)
        
        # Копирование имени при клике
        def on_click(chooser, selection):
            if selection: 
                input_name.text = os.path.basename(selection[0])
        file_chooser.bind(selection=on_click)
        
        row_btns = BoxLayout(orientation="horizontal", size_hint_y=None, height="40sp", spacing="10sp")
        btn_cancel = Button(text="Отмена")
        btn_save = Button(text="Сохранить", bold=True, background_color=[0.2, 0.6, 1, 1])
        row_btns.add_widget(btn_cancel); row_btns.add_widget(btn_save)
        content.add_widget(row_btns)
        
        popup = Popup(title=f"Выбор пути сохранения .{export_type.upper()}", content=content, size_hint=(0.9, 0.9))
        btn_cancel.bind(on_release=popup.dismiss)
        
        def confirm(inst):
            if input_name.text:
                full_path = os.path.join(file_chooser.path, input_name.text)
                popup.dismiss()
                on_success_callback(full_path)
        btn_save.bind(on_release=confirm); 
        popup.open()

    @staticmethod
    def show_load_dialog(file_type, on_success_callback):
        """Статический метод: открывает окно выбора пресета для загрузки"""
        content = BoxLayout(orientation="vertical", spacing="8sp", padding="10sp")
        
        # ИСПРАВЛЕНО: Убран root_filter из конструктора, чтобы не было краша!
        file_chooser = FileChooserListView(path=os.getcwd(), filters=[f"*.{file_type}"])
        file_chooser.root_filter = True  # Включаем кэширование папок отдельной строкой
        content.add_widget(file_chooser)
        
        row_btns = BoxLayout(orientation="horizontal", size_hint_y=None, height="40sp", spacing="10sp")
        btn_cancel = Button(text="Отмена")
        btn_load = Button(text="Открыть файл", bold=True, background_color=[0.8, 0.6, 0.1, 1])
        row_btns.add_widget(btn_cancel); row_btns.add_widget(btn_load)
        content.add_widget(row_btns)
        
        popup = Popup(title=f"Выберите файл .{file_type.upper()} для загрузки", content=content, size_hint=(0.9, 0.9))
        btn_cancel.bind(on_release=popup.dismiss)
        
        def confirm(inst):
            if file_chooser.selection:
                popup.dismiss()
                # Извлекаем чистую строку из списка selection[0] для стабильной загрузки
                on_success_callback(file_chooser.selection[0])
        btn_load.bind(on_release=confirm); popup.open()
