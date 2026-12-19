from __future__ import annotations

from typing import Any

from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.widget import Widget

from ui_kit.widgets.layouts import StyledBoxLayout, StyledScrollView
from ui_kit.widgets.styled_icon import StyledIcon
from ui_kit.widgets.styled_label import StyledLabel
from ui_kit.widgets.styled_text_input import StyledTextInput

from ..model.project_node import ProjectNode
from ..viewmodel.studio_vm import StudioViewModel

EXT_ICONS: dict[str, str] = {
    '.png': 'file-image-outline',
    '.jpg': 'file-image-outline',
    '.jpeg': 'file-image-outline',
    '.webp': 'file-image-outline',
    '.atlas': 'grid',
    '.model': 'cube-outline',
    '.obj': 'cube-outline',
    '.gltf': 'cube-outline',
    '.glb': 'cube-outline',
    '.json': 'code-json',
    '.glsl': 'shimmer',
    '.vert': 'shimmer',
    '.frag': 'shimmer',
    '.wav': 'volume-high',
    '.ogg': 'volume-high',
    '.mp3': 'volume-high',
}

class _TreeRow(ButtonBehavior, StyledBoxLayout):
    """Clickable row representing a single visible node in ProjectTreeView."""

    def __init__(self, node: ProjectNode, selected: bool, on_click: Any, **kwargs: Any) -> None:
        super().__init__(
            orientation='horizontal',
            style='surface-card' if selected else '',
            size_x='fill',
            size_y=dp(26),
            auto_size=False,
            align_items='center',
            padding=[dp(6 + node.depth * 14), 0, dp(6), 0],
            spacing=dp(4),
            **kwargs,
        )
        self.node = node
        self.bind(on_release=lambda *_: on_click(node))

        # Стрелка раскрытия для папок или пустой отступ для файлов
        if node.is_dir:
            chevron = 'chevron-down' if node.expanded else 'chevron-right'
            self.add_widget(StyledIcon(icon=chevron, size_x=dp(14), size_y=dp(14)))
            icon_name = 'folder-open-outline' if node.expanded else 'folder-outline'
        else:
            self.add_widget(Widget(size_hint=(None, None), size=(dp(14), dp(14))))
            icon_name = EXT_ICONS.get(node.extension, 'file-outline')

        self.add_widget(StyledIcon(icon=icon_name, size_x=dp(15), size_y=dp(15)))

        lbl = StyledLabel(
            text=node.name,
            auto_translate=False,
            size_x='fill',
            size_y=dp(22),
            auto_size=False,
            font_size='12sp',
            shorten=True,
            shorten_from='right',
            halign='left',
            valign='middle',
        )
        lbl.bind(size=lambda inst, sz: setattr(inst, 'text_size', (sz[0], sz[1])))
        self.add_widget(lbl)

class ProjectTreeView(StyledBoxLayout):
    """Project explorer panel with search filter and collapsible directory tree."""

    def __init__(self, vm: StudioViewModel, **kwargs: Any) -> None:
        super().__init__(
            orientation='vertical',
            style='surface-panel',
            size_x=dp(240),
            size_y='fill',
            auto_size=False,
            padding=[dp(6), dp(6), dp(6), dp(6)],
            spacing=dp(6),
            **kwargs,
        )
        self.vm = vm

        # Поле поиска по файлам проекта
        self._search = StyledTextInput(
            text=vm.state.search_query,
            hint_text='Поиск ассетов...',
            auto_translate=False,
            multiline=False,
            size_x='fill',
            size_y=dp(30),
        )
        self._search.bind(text=lambda _inst, val: self.vm.set_search_query(val))
        self.add_widget(self._search)

        self._scroll = StyledScrollView(size_x='fill', size_y='fill')
        self._list_box = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='auto',
            spacing=dp(2),
        )
        self._scroll.add_widget(self._list_box)
        self.add_widget(self._scroll)

        self.vm.subscribe('tree_changed', self.rebuild)
        self.rebuild()

    def rebuild(self) -> None:
        """Rebuild visible rows from StudioViewModel flattened tree."""
        self._list_box.clear_widgets()
        nodes = self.vm.get_visible_tree_nodes()
        if not nodes:
            empty = StyledLabel(
                text='Проект не открыт' if self.vm.project_dir is None else 'Ничего не найдено',
                auto_translate=False,
                size_x='fill',
                size_y=dp(28),
                font_size='12sp',
                opacity=0.6,
            )
            self._list_box.add_widget(empty)
            return

        selected_path = self.vm.state.selected_path
        for node in nodes:
            is_sel = selected_path is not None and node.path == selected_path
            self._list_box.add_widget(_TreeRow(node, is_sel, self.vm.toggle_node))
