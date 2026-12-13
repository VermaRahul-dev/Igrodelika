from kivy.app import App
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView

# Предполагается, что ваш пакет называется mywidgets
from ui_kit.widgets.styled_card import StyledCard


LONG_TEXT = (
    "Kivy — это библиотека на Python для разработки мультиплатформенных "
    "приложений с поддержкой тач-ввода. StyledCard реализует Material 3 "
    "карточку, которая автоматически скрывает пустые секции: если нет "
    "изображения, автора, текста или кнопок — соответствующие блоки "
    "схлопываются в 0 без лишних отступов.\n\n"
    "Этот длинный текст специально сделан таким образом, чтобы карточка "
    "показала три строки и кнопку «Показать ещё». Нажмите на неё — текст "
    "развернётся полностью, а при повторном нажатии снова свернётся."
)


class DemoRoot(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", **kwargs)

        scroll = ScrollView(size_hint=(1, 1), do_scroll_x=False)
        content = BoxLayout(
            orientation="vertical",
            spacing=dp(12),
            padding=dp(12),
            size_hint=(1, None),
        )
        content.bind(minimum_height=content.setter("height"))

        # --- 1. Полная карточка ---
        full_card = StyledCard(
            source_name="Kivy Docs",
            source_icon="atlas://data/images/defaulttheme/logo",  # замените на свой icon
            author_name="Иван Петров",
            author_icon="",
            date_text="12.05.2025",
            image="https://picsum.photos/800/400",   # интернет-картинка
            media_height=dp(180),
            title="Material 3 карточка с авто-схлопыванием пустых секций",
            body=LONG_TEXT,
            collapsed_lines=3,
            read_more_text="Показать ещё",
            show_less_text="Свернуть",
            actions=[
                {"id": "like",   "icon": "heart-outline", "text": "12", "active": False},
                {"id": "share",  "icon": "share",         "text": "Поделиться", "active": False},
                {"id": "save",   "icon": "bookmark",      "text": "", "active": True},
            ],
            item_id="demo-1",
        )
        full_card.on_action_click = self._on_action
        full_card.on_media_click = self._on_media
        content.add_widget(full_card)

        # --- 2. Карточка только с текстом (без медиа/автора/кнопок) ---
        text_only = StyledCard(
            title="Только заголовок и текст",
            body="Если медиа, автор или кнопки не заданы — эти секции не "
                 "занимают места. Между заголовком и текстом остаётся "
                 "только заданный section_gap.",
            item_id="demo-2",
        )
        content.add_widget(text_only)

        # --- 3. Карточка только с медиа (без заголовка/текста) ---
        media_only = StyledCard(
            image="https://picsum.photos/id/1015/800/400",
            media_height=dp(200),
            item_id="demo-3",
        )
        content.add_widget(media_only)

        # --- 4. Кастомный media_widget ---
        from kivy.uix.label import Label
        custom_media = Label(
            text="[b]Кастомный media_widget[/b]\n(любой Widget)",
            markup=True,
            halign="center",
            valign="middle",
        )
        custom_card = StyledCard(
            title="Слот для произвольного виджета",
            body="Вместо image можно передать media_widget — например, "
                 "видеоплеер, карусель или собственный контейнер.",
            media_widget=custom_media,
            media_height=dp(160),
            item_id="demo-4",
        )
        content.add_widget(custom_card)

        scroll.add_widget(content)
        self.add_widget(scroll)

    # --- обработчики ---
    def _on_action(self, card: StyledCard, action: dict):
        print(f"[action] card={card.item_id} id={action.get('id')} active={action.get('active')}")

        # Пример: переключение «лайка»
        if action.get("id") == "like":
            new_actions = []
            for a in card.actions:
                a = dict(a)
                if a.get("id") == "like":
                    a["active"] = not a.get("active", False)
                    try:
                        n = int(a.get("text") or 0)
                        a["text"] = str(n + (1 if a["active"] else -1))
                    except ValueError:
                        pass
                new_actions.append(a)
            card.actions = new_actions  # триггерит _sync_actions

    def _on_media(self, card: StyledCard):
        print(f"[media] click on card={card.item_id}")


class DemoApp(App):
    def build(self):
        Window.clearcolor = (0.95, 0.95, 0.97, 1)
        return DemoRoot()


if __name__ == "__main__":
    DemoApp().run()