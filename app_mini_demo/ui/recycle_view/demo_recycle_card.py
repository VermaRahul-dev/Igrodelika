# demos/card_feed_demo.py
"""
IN Development
Демонстрация StyledRecycleCardAdapter.
Показывает:
  - аватарки, авторов, заголовки
  - умный текст: длинный сворачивается до 3 строк с кнопкой «Развернуть»
  - заглушку под медиа (image / gallery / video)
  - кнопки соц. активности (like / share / bookmark)
  - колбэки on_like и on_expand
  - пересчёт высоты при разворачивании/сворачивании
"""
from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.scrollview import ScrollView

from ui_kit import (
    UI, Theme, StyledLabel, StyledBoxLayout,
    StyledRecycleView,
)
from ui_kit.widgets.recycle.styled_recycle_card_adapter import (
    StyledRecycleCardAdapter,
)

ICONS = 'resources/icons/day/'


class CardFeedDemoApp(App):
    def build(self):
        UI.apply_theme(Theme(seed='#6750A4', mode='light'))

        root = StyledBoxLayout(
            orientation='vertical', style='',
            padding=dp(8), spacing=dp(8), size_hint=(1, 1),
        )

        # Мини-лог внизу (последние действия)
        self._log_lines = []
        self.log_label = StyledLabel(
            text='', style='body-small',
            size_hint_y=None, height=dp(60),
            halign='left', valign='top',
            color=(0.2, 0.2, 0.2, 1),
        )
        self.log_label.bind(
            width=lambda inst, w: setattr(inst, 'text_size', (w, None)),
        )

        self.adapter = StyledRecycleCardAdapter(
            self._generate_posts(),
            on_like=self._handle_like,
            on_expand=self._handle_expand,
        )

        self.rv = StyledRecycleView(
            adapter=self.adapter,
            padding_x=dp(12),
            padding_top=dp(8),
            padding_bottom=dp(8),
            spacing=dp(8),
        )
        root.add_widget(self.rv)

        # Лог под списком
        root.add_widget(self.log_label)

        self._log('feed ready')
        return root

    # ------------------------------------------------------------------ #
    #  Данные
    # ------------------------------------------------------------------ #

    def _generate_posts(self):
        authors = [
            'Alice', 'Bob', 'Charlie', 'Diana', 'Eve',
            'Frank', 'Grace', 'Heidi', 'Ivan', 'Judy',
        ]
        long_text = (
            'Это длинный пост, который должен сворачиваться до трёх строк '
            'по умолчанию. При нажатии «Развернуть» карточка плавно '
            'увеличивается, показывая весь текст. Аналогично ведут себя '
            'реальные ленты в соцсетях: сначала вы видите превью, а '
            'потом раскрываете содержимое по клику. ' * 3
        )
        short_text = 'Короткий пост — раскрывать нечего.'

        posts = []
        for i in range(40):
            media = None
            if i % 3 == 0:
                media = 'image'
            elif i % 7 == 0:
                media = 'gallery'
            elif i % 11 == 0:
                media = 'video'

            posts.append({
                'id': i,
                'author': authors[i % len(authors)],
                'avatar': ICONS + 'user.png',
                'title': f'Запись #{i + 1}',
                'text': long_text if i % 2 == 0 else short_text,
                'media_type': media,
                'likes': (i * 7) % 100,
                'liked': False,
                '_expanded': False,
            })
        return posts

    # ------------------------------------------------------------------ #
    #  Колбэки
    # ------------------------------------------------------------------ #

    def _handle_like(self, post_id):
        item = next(p for p in self.adapter.items if p['id'] == post_id)
        item['liked'] = not item.get('liked', False)
        item['likes'] += 1 if item['liked'] else -1
        self._log(
            f'LIKE post {post_id}: liked={item["liked"]} total={item["likes"]}'
        )
        # Обновляем только эту карточку
        idx = self.adapter.items.index(item)
        self.adapter.notify_item_changed(idx)

    def _handle_expand(self, post_id, is_expanded):
        item = next(p for p in self.adapter.items if p['id'] == post_id)
        item['_expanded'] = is_expanded
        self._log(f'EXPAND post {post_id} -> {is_expanded}')

        idx = self.adapter.items.index(item)

        # Пересчитываем высоту и просим recycle-view перестроиться
        new_h = self.adapter.estimate_height(idx, item, 'card')
        if self.adapter._rv is not None:
            self.adapter._rv._heights[idx] = new_h
            self.adapter._rv._measured[idx] = False
            self.adapter._rv._rebuild_offsets()
            self.adapter._rv._schedule_layout()

        # Также перебиндиваем карточку, чтобы обновился текст
        self.adapter.notify_item_changed(idx)

    def _log(self, msg):
        print('[CardFeed]', msg)
        self._log_lines.append(msg)
        if len(self._log_lines) > 4:
            self._log_lines = self._log_lines[-4:]
        self.log_label.text = '\n'.join(self._log_lines)


if __name__ == '__main__':
    CardFeedDemoApp().run()