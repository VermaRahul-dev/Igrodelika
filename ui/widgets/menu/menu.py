"""
StyledMenu — popup panel with StyledMenuItem rows and nested submenus.

Added directly to Window, so it floats above any layout. Submenus open
beside their anchor item (right if it fits, else left) — desktop style.

Attachment API
--------------
    menu.attach_context(widget)     # right-click inside widget → open at cursor
    menu.attach_dropdown(button)    # left-click on button → open under it

attach_context works on ANY widget (including ScrollView), regardless of
the order of attach calls. Right-clicks are handled centrally via a
single Window.on_touch_down hook that picks the deepest widget under
the cursor (a nested widget always wins over its parent).

Global registry
---------------
StyledMenu._open_menus is a WeakSet of root menus currently open. Opening
a menu closes the others (single open menu at a time across the app).

Close behaviour
---------------
    click inside       → item handles it
    click outside:
        left           → close, swallow (modal)
        right          → close, pass through (host can reopen at cursor)
    Esc                → close
    window resize      → close
"""
from __future__ import annotations

import weakref
from pathlib import Path
from typing import Any

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.factory import Factory
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty, ObjectProperty
from kivy.uix.boxlayout import BoxLayout

from ...mixins.styled_widget_mixin import StyledWidgetMixin
from ..layouts.styled_scroll_view import StyledScrollView
from ..styled_divider import StyledDivider
from ..styled_label import StyledLabel
from .menu_item import StyledMenuItem
from asset_kit.manager.asset_manager import AssetManager
from asset_kit.menu_parser import MenuParser


