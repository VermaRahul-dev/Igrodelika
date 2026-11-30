from pathlib import Path

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.tabbedpanel import TabbedPanel, TabbedPanelItem

from common.localization.localization_manager import LocalizationManager

from ..vm.pseudo3dtextvm import Pseudo3dTextVM
from .color_tab_content import ColorTabContent
from .files_tab_content import FilesTabContent
from .light_tab_content import LightTabContent
from .pseudo3d_text_container import Pseudo3dTextContainer
from .text_tab_content import TextTabContent


class Pseudo3dTextTool(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        my_locale_dir = Path(__file__).parent.parent / "res" / "locale"
        LocalizationManager.register_widget(self, local_locale_dir=my_locale_dir)

        self.orientation = "vertical"
        
       
        self.vm: Pseudo3dTextVM = Pseudo3dTextVM()


        self.text_3d_viewer = Pseudo3dTextContainer(vm=self.vm)
        self.add_widget(self.text_3d_viewer)

        self.panel = TabbedPanel(do_default_tab=False, size_hint_y=None, height="390sp")
        
        tab_color = TabbedPanelItem(text="Цвет")
        tab_color.add_widget(ColorTabContent(vm=self.vm))
        self.panel.add_widget(tab_color)

        tab_text = TabbedPanelItem(text="Текст")
        tab_text.add_widget(TextTabContent(vm=self.vm))
        self.panel.add_widget(tab_text)

        tab_light = TabbedPanelItem(text="Свет")
        tab_light.add_widget(LightTabContent(vm=self.vm))
        self.panel.add_widget(tab_light)

        tab_export = TabbedPanelItem(text="Файлы")
        tab_export.add_widget(FilesTabContent(vm=self.vm, viewer_widget=self.text_3d_viewer))
        self.panel.add_widget(tab_export)

        
        self.add_widget(self.panel)
        #todo


    def retranslate_ui(self):
         """
        [Каскадный перевод] 
        Обновляет шапку главного виджета и передает команду вглубь, во вкладки!
        """
        # 1. Обновляем собственные тексты главного виджета (например, названия самих вкладок)
        # self.tab_font.text = _("widget.text_tool.tab_font_title")
        # self.tab_matrix.text = _("widget.text_tool.tab_matrix_title")
        
        # 2. ПЕРЕДАЕМ СИГНАЛ ДАЛЬШЕ: каскадом вызываем перевод у дочерних вкладок!
        # if hasattr(self, 'tab_font'):
        #     self.tab_font.retranslate_ui()
        # if hasattr(self, 'tab_matrix'):
        #     self.tab_matrix.retranslate_ui()
        # pass


    def on_parent(self, widget, parent):
        """
        Kivy triggers this automatically whenever the widget is added to 
        or removed from any layout container.
        """
        if parent is not None:
            LocalizationManager.register_widget(self, local_locale_dir=self._locale_dir)
            self.retranslate_ui()
            print(f"[Lifecycle] {self.__class__.__name__} added to screen. Registered.")
        else:
            # Removed from screen -> trigger cleanup automatically!
            self.on_destroy()

    def on_destroy(self):
        """Core cleanup method. Can be called manually in tests or auto via on_parent."""
        LocalizationManager.unregister_widget(self)