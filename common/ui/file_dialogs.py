import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.textinput import TextInput


@dataclass(slots=True)
class FileTypeInfo:
    key: str = None
    filters: list[str] = None
    default_file: str = None
    last_load_path: Path = Path.cwd()
    last_save_path: Path = Path.cwd()

SAVE_FILE_TITLE =  "Сохранить файл"
LOAD_FILE_TITLE =  "Загрузить файл"
SELECT_DIR_TITLE = "Select Folder"

class FileDialogs:


   
    _file_types = {
        "default": FileTypeInfo(key= "default", filters=[]),
        "png": FileTypeInfo(key= "png", filters=["*.png"], default_file="myimage.png"),
        "jpg": FileTypeInfo(key= "jpg", filters=["*.jpg"], default_file="myimage.jpg"),
        "json": FileTypeInfo(key= "json", filters=["*.json"], default_file="default.json"),
        "preset": FileTypeInfo(key= "preset", filters=["*.json"], default_file="preset.json"),
        "font" : FileTypeInfo(key= "font", 
                              last_load_path=Path("/System/Library/Fonts/"),
                              last_save_path=Path("/System/Library/Fonts/"),
                              filters=["*.ttf", "*.otf"], 
                              default_file="custom_font.ttf"),
        "project_folder": FileTypeInfo(key="project_folder", filters=[], 
                                       default_file=""),
        "locale": FileTypeInfo(key= "locale", filters=["*.txt, *.json"], default_file="strings.txt")
    }  
  

    @staticmethod
    def select_file_to_save(on_success_cb, 
                            file_type_key ="default", 
                            title = SAVE_FILE_TITLE):
        ''' filters = [".jpg"]'''
        default_file_type = FileDialogs._file_types["default"]
        file_type = FileDialogs._file_types.get(file_type_key, default_file_type) 
        path = str(file_type.last_save_path)
        filters = file_type.filters
        default_file_name = file_type.default_file

        content = BoxLayout(orientation="vertical", spacing="8sp", padding="10sp")
        
        file_chooser = FileChooserListView(path=path, filters=filters if filters else [])
        file_chooser.root_filter = True  # Включаем кэширование папок отдельной строкой
        content.add_widget(file_chooser)

        row_name = BoxLayout(orientation="horizontal", size_hint_y=None, height="40sp")
        row_name.add_widget(Label(text="Имя файла:", size_hint_x=0.25))
        input_name = TextInput(text=default_file_name, multiline=False)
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
        
        popup = Popup(title=title, content=content, size_hint=(0.9, 0.9))
        btn_cancel.bind(on_release=popup.dismiss)
        
        def confirm(inst):
            if input_name.text:
                full_path = os.path.join(file_chooser.path, input_name.text)
                file_type.last_save_path = Path(full_path).parent
                popup.dismiss()
                on_success_cb(full_path)
        btn_save.bind(on_release=confirm); 
        popup.open()

    @staticmethod
    def select_file_to_load(on_success_cb,
                            file_type_key ="default", 
                            title = LOAD_FILE_TITLE):
        default_file_type = FileDialogs._file_types["default"]
        file_type = FileDialogs._file_types.get(file_type_key, default_file_type) 
        path = str(file_type.last_load_path)
        filters = file_type.filters
        
        content = BoxLayout(orientation="vertical", spacing="8sp", padding="10sp")
        
        file_chooser = FileChooserListView(path=path, filters=filters)
        file_chooser.root_filter = True  # Включаем кэширование папок отдельной строкой
        content.add_widget(file_chooser)
        
        row_btns = BoxLayout(orientation="horizontal", size_hint_y=None, height="40sp", spacing="10sp")
        btn_cancel = Button(text="Отмена")
        btn_load = Button(text="Открыть файл", bold=True, background_color=[0.8, 0.6, 0.1, 1])
        row_btns.add_widget(btn_cancel); row_btns.add_widget(btn_load)
        content.add_widget(row_btns)
        
        popup = Popup(title=title, content=content, size_hint=(0.9, 0.9))
        btn_cancel.bind(on_release=popup.dismiss)
        
        def confirm(inst):
            if file_chooser.selection:
                popup.dismiss()
                file_type.last_load_path = Path(file_chooser.selection[0])
                on_success_cb(file_chooser.selection[0])

        btn_load.bind(on_release=confirm); popup.open()

    @staticmethod
    def select_directory(on_success_cb: Callable[[Path], None], 
                         title: str = SELECT_DIR_TITLE,
                         is_load=True) -> None:
        """
        Opens a modal Popup dialog allowing the user to select a directory/folder.
        Triggers the on_success_cb callback with the selected Path object on confirmation.
        """
        content = BoxLayout(orientation="vertical", spacing=10)
        file_type = FileDialogs._file_types["project_folder"]
        path = str(file_type.last_load_path) if is_load else str(file_type.last_save_path)
        file_chooser = FileChooserListView(path=path, dirselect=True, filters=[])
        
        btn_layout = BoxLayout(orientation="horizontal", size_hint_y=0.15, spacing=10)
        
        btn_cancel = Button(text="Cancel", on_press=lambda x: popup.dismiss())
        
        def _on_confirm(instance):
            if file_chooser.selection:
                popup.dismiss()
                path = Path(file_chooser.selection[0])
                if is_load: file_type.last_load_path = path
                else : file_type.last_save_path = path
                on_success_cb(path)

        btn_confirm = Button(text="Select Folder", on_press=_on_confirm)
        
        btn_layout.add_widget(btn_cancel)
        btn_layout.add_widget(btn_confirm)
        
        content.add_widget(file_chooser)
        content.add_widget(btn_layout)
        
        popup = Popup(title=title, content=content, size_hint=(0.9, 0.9))
        popup.open()