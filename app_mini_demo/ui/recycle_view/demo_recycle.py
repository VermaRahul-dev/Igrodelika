"""
Демонстрация StyledRecycleListAdapter с логированием кликов.

Три варианта секций (цикл по 3):
  1. Group #1, #4, ... — с MDI-иконками (folder, music, ...).
  2. Group #2, #5, ... — без иконок (icon=''), текст прижат влево.
  3. Group #3, #6, ... — с пустой иконкой (icon='blank'), текст сдвинут как под иконку.
"""
from kivy.app import App
from kivy.metrics import dp
from kivy.uix.scrollview import ScrollView

from ui_kit import (
    UI, Theme, StyledLabel, StyledButton,
    StyledBoxLayout, StyledRecycleView,
)
from ui_kit.widgets.recycle.styled_recycle_list_adapter import (
    StyledRecycleListAdapter,
)


class RecycleListLogDemoApp(App):
    def build(self):
        UI.apply_theme(Theme(seed='#6750A4', mode='light'))

        self._selection_mode = 'none'
        self._log_lines: list[str] = []

        root = StyledBoxLayout(
            orientation='vertical',
            style='',
            padding=dp(12),
            spacing=dp(8),
            size_hint=(1, 1),
        )

        # --- верхняя панель ---
        bar = StyledBoxLayout(
            orientation='horizontal',
            size_hint_y=None,
            height=dp(56),
            padding=[dp(8), dp(8), dp(8), dp(8)],
            spacing=dp(8),
        )

        self.mode_btn = StyledButton(
            text='mode: none',
            style='tonal-button',
            pos_hint={'center_y': 0.5},
            size_hint_x=None,
            width=dp(180),
        )
        self.mode_btn.bind(on_release=self._cycle_selection_mode)
        bar.add_widget(self.mode_btn)

        self.clear_btn = StyledButton(
            text='Clear selection',
            style='tonal-button',
            pos_hint={'center_y': 0.5},
            size_hint_x=None,
            width=dp(160),
        )
        self.clear_btn.bind(on_release=self._clear_selection)
        bar.add_widget(self.clear_btn)

        root.add_widget(bar)

        # --- экранный лог ---
        log_wrap = StyledBoxLayout(
            orientation='vertical',
            style='card',
            size_hint_y=None,
            height=dp(140),
            padding=dp(8),
            spacing=dp(4),
        )
        log_wrap.add_widget(StyledLabel(
            text='Log:',
            style='title',
            size_hint_y=None,
            height=dp(20),
        ))
        log_scroll = ScrollView(size_hint=(1, 1), do_scroll_x=False)

        self.log_label = StyledLabel(
            text='',
            style='body-medium',
            size_hint=(1, None),
            halign='left',
            valign='top',
            color=(0.2, 0.2, 0.2, 1),
        )

        self.log_label.bind(
            width=lambda inst, w: setattr(inst, 'text_size', (w, None)),
            texture_size=lambda inst, ts: setattr(inst, 'height', ts[1]),
        )
        log_scroll.add_widget(self.log_label)
        log_wrap.add_widget(log_scroll)
        root.add_widget(log_wrap)

        # --- сам список ---
        self.adapter = StyledRecycleListAdapter(
            self._build_data(),
            selection_mode='none',
            show_separator=True,
            separator_inset=dp(0),
            on_click_item=self._on_click_item,
            on_click_index=self._on_click_index,
            on_section_click=self._on_section_click,
            on_change_selection=self._on_change_selection,
        )

        self.rv = StyledRecycleView(
            adapter=self.adapter,
            spacing=dp(0),
            padding_top=dp(8),
            padding_bottom=dp(8),
            padding_x=dp(12),
        )
        root.add_widget(self.rv)

        self._log('demo started. mode=none, 3 section modes: icons / no icons / blank')
        return root

    # ------------------------------------------------------------------ #
    #  Логирование
    # ------------------------------------------------------------------ #

    def _log(self, msg: str) -> None:
        print(f'[RecycleDemo] {msg}')
        self._log_lines.append(msg)
        if len(self._log_lines) > 30:
            self._log_lines = self._log_lines[-30:]
        self.log_label.text = '\n'.join(self._log_lines)

    # ------------------------------------------------------------------ #
    #  Данные (имена глифов MDI)
    # ------------------------------------------------------------------ #

    def _build_data(self):
        glyph_map = {
            'Documents': 'folder',
            'Downloads': 'download',
            'Photos': 'camera',
            'Music': 'music',
            'Videos': 'movie',
            'Projects': 'folder-outline',
            'Cloud sync': 'cloud',
            'Security': 'shield',
            'Updates': 'download',
            'Storage': 'server',
        }

        def icon_for(name: str) -> str:
            return glyph_map.get(name, 'file-outline')

        base_names = [
            'Documents', 'Downloads', 'Photos', 'Music', 'Videos',
            'Projects', 'Cloud sync', 'Security', 'Updates', 'Storage',
        ]

        # 0: обычные иконки | 1: без иконок | 2: пустой глиф 'blank' (сдвиг текста как с иконкой)
        section_modes = [
            ('with icons', 'folder-outline'),
            ('no icons', ''),
            ('blank icon', 'blank'),
        ]

        data: list[dict] = []
        for g in range(200):
            mode_idx = g % 3
            mode_label, section_icon = section_modes[mode_idx]

            data.append({
                'type': 'section',
                'text': f'Group #{g + 1} ({mode_label})',
                'icon': section_icon,
            })

            for k in range(10):
                idx = g * 10 + k
                name = base_names[k % len(base_names)]
                text = f'{name} #{idx}'

                if idx % 4 == 0:
                    text += ' — ' + ('long text that wraps ' * 3).strip()

                secondary = f'описание {idx}' if idx % 3 == 0 else ''

                if mode_idx == 0:
                    item_icon = icon_for(name)
                elif mode_idx == 1:
                    item_icon = ''
                else:
                    item_icon = 'blank'

                data.append({
                    'type': 'item',
                    'text': text,
                    'secondary_text': secondary,
                    'icon': item_icon,
                    'value': idx,
                    'item_id': f'item-{idx}',
                })

            if g % 50 == 49:
                data.append({'type': 'divider'})

        return data

    # ------------------------------------------------------------------ #
    #  Колбэки адаптера → лог
    # ------------------------------------------------------------------ #

    def _on_click_item(self, item):
        self._log(
            f'CLICK item: id={item.item_id!r} value={item.value!r} '
            f'icon={item.icon!r} text={item.text[:40]!r}'
        )

    def _on_click_index(self, index, data, view):
        self._log(
            f'  ↳ index={index} data_text={data.get("text", "")[:40]!r} '
            f'type={data.get("type", "item")!r}'
        )

    def _on_section_click(self, section):
        self._log(f'CLICK section: text={section.text!r}')

    def _on_change_selection(self, selection):
        self._log(f'SELECTION changed: {selection}')

    # ------------------------------------------------------------------ #
    #  Кнопки панели
    # ------------------------------------------------------------------ #

    def _cycle_selection_mode(self, *a):
        order = ['none', 'single', 'single-toggle', 'multiple']
        i = order.index(self._selection_mode)
        self._selection_mode = order[(i + 1) % len(order)]

        self.adapter.clear_selection()
        self.adapter.selection_mode = self._selection_mode
        self.mode_btn.text = f'mode: {self._selection_mode}'
        self._log(f'MODE -> {self._selection_mode}')

    def _clear_selection(self, *a):
        self.adapter.clear_selection()
        self._log('SELECTION cleared by button')


if __name__ == '__main__':
    RecycleListLogDemoApp().run()
