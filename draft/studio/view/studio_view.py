from __future__ import annotations

from pathlib import Path
from typing import Any

from kivy.metrics import dp

from ui_kit.dialogs import StyledDirDialog, StyledFileDialog
from ui_kit.widgets.layouts import StyledBoxLayout, StyledScrollView
from ui_kit.widgets.menu import StyledMenu, StyledMenuBar, StyledMenuItem
from ui_kit.widgets.styled_button import StyledButton
from ui_kit.widgets.styled_divider import StyledDivider
from ui_kit.widgets.styled_label import StyledLabel

from ..model.api import StudioTool
from ..model.studio_state import LogEntry
from ..viewmodel.studio_vm import StudioViewModel
from .file_tree_view import ProjectTreeView

class StudioView(StyledBoxLayout):
    """Main 5-zone docking workspace view bound to StudioViewModel."""

    def __init__(self, vm: StudioViewModel, **kwargs: Any) -> None:
        super().__init__(
            orientation='vertical',
            style='surface-bg',
            size_x='fill',
            size_y='fill',
            auto_size=False,
            spacing=0,
            **kwargs,
        )
        self.vm = vm

        # Кэш созданных панелей инструментов, чтобы не пересоздавать вьюпорты при переключении
        self._viewports: dict[str, Any] = {}
        self._inspectors: dict[str, Any] = {}
        self._bottom_panels: dict[str, Any] = {}
        self._activity_buttons: dict[str, StyledButton] = {}

        # 1. Верхняя панель меню
        self._menu_host = StyledBoxLayout(
            orientation='horizontal',
            style='surface-panel',
            size_x='fill',
            size_y=dp(36),
            auto_size=False,
            align_items='center',
            padding=[dp(8), 0, dp(8), 0],
            spacing=dp(8),
        )
        self.add_widget(self._menu_host)
        self.add_widget(StyledDivider(orientation='horizontal'))

        # 2. Основная рабочая область: [ActivityBar | Browser | Center | Inspector]
        self._workspace = StyledBoxLayout(
            orientation='horizontal',
            style='',
            size_x='fill',
            size_y='fill',
            auto_size=False,
            spacing=0,
        )
        self.add_widget(self._workspace)

        # Левая полоска инструментов (Activity Bar)
        self._activity_bar = StyledBoxLayout(
            orientation='vertical',
            style='surface-panel',
            size_x=dp(48),
            size_y='fill',
            auto_size=False,
            padding=[dp(4), dp(8), dp(4), dp(8)],
            spacing=dp(6),
        )
        self._workspace.add_widget(self._activity_bar)
        self._workspace.add_widget(StyledDivider(orientation='vertical'))

        # Левый браузер проекта
        self._tree_view = ProjectTreeView(self.vm)
        self._workspace.add_widget(self._tree_view)
        self._browser_div = StyledDivider(orientation='vertical')
        self._workspace.add_widget(self._browser_div)

        # Центральная колонка: [ViewportHost / BottomDock]
        self._center_col = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='fill',
            auto_size=False,
            spacing=0,
        )
        self._workspace.add_widget(self._center_col)

        self._viewport_host = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='fill',
            auto_size=False,
        )
        self._center_col.add_widget(self._viewport_host)

        self._bottom_div = StyledDivider(orientation='horizontal')
        self._center_col.add_widget(self._bottom_div)

        self._bottom_dock = StyledBoxLayout(
            orientation='vertical',
            style='surface-panel',
            size_x='fill',
            size_y=dp(150),
            auto_size=False,
            padding=[dp(8), dp(6), dp(8), dp(6)],
            spacing=dp(4),
        )
        self._center_col.add_widget(self._bottom_dock)

        # Слот под нижнюю панель активного инструмента (таймлайн) и консоль логов
        self._tool_bottom_slot = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='auto',
        )
        self._bottom_dock.add_widget(self._tool_bottom_slot)

        self._log_scroll = StyledScrollView(size_x='fill', size_y='fill')
        self._log_list = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='auto',
            spacing=dp(2),
        )
        self._log_scroll.add_widget(self._log_list)
        self._bottom_dock.add_widget(self._log_scroll)

        # Правый инспектор свойств
        self._inspector_div = StyledDivider(orientation='vertical')
        self._workspace.add_widget(self._inspector_div)

        self._inspector_host = StyledBoxLayout(
            orientation='vertical',
            style='surface-panel',
            size_x=dp(290),
            size_y='fill',
            auto_size=False,
            padding=[dp(8), dp(8), dp(8), dp(8)],
            spacing=dp(6),
        )
        self._workspace.add_widget(self._inspector_host)

        # Подписка на события ViewModel
        self.vm.subscribe('tools_changed', self._rebuild_activity_bar)
        self.vm.subscribe('active_tool_changed', self._on_active_tool_changed)
        self.vm.subscribe('menu_changed', self._rebuild_menu_bar)
        self.vm.subscribe('project_changed', lambda *_: self._rebuild_menu_bar())
        self.vm.subscribe('log_added', self._append_log_row)
        self.vm.subscribe('layout_changed', self._sync_panel_visibility)

        self._rebuild_menu_bar()
        self._rebuild_activity_bar()
        if self.vm.active_tool is not None:
            self._on_active_tool_changed(self.vm.active_tool)

    def _rebuild_menu_bar(self) -> None:
        """Rebuild top menu bar with built-in actions and plugin menu items."""
        self._menu_host.clear_widgets()
        self._menu_callbacks: dict[str, Any] = {
            'file.open_project': self._pick_project_dir,
            'file.open_file': self._pick_single_file,
            'file.save': self.vm.save_active,
            'file.refresh': self.vm.refresh_project_tree,
            'view.browser': lambda: self.vm.toggle_panel('browser'),
            'view.inspector': lambda: self.vm.toggle_panel('inspector'),
            'view.bottom': lambda: self.vm.toggle_panel('bottom'),
        }

        bar = StyledMenuBar(size_x='auto', size_y=dp(32), auto_translate=False)
        bar.on_item_click = self._on_menu_item_click

        bar.add_menu('Файл', [
            {'item_id': 'file.open_project', 'text': 'Открыть проект...', 'icon': 'folder-open-outline', 'auto_translate': False},
            {'item_id': 'file.open_file', 'text': 'Открыть файл...', 'icon': 'file-outline', 'auto_translate': False},
            {'kind': 'separator'},
            {'item_id': 'file.save', 'text': 'Сохранить', 'icon': 'content-save-outline', 'shortcut': 'Ctrl+S', 'auto_translate': False},
            {'item_id': 'file.refresh', 'text': 'Обновить дерево', 'icon': 'refresh', 'auto_translate': False},
        ])

        bar.add_menu('Вид', [
            {'item_id': 'view.browser', 'text': 'Браузер проекта', 'auto_translate': False},
            {'item_id': 'view.inspector', 'text': 'Инспектор свойств', 'auto_translate': False},
            {'item_id': 'view.bottom', 'text': 'Нижняя консоль', 'auto_translate': False},
        ])

        # Группируем дополнительные пункты меню от инструментов и сторонних плагинов
        extra_menus: dict[str, list[dict[str, Any]]] = {}
        for idx, act in enumerate(self.vm.state.menu_actions):
            action_id = f'plugin.{idx}.{act.menu}.{act.title}'
            self._menu_callbacks[action_id] = act.callback
            entry: dict[str, Any] = {
                'item_id': action_id,
                'text': act.title,
                'auto_translate': False,
            }
            if act.shortcut:
                entry['shortcut'] = act.shortcut
            extra_menus.setdefault(act.menu, []).append(entry)

        for menu_title, entries in extra_menus.items():
            bar.add_menu(menu_title, entries)

        self._menu_host.add_widget(bar)

        proj_name = self.vm.project_dir.name if self.vm.project_dir else 'Без проекта'
        proj_lbl = StyledLabel(
            text=f'Проект: {proj_name}',
            auto_translate=False,
            size_x='fill',
            size_y=dp(28),
            font_size='12sp',
            opacity=0.75,
            halign='right',
            valign='middle',
        )
        proj_lbl.bind(size=lambda inst, sz: setattr(inst, 'text_size', (sz[0], sz[1])))
        self._menu_host.add_widget(proj_lbl)

    def _on_menu_item_click(self, item: Any, _path: list[str], _menu: Any) -> None:
        """Dispatch menu item click by its registered action id."""
        item_id = getattr(item, 'item_id', '')
        cb = self._menu_callbacks.get(item_id)
        if callable(cb):
            cb()


    def _rebuild_activity_bar(self) -> None:
        """Rebuild left vertical tool switcher buttons."""
        self._activity_bar.clear_widgets()
        self._activity_buttons.clear()
        active_id = self.vm.state.active_tool_id

        for tool in self.vm.state.ordered_tools():
            is_active = tool.tool_id == active_id
            btn = StyledButton(
                text='',
                icon=tool.icon,
                style='filled-button' if is_active else 'tonal-button',
                size_x=dp(40),
                size_y=dp(40),
                auto_size=False,
            )
            btn.bind(on_release=lambda *_a, tid=tool.tool_id: self.vm.activate_tool(tid))
            self._activity_buttons[tool.tool_id] = btn
            self._activity_bar.add_widget(btn)

    def _on_active_tool_changed(self, tool: StudioTool) -> None:
        """Swap center viewport, right inspector, and bottom slot for ``tool``."""
        for tid, btn in self._activity_buttons.items():
            btn.style = 'filled-button' if tid == tool.tool_id else 'tonal-button'

        # Лениво строим панели выбранного инструмента один раз и кэшируем
        if tool.tool_id not in self._viewports:
            self._viewports[tool.tool_id] = tool.build_viewport()
        if tool.tool_id not in self._inspectors:
            self._inspectors[tool.tool_id] = tool.build_inspector()
        if tool.tool_id not in self._bottom_panels:
            self._bottom_panels[tool.tool_id] = tool.build_bottom_panel()

        self._viewport_host.clear_widgets()
        vp = self._viewports[tool.tool_id]
        if vp is not None:
            self._viewport_host.add_widget(vp)

        self._inspector_host.clear_widgets()
        header = StyledLabel(
            text=f'Инспектор — {tool.title}',
            auto_translate=False,
            size_x='fill',
            size_y=dp(26),
            font_size='13sp',
        )
        self._inspector_host.add_widget(header)
        self._inspector_host.add_widget(StyledDivider(orientation='horizontal'))

        insp = self._inspectors[tool.tool_id]
        if insp is not None:
            self._inspector_host.add_widget(insp)

        self._tool_bottom_slot.clear_widgets()
        bp = self._bottom_panels[tool.tool_id]
        if bp is not None:
            self._tool_bottom_slot.add_widget(bp)

    def _sync_panel_visibility(self) -> None:
        """Show or collapse dock panels according to ``StudioState``."""
        st = self.vm.state
        self._tree_view.size_x = dp(240) if st.browser_visible else 0
        self._tree_view.opacity = 1.0 if st.browser_visible else 0.0
        self._browser_div.opacity = 1.0 if st.browser_visible else 0.0

        self._inspector_host.size_x = dp(290) if st.inspector_visible else 0
        self._inspector_host.opacity = 1.0 if st.inspector_visible else 0.0
        self._inspector_div.opacity = 1.0 if st.inspector_visible else 0.0

        self._bottom_dock.size_y = dp(150) if st.bottom_visible else 0
        self._bottom_dock.opacity = 1.0 if st.bottom_visible else 0.0
        self._bottom_div.opacity = 1.0 if st.bottom_visible else 0.0

    def _append_log_row(self, entry: LogEntry) -> None:
        """Append a formatted log line to the bottom console."""
        prefix = {'error': '[ERR]', 'warning': '[WARN]'}.get(entry.level, '[INFO]')
        lbl = StyledLabel(
            text=f'{entry.timestamp} {prefix} {entry.message}',
            auto_translate=False,
            size_x='fill',
            size_y=dp(18),
            font_size='11sp',
            halign='left',
            valign='middle',
        )
        lbl.bind(size=lambda inst, sz: setattr(inst, 'text_size', (sz[0], sz[1])))
        self._log_list.add_widget(lbl)

    def _pick_project_dir(self) -> None:
        """Open directory picker dialog to mount a project folder."""
        dlg = StyledDirDialog(on_select=lambda p: self.vm.open_project(Path(p)))
        dlg.open()

    def _pick_single_file(self) -> None:
        """Open file picker dialog and dispatch selected file to a matching tool."""
        dlg = StyledFileDialog(
            mode='open_file',
            multiple=False,
            on_select=lambda p: self.vm.open_file(Path(p)),
        )
        dlg.open()
