"""SectionPanel — collapsible section (clean Kivy layout approach)."""
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.properties import BooleanProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label

from .editor_factory import create_editor
from .field_row import FieldRow


class SectionPanel(BoxLayout):
    title = StringProperty("")
    collapsed = BooleanProperty(False)

    def __init__(self, title, field_specs, vm,
                 target_provider, initial_node=None, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "vertical"
        self.spacing = dp(2)
        self.size_hint_y = None
        self.title = title
        self.padding = (0, dp(2), 0, dp(2))

        self._header = None
        if title:
            self._header = BoxLayout(
                orientation="horizontal",
                size_hint_y=None,
                height=dp(26),
            )
            with self._header.canvas.before:
                Color(0.22, 0.22, 0.24, 1)
                self._hbg = Rectangle(pos=self._header.pos, size=self._header.size)
            self._header.bind(
                pos=lambda w, p: setattr(self._hbg, "pos", p),
                size=lambda w, s: setattr(self._hbg, "size", s),
            )

            self._arrow = Label(
                text="▼", size_hint_x=None, width=dp(20),
                bold=True, font_size="13sp", color=(0.85, 0.85, 0.85, 1),
            )
            self._title_lbl = Label(
                text=title, halign="left", valign="middle",
                bold=True, font_size="15sp", color=(0.95, 0.95, 0.95, 1),
                padding=(dp(8), 0, 0, 0),
            )
            self._title_lbl.bind(
                size=lambda w, s: setattr(w, "text_size", (w.width - dp(8), None))
            )
            self._header.add_widget(self._arrow)
            self._header.add_widget(self._title_lbl)
            self.add_widget(self._header)

        self._body = BoxLayout(orientation="vertical", spacing=dp(2), size_hint_y=None)
        # Позволяем телу расти под детей
        self._body.bind(minimum_height=self._body.setter("height"))

        for key, spec in field_specs.items():
            ed = create_editor(spec)
            self._body.add_widget(FieldRow(
                key, spec, ed, vm,
                target_provider=target_provider,
                initial_node=initial_node,
            ))
            
        self.add_widget(self._body)

        # Высота всей секции зависит от header + body
        self.bind(minimum_height=self._update_panel_height)
        
        # Начальный расчет
        Clock.schedule_once(lambda dt: self._update_panel_height(), 0)

    def _update_panel_height(self, *a):
        header_h = self._header.height if self._header else 0
        # Если свернуто, высота панели = только header
        # Если развернуто, header + height тела (которое равно его minimum_height)
        self.height = header_h + (0 if self.collapsed else self._body.height)

    def on_touch_down(self, touch):
        if self._header is not None and self._header.collide_point(*touch.pos):
            self.collapsed = not self.collapsed
            self._arrow.text = "▶" if self.collapsed else "▼"
            
            # Прячем тело: height=0, opacity=0
            self._body.opacity = 0 if self.collapsed else 1
            self._body.height = 0 if self.collapsed else self._body.minimum_height
            
            self._update_panel_height()
            
            # Форсируем ScrollView пересчитать контент
            if self.parent:
                self.parent.do_layout()
            return True
            
        if self.collapsed and self._body.collide_point(*touch.pos):
            return True
        return super().on_touch_down(touch)