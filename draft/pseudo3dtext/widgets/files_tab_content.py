
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.widget import Widget

from common.ui.file_dialogs import FileDialogs

from ..vm.pseudo3dtextvm import Pseudo3dTextVM


class FilesTabContent(BoxLayout):
    def __init__(self, vm: Pseudo3dTextVM, viewer_widget, **kwargs):
        super().__init__(**kwargs)
        self.vm: Pseudo3dTextVM = vm
        self.viewer_widget = viewer_widget # Ссылка на холст только для снимков экрана
        self.orientation = "vertical"
        self.padding = 12
        self.spacing = 14
        
        # Кнопка PNG — вызывает метод экспортной графики напрямую из vm
        btn_png = Button(text="ЭКСПОРТ В PNG", bold=True, background_color=[0.2, 0.8, 0.3, 1], size_hint_y=None, height="45sp")
        btn_png.bind(on_release=lambda i: FileDialogs.select_file_to_save(lambda path: setattr(self.vm, "trigger_save_image", path) if path else None, "png"))

        #btn_png.bind(on_release=lambda i: FileDialogs.select_file_to_save( lambda path: self.vm.trigger_save_image := path , "png"))
        self.add_widget(btn_png)
        
        # Кнопка JPG
        btn_jpg = Button(text="ЭКСПОРТ В JPG", bold=True, background_color=[0.9, 0.2, 0.2, 1], size_hint_y=None, height="45sp")
        btn_jpg.bind(on_release=lambda i: FileDialogs.select_file_to_save(lambda path: setattr(self.vm, "trigger_save_image", path) if path else None, "jpg"))
        self.add_widget(btn_jpg)
        
        # Кнопки JSON пресетов — ИСПРАВЛЕНО: Дёргают методы vm НАПРЯМУЮ, без main_screen!
        row_json = BoxLayout(orientation="horizontal", size_hint_y=None, height="45sp", spacing="10sp")
        btn_save = Button(text="СОХРАНИТЬ ПРЕСЕТ", bold=True, background_color=[0.1, 0.6, 0.8, 1])
        btn_save.bind(on_release=lambda i: FileDialogs.select_file_to_save(self.vm.save_preset_to_file, "preset"))
        
        btn_load = Button(text="ЗАГРУЗИТЬ ПРЕСЕТ", bold=True, background_color=[0.8, 0.6, 0.1, 1])
        btn_load.bind(on_release=lambda i: FileDialogs.select_file_to_load(self.vm.load_preset_from_file, "preset", ))
        
        row_json.add_widget(btn_save)
        row_json.add_widget(btn_load)
        self.add_widget(row_json)
        self.add_widget(Widget())

    # def execute_png(self, full_path):
    #     # Экспортируем весь наш выделенный графический виджет
    #     self.viewer_widget.export_to_png(full_path)

    # def execute_jpg(self, full_path):
    #     # В этой логике на холсте фон меняется динамически во VM, 
    #     # поэтому просто делаем экспорт виджета
    #     self.viewer_widget.export_to_png(full_path)

    # def open_save_dialog(self, export_type):
    #     """Создает окно Kivy сохранения: имя файла автоматически меняется при клике на список"""
    #     content = BoxLayout(orientation="vertical", spacing="8sp", padding="10sp")
        
    #     file_chooser = FileChooserListView(path=os.getcwd(), filters=[f"*.{export_type}"])
    #     file_chooser.root_filter = True  # Включаем жесткое кэширование путей на диске    
    #     content.add_widget(file_chooser)
 
    #     default_names = {"png": "3d_headline.png", "jpg": "3d_headline.jpg", "json": "preset.json"}
    #     row_name = BoxLayout(orientation="horizontal", size_hint_y=None, height="40sp")
    #     row_name.add_widget(Label(text="Имя файла:", size_hint_x=0.25))
    #     input_name = TextInput(text=default_names[export_type], multiline=False)
    #     row_name.add_widget(input_name)
    #     content.add_widget(row_name)
        
    #     def on_file_click(chooser, selection):
    #         if selection:
    #             # Извлекаем чистое имя файла из выбранного пути
    #             input_name.text = os.path.basename(selection[0])
                
    #     file_chooser.bind(selection=on_file_click)
