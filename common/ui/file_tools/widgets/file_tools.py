# толбар
# файл навигатор
# поле для ввода имени файла
from kivy.factory import Factory
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.textinput import TextInput

from common.ui.file_navi import *
from common.ui.tool_bar import *


class FileTools(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "vertical"  
        self.spacing = dp(10)
        self.padding = dp(10)

        self.vfs_list = VfsList()
        self.vm = self.vfs_list.vm

        # Тулбар настраивает себя сам! Мы просто создаем его и связываем VM
        self.tool_bar = ToolBar()
        self.tool_bar.vm = self.vfs_list.vm

        # Задаем фиксированную высоту только для текстового поля ввода (например, 40dp)
        self.txt_input = TextInput(multiline=False)
        self.txt_input.size_hint_y = None
        self.txt_input.height = dp(40)

        # Навигатору файлов даем команду занять ВСЁ оставшееся место
        self.vfs_list.size_hint_y = 1 

        # Добавляем виджеты на холст
        self.add_widget(self.tool_bar)
        self.add_widget(self.vfs_list)
        self.add_widget(self.txt_input)
    
    def add_tool(self, text, cb, **kwargs):
        self.tool_bar.add_tool(text=text, cb=cb, **kwargs)   

Factory.register(classname='FileTools', cls=FileTools )