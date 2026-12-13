"""
Demo: StyledList callbacks + selection modes (fixed scroll & MDI icons).
"""
from __future__ import annotations

from kivy.app import App
from kivy.metrics import dp

from ui_kit.widgets import (
    StyledBoxLayout,
    StyledButton,
    StyledLabel,
    StyledList,
    StyledListItem,
    StyledScrollView,
)


class SandApp(App):
    def build(self):
        self._log_lines: list[str] = []

        root = StyledBoxLayout(
            orientation='vertical',
            style='panel',
            padding=dp(12),
            spacing=dp(8),
            size_hint=(1, 1),
        )

        # --- toolbar ---
        toolbar = StyledBoxLayout(
            orientation='horizontal',
            size_hint_y=None,
            height=dp(48),
            spacing=dp(8),
            style='toolbar',
        )
        toolbar.add_widget(StyledButton(
            text='+ Item', size_hint=(None, None),
            style='tonal-button', on_release=lambda *_: self._add_item(),
        ))
        toolbar.add_widget(StyledButton(
            text='- Last', size_hint=(None, None),
            style='outlined-button', on_release=lambda *_: self._remove_last(),
        ))

        self._mode_btn = StyledButton(
            text='Mode: none', size_hint=(None, None),
            style='text-button', on_release=self._cycle_mode,
        )
        toolbar.add_widget(self._mode_btn)

        toolbar.add_widget(StyledButton(
            text='Clear sel', size_hint=(None, None),
            style='text-button', on_release=lambda *_: self._lst.clear_selection(),
        ))
        toolbar.add_widget(StyledButton(
            text='Clear log', size_hint=(None, None),
            style='text-button', on_release=lambda *_: self._clear_log(),
        ))
        root.add_widget(toolbar)

        # --- split: list | log ---
        split = StyledBoxLayout(
            orientation='horizontal',
            spacing=dp(8),
            style='',
            size_hint=(1, 1),
        )

        # left: list in scroll
        left = StyledScrollView(style='', size_hint=(1, 1))
        
        self._lst = StyledList(
            selection_mode='none',
            show_separators=True,
            separator_inset=16,
            size_hint=(1, None),     # растягиваем по высоте внутри скролла
            style='list',
            padding=[0, 0, 0, dp(16)],
        )
        self._build_list(self._lst)
        left.add_widget(self._lst)
        split.add_widget(left)

        # right: log
        right = StyledBoxLayout(
            orientation='vertical',
            style='panel',
            padding=dp(8),
            spacing=dp(4),
            size_hint=(1, 1),
        )
        right.add_widget(StyledLabel(
            text='Event log', style='title',
            size_hint_y=None, height=dp(32),
        ))
        self._log_box = StyledBoxLayout(
            orientation='vertical',
            size_hint=(1, None),
            auto_size_y=True,
            spacing=dp(2),
        )
        log_scroll = StyledScrollView(style='', size_hint=(1, 1))
        log_scroll.add_widget(self._log_box)
        right.add_widget(log_scroll)
        split.add_widget(right)

        root.add_widget(split)
        self.root = root

        # --- wire callbacks ---
        self._lst.on_click_item = self._on_click_item
        self._lst.on_select_state_changed = self._on_select_state_changed
        self._lst.on_change_selection = self._on_change_selection
        self._lst.on_section_collapse = self._on_section_collapse
        self._lst.bind(on_selection_change=self._on_selection_event)

        self._log('ready', "callbacks wired, mode='none'")
        return root

    def _build_list(self, lst: StyledList):
        lst.add_section('Файлы', allow_folding=True)
        lst.add_section_item('Документ.txt', secondary_text='2 KB',
                             value='doc', icon='file-outline')
        lst.add_section_item('Фото.jpg', secondary_text='1.2 MB',
                             value='photo', icon='image-outline')
        lst.add_section_item('Музыка.mp3', secondary_text='4.5 MB',
                             value='music', icon='music')
        lst.add_section_item('(non selectable)', selectable=False,
                             secondary_text='click still fires',
                             value='node', icon='lock-outline')

        lst.add_separator(inset_left=16)

        lst.add_section('Действия', allow_folding=True)
        lst.add_item('Открыть', value='open', icon='folder-open-outline')
        lst.add_item('Сохранить', value='save', icon='content-save-outline')
        lst.add_item('Выход', value='quit', style='list-item-primary',
                     icon='exit-to-app')

        lst.add_separator(inset_left=16)

        lst.add_section('Без fold', allow_folding=False)
        lst.add_item('item A', value='a', icon='star-outline')
        lst.add_item('item B', value='b', icon='heart-outline')

    def _on_click_item(self, item):
        self._log('on_click_item', f'{item.text!r} value={item.value!r}')

    def _on_select_state_changed(self, item, selected):
        self._log('on_select_state_changed', f'{item.text!r} selected={selected}')

    def _on_change_selection(self, selection):
        self._log('on_change_selection', f'selection={selection!r}')

    def _on_section_collapse(self, section, collapsed):
        self._log('on_section_collapse', f'{section.text!r} collapsed={collapsed}')

    def _on_selection_event(self, *a):
        self._log('on_selection_change (event)',
                  f'selection={self._lst.selection!r}')

    def _add_item(self):
        n = len(self._lst._items)
        item = self._lst.add_item(
            text=f'new item {n}',
            secondary_text='added at runtime',
            value=f'new-{n}',
            icon='plus-circle-outline',
        )
        self._log('add_item', f'{item.text!r}')

    def _remove_last(self):
        items = [it for it in self._lst._items
                 if isinstance(it, StyledListItem)]
        if not items:
            self._log('remove_last', 'nothing to remove')
            return
        last = items[-1]
        self._lst.remove_item(last)
        self._log('remove_item', f'{last.text!r}')

    def _cycle_mode(self, *_):
        modes = ['none', 'single', 'single-toggle', 'multiple']
        cur = self._lst.selection_mode
        nxt = modes[(modes.index(cur) + 1) % len(modes)]
        self._lst.selection_mode = nxt
        self._mode_btn.text = f'Mode: {nxt}'
        self._log('selection_mode', f'{cur!r} -> {nxt!r}')

    def _clear_log(self):
        self._log_box.clear_widgets()
        self._log_lines.clear()

    def _log(self, kind: str, detail: str):
        line = f'[{kind}] {detail}'
        self._log_lines.append(line)
        lbl = StyledLabel(
            text=line,
            style='card-body',
            size_hint=(1, None),
            auto_size_y=True,
            halign='left',
            valign='top',
        )
        lbl.bind(width=lambda *_: setattr(
            lbl, 'text_size', (lbl.width, None)))
        self._log_box.add_widget(lbl, index=len(self._log_box.children))


if __name__ == '__main__':
    SandApp().run()