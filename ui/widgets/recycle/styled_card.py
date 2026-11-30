from __future__ import annotations
from kivy.metrics import dp
from kivy.properties import BooleanProperty, StringProperty, NumericProperty, ObjectProperty
from kivy.uix.boxlayout import BoxLayout

#from ui import *
from ...mixins.auto_size_mixin import AutoSizeMixin
from ...mixins.styled_widget_mixin import StyledWidgetMixin
from ..styled_button import StyledButton
from ..styled_icon import StyledIcon
from ..styled_label import StyledLabel

class StyledCardView(StyledWidgetMixin, AutoSizeMixin, BoxLayout):
    """Widget representing a single card for RecycleView."""
    post_id = ObjectProperty(None)
    text_expanded = BooleanProperty(False)

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', 'card')
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('padding', dp(12))
        kwargs.setdefault('spacing', dp(8))
        kwargs.setdefault('size_hint', (None, None))
        kwargs.setdefault('auto_size_y', True)
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        self._on_like_cb = None
        self._on_expand_cb = None

        super().__init__(**kwargs)
        self._init_style(theme, explicit)
        self._build_ui()

    def _build_ui(self):
        # 1. Шапка (Аватар + Имя)
        header = BoxLayout(orientation='horizontal', size_hint_y=None, height=dp(40), spacing=dp(8))
        
        self.avatar = StyledIcon(icon_size=dp(32), size_hint=(None, None), width=dp(32), height=dp(32))
        if hasattr(self.avatar, 'border_radius'):
            self.avatar.border_radius = [dp(16)] # Скругление аватарки
        
        self.author_label = StyledLabel(style='title', size_hint_y=None, height=dp(20), valign='bottom')
        header.add_widget(self.avatar)
        header.add_widget(self.author_label)
        self.add_widget(header)

        # 2. Заголовок
        self.title_label = StyledLabel(style='body-large', size_hint_y=None, bold=True)
        self.add_widget(self.title_label)

        # 3. Текст (умный)
        self.text_label = StyledLabel(style='body-medium', size_hint_y=None, halign='left')
        self.text_label.bind(width=lambda inst, w: setattr(inst, 'text_size', (w, None)))
        self.add_widget(self.text_label)

        # Кнопка развернуть/свернуть
        self.expand_btn = StyledButton(
            text='Развернуть', style='text-button', 
            size_hint=(1, None), height=dp(36)
        )
        self.expand_btn.bind(on_release=self._toggle_expand)
        self.add_widget(self.expand_btn)

        # 4. Медиа-заглушка (сюда можно вешать Image, Video, карусель)
        self.media_box = BoxLayout(size_hint_y=None, height=0) # скрыто по умолчанию
        self.add_widget(self.media_box)

        # 5. Кнопки соц. активности
        actions = BoxLayout(orientation='horizontal', size_hint_y=None, height=dp(40), spacing=dp(4))
        self.like_btn = StyledButton(text='Like', icon='resources/icons/day/heart.png', style='text-button')
        self.like_btn.bind(on_release=lambda *_: self._on_like())
        
        self.share_btn = StyledButton(text='Share', icon='resources/icons/day/share.png', style='text-button')
        self.bookmark_btn = StyledButton(icon='resources/icons/day/bookmark.png', style='icon-button', width=dp(40))
        
        actions.add_widget(self.like_btn)
        actions.add_widget(self.share_btn)
        actions.add_widget(self.bookmark_btn)
        self.add_widget(actions)

    def _toggle_expand(self, *a):
        self.text_expanded = not self.text_expanded
        if self._on_expand_cb:
            self._on_expand_cb(self.post_id, self.text_expanded)

    def _on_like(self):
        if self._on_like_cb:
            self._on_like_cb(self.post_id)


from kivy.factory import Factory
Factory.register('StyledCardView', cls=StyledCardView)