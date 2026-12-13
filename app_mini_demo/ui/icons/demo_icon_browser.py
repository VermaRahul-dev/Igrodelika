# demos/icon_browser_demo.py
"""
Icon browser demo with toolbar filters (All / Filled / Outline),
theme seed/mode picker, text search, Clipboard copy on row click, and logging.
"""
from kivy.app import App
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.popup import Popup

from ui_kit import (
    UI, Theme, StyledBoxLayout, StyledButton, StyledLabel, StyledIcon,
    StyledRecycleView, StyledTextInput, StyledToolBar,
)
from ui_kit.widgets.recycle.styled_recycle_list_adapter import StyledRecycleListAdapter
from ui_kit.widgets.list import StyledListItem

from font_kit.ic_definitions import md_icons as MDI_GLYPHS


class IconBrowserApp(App):
    def build(self):
        self._theme_seed = '#A48550'
        self._theme_mode = 'light'
        UI.apply_theme(Theme(seed=self._theme_seed, mode=self._theme_mode))

        self.active_filter = 'all'
        self._search_ev = None
        self._status_ev = None
        self._tool_buttons = {}

        root = StyledBoxLayout(
            orientation='vertical',
            style='',
            padding=dp(12),
            spacing=dp(8),
            size_hint=(1, 1),
        )

        # ---------- Toolbar ----------
        toolbar = StyledToolBar(
            tool_action=self._on_tool_action,
            size_hint_y=None,
            height=dp(56),
        )
        self._tool_buttons['all'] = toolbar.add_tool(
            text='All', icon='apps', style='tonal-button', tool_id='all',
        )
        self._tool_buttons['filled'] = toolbar.add_tool(
            text='Filled', icon='folder', style='outlined-button', tool_id='filled',
        )
        self._tool_buttons['outline'] = toolbar.add_tool(
            text='Outline', icon='folder-outline', style='outlined-button', tool_id='outline',
        )
        self._tool_buttons['clear'] = toolbar.add_tool(
            icon='close-circle-outline', tool_id='clear',
        )
        self._tool_buttons['theme'] = toolbar.add_tool(
            text='Theme', icon='palette', style='outlined-button', tool_id='theme',
        )
        self._sync_toolbar_selection()
        root.add_widget(toolbar)

        # ---------- Search ----------
        search_row = BoxLayout(
            orientation='horizontal',
            size_hint_y=None, height=dp(56), spacing=dp(8),
        )
        search_row.add_widget(StyledIcon(
            source='magnify', icon_size=dp(24),
            role='on_surface_variant', pos_hint={'center_y': 0.5},
        ))
        self.search = StyledTextInput(
            hint_text='Search icon...',
            size_hint_x=1, size_hint_y=None, height=dp(48),
            multiline=False,
        )
        self.search.bind(text=self._on_search)
        search_row.add_widget(self.search)
        root.add_widget(search_row)

        # ---------- Status ----------
        self.status_label = StyledLabel(
            text='', style='body-small',
            size_hint_y=None, height=dp(24),
        )
        root.add_widget(self.status_label)

        # ---------- Adapter ----------
        self.adapter = StyledRecycleListAdapter(
            items=[],
            item_style='list-item',
            show_separator=True,
            separator_inset=dp(48),
        )
        self.adapter._custom_item_factory = self._make_item
        self.adapter._custom_item_binder = self._bind_item
        self.adapter.on_click_item = self._on_item_click

        # ---------- List ----------
        self.rv = StyledRecycleView(
            adapter=self.adapter,
            padding_x=dp(8), padding_top=dp(4), padding_bottom=dp(4),
            spacing=0,
            border_width=[2, 2, 2, 2],
            border_color=Theme.shared.palette['outline_variant'],
        )
        root.add_widget(self.rv)

        self._refresh()
        return root

    # ------------------------------------------------------------------ #
    #  Theme picker
    # ------------------------------------------------------------------ #

    def _open_theme_picker(self):
        presets = [
            ('Gold', '#A48550'),
            ('Purple', '#6750A4'),
            ('Green', '#2E7D32'),
            ('Blue', '#1565C0'),
            ('Teal', '#00695C'),
            ('Crimson', '#B3261E'),
            ('Orange', '#E65100'),
            ('Indigo', '#283593'),
        ]

        content = StyledBoxLayout(
            orientation='vertical',
            style='panel',
            padding=dp(16),
            spacing=dp(12),
        )

        popup = Popup(
            title='Select Theme Seed & Mode',
            content=content,
            size_hint=(None, None),
            size=(dp(320), dp(320)),
        )

        # Переключатель Light / Dark
        mode_row = BoxLayout(
            orientation='horizontal',
            size_hint_y=None,
            height=dp(40),
            spacing=dp(8),
        )
        for mode_name in ('light', 'dark'):
            btn = StyledButton(
                text=mode_name.capitalize(),
                style='tonal-button' if self._theme_mode == mode_name else 'outlined-button',
                size_hint=(1, 1),
            )
            btn.bind(on_release=lambda inst, m=mode_name: self._set_theme(mode=m, popup=popup))
            mode_row.add_widget(btn)
        content.add_widget(mode_row)

        # Сетка seed-цветов
        grid = GridLayout(cols=2, spacing=dp(8), size_hint=(1, 1))
        for label, hex_code in presets:
            btn = StyledButton(
                text=label,
                style='button',
                background_color=hex_code,
                color=(1, 1, 1, 1),
                size_hint=(1, None),
                height=dp(40),
            )
            btn.bind(on_release=lambda inst, c=hex_code: self._set_theme(seed=c, popup=popup))
            grid.add_widget(btn)
        content.add_widget(grid)

        popup.open()

    def _set_theme(self, seed=None, mode=None, popup=None):
        if seed is not None:
            self._theme_seed = seed
        if mode is not None:
            self._theme_mode = mode

        UI.apply_theme(Theme(seed=self._theme_seed, mode=self._theme_mode))

        if hasattr(self, 'rv'):
            self.rv.border_color = Theme.shared.palette['outline_variant']

        if popup is not None:
            popup.dismiss()
    # ------------------------------------------------------------------ #
    #  Toolbar / filter
    # ------------------------------------------------------------------ #

    def _on_tool_action(self, tool_id):
        print(f"[tool] {tool_id}")
        if tool_id == 'theme':
            self._open_theme_picker()
            return
        if tool_id == 'clear':
            self.active_filter = 'all'
            self.search.text = ''
            self._sync_toolbar_selection()
            self._refresh()
            return
        if tool_id in ('all', 'filled', 'outline'):
            if self.active_filter == tool_id and tool_id != 'all':
                self.active_filter = 'all'
            else:
                self.active_filter = tool_id
            self._sync_toolbar_selection()
            self._refresh()

    def _sync_toolbar_selection(self):
        for key in ('all', 'filled', 'outline'):
            btn = self._tool_buttons.get(key)
            if btn is not None:
                btn.selected = (key == self.active_filter)

    # ------------------------------------------------------------------ #
    #  Adapter helpers
    # ------------------------------------------------------------------ #

    def _make_item(self):
        item = StyledListItem(
            style='list-item',
            size_hint=(None, None),
            auto_size_y=True,
        )
        item.icon_size = dp(32)
        return item

    def _bind_item(self, view, index, item):
        print(f"[bind] idx={index} name={item.get('name')!r}")
        view.text = item['name']
        view.secondary_text = item['code']
        view.icon = item['name']
        if hasattr(view, '_primary'):
            view._primary.font_size = dp(16)
            view._primary.bold = False

    # ------------------------------------------------------------------ #
    #  Click / clipboard
    # ------------------------------------------------------------------ #

    def _on_item_click(self, view):
        text = getattr(view, 'text', None)
        item_id = getattr(view, 'item_id', None)
        print(f"[click] view={view!r} text={text!r} item_id={item_id!r}")

        name = (text or item_id or '').strip()
        if not name:
            print("[click] name is empty — skip")
            return

        try:
            Clipboard.copy(name)
            pasted = Clipboard.paste()
            print(f"[click] copied {name!r}, paste={pasted!r}")
        except Exception as e:
            print(f"[click] Clipboard error: {e}")
            return

        self._show_copied_status(name)

    def _show_copied_status(self, name):
        if self._status_ev is not None:
            self._status_ev.cancel()
        total = len(self.adapter.items)
        self.status_label.text = f"Found icons: {total} — copied: {name}"
        self._status_ev = Clock.schedule_once(
            lambda dt: self._update_count_status(), 2.0
        )

    def _update_count_status(self):
        total = len(self.adapter.items)
        self.status_label.text = (
            f"Found icons: {total} (click row to copy name)"
        )

    # ------------------------------------------------------------------ #
    #  Search / refresh
    # ------------------------------------------------------------------ #

    def _on_search(self, instance, value):
        if self._search_ev is not None:
            self._search_ev.cancel()
        self._search_ev = Clock.schedule_once(lambda dt: self._refresh(), 0.15)

    def _refresh(self):
        query = (self.search.text if hasattr(self, 'search') else '').lower().strip()
        mode = self.active_filter

        items = []
        for idx, (name, glyph) in enumerate(MDI_GLYPHS.items()):
            low = name.lower()
            if mode == 'outline' and not low.endswith('-outline'):
                continue
            if mode == 'filled' and low.endswith('-outline'):
                continue
            if query and query not in low:
                continue
            code = f"U+{ord(glyph):05X}" if len(glyph) == 1 else ''
            items.append({
                'name': name,
                'code': code,
                'item_id': name,
            })
        self.adapter.items = items
        self.adapter.notify_data_changed()
        self._update_count_status()


if __name__ == '__main__':
    IconBrowserApp().run()