class StyledMenu(StyledWidgetMixin, BoxLayout):
    """Popup menu panel with action items and nested submenus."""

    # ----- global registry of root menus currently open -----
    _open_menus: weakref.WeakSet = weakref.WeakSet()

    # ----- context-menu bindings: list of (widget_ref, menu_ref) -----
    _context_bindings: list = []
    _context_hook_bound: bool = False

    on_item_click = ObjectProperty(None, allownone=True)
    on_close = ObjectProperty(None, allownone=True)

    is_open = BooleanProperty(False)
    modal = BooleanProperty(False)
    min_width = NumericProperty(dp(160))
    max_width = NumericProperty(dp(600))
    max_height = NumericProperty(None, allownone=True)

    def __init__(self, theme=None, data=None, **kwargs):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', 'menu')
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('size_hint', (None, None))
        kwargs.setdefault('padding', [dp(4), dp(4), dp(4), dp(4)])
        kwargs.setdefault('spacing', 0)
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        self._entries: list[Any] = []
        self._submenu: StyledMenu | None = None
        self._submenu_anchor: StyledMenuItem | None = None
        self._parent_menu: StyledMenu | None = None
        self._root_menu: StyledMenu | None = None
        self._path_prefix: list[str] = []

        self._touch_bound = False
        self._key_bound = False
        self._resize_bound = False
        self._programmatic_scroll = False

        super().__init__(**kwargs)

        self._anchor = None
        self._anchor_align = 'left'
        self._anchor_offset = (0, 0)
        self.bind(height=self._on_menu_height_changed)

        self._scroll = StyledScrollView(
            style='',
            do_scroll_x=False,
            do_scroll_y=True,
            size_hint=(1, 1),
        )
        self._box = BoxLayout(
            orientation='vertical',
            size_hint=(1, None),
            spacing=self.spacing,
        )
        self._box.bind(minimum_height=self._box.setter('height'))
        self.bind(spacing=self._box.setter('spacing'))
        self.bind(max_height=self._update_height)
        self._scroll.bind(scroll_y=self._on_menu_scroll)

        self._scroll.add_widget(self._box)
        super().add_widget(self._scroll)

        self.bind(pos=self._redraw, size=self._redraw)
        self._init_style(theme, explicit)

        if data is not None:
            self.load(data)

        Clock.schedule_once(self._redraw, 0)

    # ------------------------------------------------------------------ #
    #  Class-level: global registry
    # ------------------------------------------------------------------ #

    @classmethod
    def close_all_menus(cls) -> None:
        for m in list(cls._open_menus):
            m.close_all()

    # ------------------------------------------------------------------ #
    #  Class-level: centralised context-menu dispatch
    # ------------------------------------------------------------------ #

    @classmethod
    def _widget_depth(cls, widget) -> int:
        depth = 0
        node = widget
        while node is not None and node is not Window:
            depth += 1
            parent = getattr(node, 'parent', None)
            if parent is node:
                break
            node = parent
        return depth

    @classmethod
    def _dispatch_context_touch(cls, window, touch):
        if getattr(touch, 'button', None) != 'right':
            return False

        hits = []
        alive = []
        mx, my = touch.pos

        for w_ref, m_ref in cls._context_bindings:
            w = w_ref()
            m = m_ref()
            if w is None or m is None:
                continue
            alive.append((w_ref, m_ref))
            if (w.get_root_window() is None
                    or getattr(w, 'disabled', False)
                    or getattr(w, 'opacity', 1) <= 0):
                continue

            wx, wy = w.to_window(w.x, w.y)
            if (wx <= mx <= wx + w.width) and (wy <= my <= wy + w.height):
                if cls._is_clipped_by_parent(w, touch.pos):
                    continue
                hits.append((cls._widget_depth(w), w, m))

        cls._context_bindings[:] = alive

        if not hits:
            return False

        hits.sort(key=lambda item: item[0], reverse=True)
        target_menu = hits[0][2]

        cls.close_all_menus()
        target_menu.open_at_pos(touch.pos)
        return True

    # ------------------------------------------------------------------ #
    #  Attachment API
    # ------------------------------------------------------------------ #

    def attach_context(self, widget):
        """Bind this menu as a right-click context menu on `widget`."""
        if not StyledMenu._context_hook_bound:
            Window.bind(on_touch_down=StyledMenu._dispatch_context_touch)
            StyledMenu._context_hook_bound = True

        StyledMenu._context_bindings.append(
            (weakref.ref(widget), weakref.ref(self))
        )

    def attach_dropdown(self, button):
        """Bind this menu as a dropdown on `button` (left-click toggles)."""
        def _on_release(*_):
            was_open = self.is_open
            StyledMenu.close_all_menus()
            if not was_open:
                self.open_at(button)

        button.bind(on_release=_on_release)
        return _on_release

    # ------------------------------------------------------------------ #
    #  Loading
    # ------------------------------------------------------------------ #

    def load(self, data: Any) -> None:
        if isinstance(data, (str, Path)):
            entries = AssetManager.default().load_menu(data)
        else:
            entries = MenuParser.parse_data(data)
        self._build(entries)

    def load_from_file(self, path: str | Path) -> None:
        self.load(path)

    def load_from_dict(self, data: dict) -> None:
        self.load(data)

    def load_entries(self, entries: list[dict]) -> None:
        self._build(entries)

    def _build(self, entries: list[dict]) -> None:
        self._box.clear_widgets()
        self._entries.clear()
        current_sections: list[str] = []

        for spec in entries:
            kind = spec.get('kind', 'action')
            if kind == 'separator':
                sep = StyledDivider(
                    theme=self._style_theme,
                    orientation='horizontal',
                    inset_left=dp(8),
                    inset_right=dp(8),
                    thickness=1,
                )
                sep.bind(height=self._on_entry_size_changed)
                self._box.add_widget(sep)
                self._entries.append(sep)

            elif kind == 'section':
                text = spec.get('text', '')
                lbl = StyledLabel(
                    text=text, style='menu-section',
                    auto_translate=spec.get('auto_translate', self.auto_translate),
                    size_hint_y=None, auto_size_y=True,
                    halign='left', valign='middle',
                )
                lbl.bind(texture_size=lambda inst, ts: setattr(inst, 'height', ts[1]))
                lbl.bind(height=self._on_entry_size_changed)
                self._box.add_widget(lbl)
                self._entries.append(lbl)
                current_sections.append(text)

            else:
                kwargs = {k: v for k, v in spec.items() if k != 'kind'}
                text = kwargs.pop('text', '')
                has_sub = kwargs.pop('has_submenu', False)
                sub_data = kwargs.pop('submenu_data', [])
                kwargs.setdefault('auto_translate', self.auto_translate)

                item = StyledMenuItem(
                    theme=self._style_theme,
                    text=text,
                    has_submenu=has_sub,
                    **kwargs,
                )
                item.submenu_data = sub_data
                item._menu_section_path = list(current_sections)
                item.bind(on_release=self._on_item_release)
                item.bind(height=self._on_entry_size_changed)
                self._box.add_widget(item)
                self._entries.append(item)

        Clock.schedule_once(self._update_height, 0)
        Clock.schedule_once(self._update_width, 0)

    # ------------------------------------------------------------------ #
    #  Sizing
    # ------------------------------------------------------------------ #

    def _on_entry_size_changed(self, *a):
        Clock.unschedule(self._update_height)
        Clock.schedule_once(self._update_height, 0)

    def _content_height(self) -> float:
        h = 0.0
        n = 0
        for w in self._entries:
            wh = getattr(w, 'height', 0)
            if wh > 0:
                h += wh
                n += 1
        if n > 1:
            h += self.spacing * (n - 1)
        l, t, r, b = self.padding
        return h + t + b

    def _update_height(self, *a):
        _, t, _, b = self.padding
        content_h = (t + b) if not self._entries else self._content_height()

        target_h = content_h
        if self.max_height is not None and target_h > self.max_height:
            target_h = self.max_height
            self._scroll.do_scroll_y = True
        else:
            self._scroll.do_scroll_y = False

        if abs(self.height - target_h) > 0.5:
            self.height = target_h

    def _update_width(self, *a, min_w_override=None):
        base_min = min_w_override if min_w_override is not None else self.min_width
        w = base_min
        for entry in self._entries:
            if isinstance(entry, StyledMenuItem):
                mw = entry.minimum_width()
                if mw > w:
                    w = mw
        w = min(max(w, base_min), self.max_width)
        if abs(self.width - w) > 0.5:
            self.width = w
            self._redraw()


    def _on_menu_height_changed(self, instance, value):
        if self.is_open and self._anchor is not None:
            self._compute_position(
                self._anchor,
                align=self._anchor_align,
                offset=self._anchor_offset,
            )


    # ------------------------------------------------------------------ #
    #  Open / close
    # ------------------------------------------------------------------ #

    def open_at(
        self,
        anchor,
        *,
        align='left',
        offset=(0, 0),
        exact_width=None,
        min_width=None,
    ):
        """Open near `anchor` widget. Added to Window; closes siblings."""
        self._anchor = anchor
        self._anchor_align = align
        self._anchor_offset = offset
        StyledMenu.close_all_menus()

        self._root_menu = self
        self.opacity = 0
        self.is_open = True
        StyledMenu._open_menus.add(self)
        if self.parent is None:
            Window.add_widget(self)

        self._update_height()
        if exact_width is not None:
            self.width = exact_width
            self._redraw()
        else:
            self._update_width(min_w_override=min_width)

        self._programmatic_scroll = True
        self._scroll.scroll_y = 1.0
        self._programmatic_scroll = False

        self._compute_position(anchor, align=align, offset=offset)
        Clock.schedule_once(
            lambda dt: self._compute_position(anchor, align=align, offset=offset),
            -1,
        )
        Animation(opacity=1, d=0.12, t='out_cubic').start(self)

        Clock.schedule_once(lambda dt: self._bind_dismiss(), 0)


    def open_at_pos(self, pos):
        """Open at window coordinates (context menu). Closes siblings."""
        self._anchor = None
        StyledMenu.close_all_menus()

        self._root_menu = self
        self.opacity = 0
        self.is_open = True
        StyledMenu._open_menus.add(self)
        if self.parent is None:
            Window.add_widget(self)

        self._update_height()
        self._update_width()

        x, y = pos
        menu_w, menu_h = self.width, self.height

        mx = x
        my = y - menu_h

        if mx + menu_w > Window.width - dp(4):
            mx = x - menu_w
        mx = max(dp(4), mx)

        if my < dp(4):
            my = y
        if my + menu_h > Window.height - dp(4):
            my = Window.height - menu_h - dp(4)
        my = max(dp(4), my)

        self.pos = (mx, my)
        Animation(opacity=1, d=0.12, t='out_cubic').start(self)

        Clock.schedule_once(lambda dt: self._bind_dismiss(), 0)

    def _show_beside(self, anchor_item):
        """Open this menu beside `anchor_item` (right if fits, else left)."""
        self._root_menu = self._parent_menu._root_menu if self._parent_menu else self

        self.opacity = 0
        self.is_open = True
        if self.parent is None:
            Window.add_widget(self)

        self._update_height()
        self._update_width()

        ix, iy = anchor_item.to_window(anchor_item.x, anchor_item.y)
        iw, ih = anchor_item.width, anchor_item.height

        x = ix + iw + dp(2)
        y = iy + ih - self.height

        if x + self.width > Window.width - dp(4):
            x = ix - self.width - dp(2)
        if y < dp(4):
            y = dp(4)
        if y + self.height > Window.height - dp(4):
            y = Window.height - self.height - dp(4)
        if x < dp(4):
            x = dp(4)

        self.pos = (x, y)
        Animation(opacity=1, d=0.1, t='out_cubic').start(self)

        Clock.schedule_once(lambda dt: self._bind_dismiss(), 0)

    def _compute_position(self, anchor, *, align='left', offset=(0, 0)):
        if hasattr(anchor, 'to_window'):
            ax, ay = anchor.to_window(anchor.x, anchor.y)
            aw, ah = anchor.width, anchor.height
        else:
            ax, ay = anchor
            aw, ah = 0, 0

        x = ax if align == 'left' else ax + aw - self.width
        y = ay - self.height - dp(4)

        win_w, win_h = Window.size
        if y < dp(4):
            above_y = ay + ah + dp(4)
            if above_y + self.height <= win_h - dp(4):
                y = above_y
            else:
                y = max(dp(4), min(win_h - self.height - dp(4), y))

        if y + self.height > win_h - dp(4):
            y = max(dp(4), win_h - self.height - dp(4))
        if x + self.width > win_w - dp(4):
            x = win_w - self.width - dp(4)
        if x < dp(4):
            x = dp(4)

        self.pos = (x + offset[0], y + offset[1])

    def close(self):
        self._anchor = None
        self._close_submenu()
        StyledMenu._open_menus.discard(self)
        if not self.is_open and self.parent is None:
            return
        self.is_open = False
        self._unbind_dismiss()
        if self.parent is not None:
            Window.remove_widget(self)
        if callable(self.on_close):
            self.on_close(self)

    def close_all(self):
        if self._root_menu is not None and self._root_menu is not self:
            self._root_menu.close_all()
            return
        self.close()

    def _close_submenu(self):
        if self._submenu is not None:
            self._submenu.close()
            self._submenu = None
            self._submenu_anchor = None

    def _on_menu_scroll(self, instance, value):
        if self._programmatic_scroll:
            return
        if self._submenu is not None:
            self._close_submenu()

    # ------------------------------------------------------------------ #
    #  Submenu
    # ------------------------------------------------------------------ #

    def _toggle_submenu(self, item: StyledMenuItem):
        if self._submenu is not None and self._submenu_anchor is item:
            self._close_submenu()
            return

        self._close_submenu()

        submenu = StyledMenu(
            theme=self._style_theme,
            modal=self.modal,
            auto_translate=self.auto_translate,
        )
        submenu._parent_menu = self
        submenu._root_menu = self._root_menu or self
        submenu._path_prefix = self._path_prefix + [item.text]
        submenu.on_item_click = self.on_item_click
        submenu.load_entries(list(item.submenu_data))
        submenu._show_beside(item)

        self._submenu = submenu
        self._submenu_anchor = item

    # ------------------------------------------------------------------ #
    #  Dismiss (click outside / Esc / resize)
    # ------------------------------------------------------------------ #

    def _bind_dismiss(self):
        if self._parent_menu is not None:
            return
        if not self._touch_bound:
            Window.bind(on_touch_down=self._on_window_touch)
            self._touch_bound = True
        if not self._key_bound:
            Window.bind(on_key_down=self._on_window_key)
            self._key_bound = True
        if not self._resize_bound:
            Window.bind(size=self._on_window_resize)
            self._resize_bound = True

    def _unbind_dismiss(self):
        if self._parent_menu is not None:
            return
        if self._touch_bound:
            Window.unbind(on_touch_down=self._on_window_touch)
            self._touch_bound = False
        if self._key_bound:
            Window.unbind(on_key_down=self._on_window_key)
            self._key_bound = False
        if self._resize_bound:
            Window.unbind(size=self._on_window_resize)
            self._resize_bound = False

    def _all_menus(self):
        yield self
        if self._submenu is not None:
            yield from self._submenu._all_menus()

    def _on_window_touch(self, window, touch):
        if not self.is_open:
            return False
        for m in self._all_menus():
            if m.collide_point(*touch.pos):
                return False

        self.close_all()

        button = getattr(touch, 'button', None)
        # Right-click outside: pass through so a host context menu can
        # reopen at the cursor.
        if button == 'right':
            return False
        # Non-modal menus (menubar / dropdown): pass through so a widget under
        # the menu gets the click and opens immediately in one click.
        if not self.modal:
            return False
        # Modal left-click outside: swallow (don't press buttons under menu).
        return True

    def _on_window_key(self, window, key, scancode, codepoint, modifiers):
        if not self.is_open:
            return False
        if key == 27:
            self.close_all()
            return True
        return False

    def _on_window_resize(self, *a):
        self.close_all()

    # ------------------------------------------------------------------ #
    #  Item click
    # ------------------------------------------------------------------ #

    def _on_item_release(self, item, *a):
        if not item.is_action:
            return
        if getattr(item, 'opacity', 1) < 0.99:
            return
        if getattr(item, 'height', 0) <= 1:
            return
        if item._is_disabled():
            return

        if item.has_submenu:
            self._toggle_submenu(item)
            return

        path = self._full_path(item)
        root = self._root_menu or self
        cb = root.on_item_click if root is not None else self.on_item_click
        if callable(cb):
            cb(item, path, self)
        (root or self).close_all()

    def _full_path(self, item: StyledMenuItem) -> list[str]:
        path = list(self._path_prefix)
        path.extend(getattr(item, '_menu_section_path', []))
        return path

    @classmethod
    def _is_clipped_by_parent(cls, widget, win_pos) -> bool:
        """True if the click point is outside some ScrollView ancestor."""
        mx, my = win_pos
        node = getattr(widget, 'parent', None)
        while node is not None and node is not Window:
            if hasattr(node, 'do_scroll_x') or hasattr(node, 'do_scroll_y'):
                px, py = node.to_window(node.x, node.y)
                if not (px <= mx <= px + node.width
                        and py <= my <= py + node.height):
                    return True
            parent = getattr(node, 'parent', None)
            if parent is node:
                break
            node = parent
        return False


Factory.register('StyledMenu', cls=StyledMenu)
