from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from kivy.factory import Factory
from kivy.metrics import dp
from kivy.properties import BooleanProperty, StringProperty

from asset_kit.asset_cache import CacheScope
from asset_kit.manager.asset_manager import AssetManager
from vfs import VfsNode

from ..widgets.layouts import StyledBoxLayout
from ..widgets.styled_dropdown import StyledDropdown
from ..widgets.styled_label import StyledLabel
from ..widgets.styled_selection_ctrl import StyledCheckBox
from ..widgets.styled_text_input import StyledTextInput
from .font_helpers import (
    FONT_EXTENSIONS,
    discover_font_family,
    get_system_font_locations,
    parse_font_stem,
)
from .styled_file_dialog import StyledFileDialog


class StyledFontDialog(StyledFileDialog):
    """
    Диалог выбора и регистрации шрифта в AssetManager.
    Поддерживает:
      - быстрый переход в системные папки шрифтов через Dropdown;
      - загрузку одного файла или всего семейства (Regular / Bold / Italic / BoldItalic);
      - живой предпросмотр выбранного шрифта в карточке;
      - редактирование имени шрифта перед загрузкой.
    """

    load_as_family = BooleanProperty(True)
    registered_font_name = StringProperty('')

    def __init__(
        self,
        engine=None,
        *,
        assets: AssetManager | None = None,
        extra_locations: list[tuple[str, Path]] | None = None,
        scope: CacheScope = CacheScope.SHARED,
        on_font_loaded: Callable[[str, dict[str, Any]], None] | None = None,
        **kwargs,
    ):
        self._assets = assets or AssetManager.default()
        self._scope = scope
        self._on_font_loaded_cb = on_font_loaded

        kwargs.setdefault('title', 'font_dialog.title')
        kwargs.setdefault('size_x', '88vw')
        kwargs.setdefault('max_size_x', dp(640))
        kwargs.setdefault('size_y', '86vh')
        kwargs.setdefault('max_size_y', dp(460))

        super().__init__(
            engine,
            mode='open_file',
            multiple=False,
            allow_create_dir=False,
            allow_file_operations=False,
            filters=FONT_EXTENSIONS,
            on_select=self._handle_file_selected,
            **kwargs,
        )

        start_dir = self._current_dir_str(self.navigator.engine)
        extra: list[tuple[str, Path]] = []
        if start_dir:
            extra.append(('Project / Current', Path(start_dir)))
        if extra_locations:
            extra.extend(extra_locations)

        locations = get_system_font_locations(extra_dirs=extra)

        body = self.content_widget
        if isinstance(body, StyledBoxLayout):
            body.spacing = dp(8)
            body.padding = [0, 0, 0, 0]

            # 1. Убираем нижнюю строку "Имя файла:" базового диалога
            if self._name_input is not None and self._name_input.parent is not None:
                body.remove_widget(self._name_input.parent)

            # 2. Встраиваем выбор системной папки шрифтов в верхний тулбар
            if locations and body.children:
                toolbar = body.children[-1]
                if hasattr(self, '_path_lbl') and self._path_lbl is not None:
                    self._path_lbl.auto_size = False
                    self._path_lbl.size_x = 'fill'
                    self._path_lbl.shorten = True
                    self._path_lbl.shorten_from = 'left'
                    self._path_lbl.halign = 'left'
                    self._path_lbl.valign = 'middle'
                    self._path_lbl.bind(
                        size=lambda lbl, sz: setattr(lbl, 'text_size', (max(0, sz[0] - dp(8)), sz[1]))
                    )

                toolbar.add_divider()
                self._loc_dropdown = StyledDropdown(
                    trailing_icon='chevron-down',
                    style='outlined-dropdown',
                    auto_translate=False,
                    size_x=dp(170),
                    size_y=dp(32),
                    auto_size=False,
                    menu_width_mode='field',
                    value=locations[0]['value'],
                    items=locations,
                    on_select=lambda _dd, val, *_a: self._jump_to_directory(val),
                )
                self._loc_dropdown.activate_auto_size()
                toolbar.add_widget(self._loc_dropdown)

            # 3. Нижняя панель: [Чекбокс семейства] + [Имя шрифта в проекте]
            options_bar = StyledBoxLayout(
                orientation='horizontal',
                style='',
                size_x='fill',
                size_y=dp(36),
                auto_size=False,
                align_items='center',
                spacing=dp(8),
            )

            self._family_chk = StyledCheckBox(checked=True)
            self._family_chk.bind(checked=self._on_family_toggle)
            options_bar.add_widget(self._family_chk)

            family_lbl = StyledLabel(
                text='font_dialog.option.family',
                size_x='auto',
                size_y='auto',
                font_size='13sp',
            )
            options_bar.add_widget(family_lbl)

            self._font_name_input = StyledTextInput(
                text='',
                hint_text='font_dialog.hint.font_name',
                size_x='fill',
                min_size_x=dp(150),
                size_y=dp(36),
                multiline=False,
            )
            options_bar.add_widget(self._font_name_input)
            body.add_widget(options_bar)

            # 4. Карточка живого предпросмотра шрифта и состава семейства
            self._preview_box = StyledBoxLayout(
                orientation='vertical',
                style='surface-card',
                size_x='fill',
                size_y=dp(48),
                auto_size=False,
                padding=[dp(10), dp(4), dp(10), dp(4)],
                spacing=dp(2),
            )
            self._glyph_preview_lbl = StyledLabel(
                text='AaBbCc АаБбВв 0123456789',
                auto_translate=False,
                size_x='fill',
                size_y=dp(22),
                auto_size=False,
                font_size='16sp',
                shorten=True,
                shorten_from='right',
            )
            self._glyph_preview_lbl.bind(
                size=lambda lbl, sz: setattr(lbl, 'text_size', (sz[0], sz[1]))
            )
            self._default_preview_font = self._glyph_preview_lbl.font_name

            self._family_info_lbl = StyledLabel(
                text='font_dialog.hint.select_preview',
                size_x='fill',
                size_y=dp(16),
                auto_size=False,
                font_size='11sp',
                opacity=0.75,
                shorten=True,
                shorten_from='right',
            )
            self._family_info_lbl.bind(
                size=lambda lbl, sz: setattr(lbl, 'text_size', (sz[0], sz[1]))
            )

            self._preview_box.add_widget(self._glyph_preview_lbl)
            self._preview_box.add_widget(self._family_info_lbl)
            body.add_widget(self._preview_box)

    # ------------------------------------------------------------------ #
    #  Навигация по системным папкам VFS
    # ------------------------------------------------------------------ #

    def _jump_to_directory(self, target_dir: str) -> None:
        if not target_dir:
            return
        target_path = Path(target_dir)
        if not target_path.exists() or not target_path.is_dir():
            return

        nav = self.navigator
        node = VfsNode(name=target_path.name, is_dir=True, internal_data=target_path)
        if nav.vm.open_node(node):
            nav.state.selected = []
            nav.state.current = 0 if nav.adapter.items else None
            self._path_lbl.text = self._current_dir_str(nav.engine)

    # ------------------------------------------------------------------ #
    #  Автоопределение имени, семейства и живой предпросмотр шрифта
    # ------------------------------------------------------------------ #

    def _on_nav_selection(self, nodes: list) -> None:
        super()._on_nav_selection(nodes)
        if getattr(self, 'navigator', None) is not None and hasattr(self, '_family_info_lbl'):
            self._refresh_font_preview()

    def _on_family_toggle(self, _chk, active: bool) -> None:
        self.load_as_family = bool(active)
        self._refresh_font_preview()

    def _refresh_font_preview(self) -> None:
        raw_path = self._resolve_selection()
        if not isinstance(raw_path, str) or not raw_path:
            self._glyph_preview_lbl.font_name = self._default_preview_font
            self._glyph_preview_lbl.text = 'AaBbCc АаБбВв 0123456789'
            self._family_info_lbl.auto_translate = True
            self._family_info_lbl.text = 'font_dialog.hint.select_preview'
            return

        p = Path(raw_path)
        self._family_info_lbl.auto_translate = False

        try:
            self._glyph_preview_lbl.font_name = str(p)
        except Exception:
            self._glyph_preview_lbl.font_name = self._default_preview_font

        if self.load_as_family:
            info = discover_font_family(p)
            self._font_name_input.text = str(info['name'])
            self._glyph_preview_lbl.text = f"{info['name']} — AaBbCc АаБбВв 0123"
            found_slots = [
                f"{slot}: {Path(info[slot]).name}"
                for slot in ('regular', 'bold', 'italic', 'bold_italic')
                if info[slot] is not None
            ]
            self._family_info_lbl.text = ' | '.join(found_slots)
        else:
            self._font_name_input.text = p.stem
            self._glyph_preview_lbl.text = f"{p.stem} — AaBbCc АаБбВв 0123"
            _, slot = parse_font_stem(p.stem)
            self._family_info_lbl.text = f'Single file ({slot}): {p.name}'

    # ------------------------------------------------------------------ #
    #  Регистрация выбранного шрифта через AssetManager
    # ------------------------------------------------------------------ #

    def _handle_file_selected(self, selected_path: str) -> None:
        p = Path(selected_path)
        custom_name = self._font_name_input.text.strip()

        if self.load_as_family:
            info = discover_font_family(p)
            font_name = custom_name or str(info['name'])
            registered = self._assets.load_font(
                info['regular'],
                font_name=font_name,
                bold=info['bold'],
                italic=info['italic'],
                bold_italic=info['bold_italic'],
                scope=self._scope,
            )
            payload = dict(info, registered_name=registered, mode='family')
        else:
            font_name = custom_name or p.stem
            registered = self._assets.load_font(
                p,
                font_name=font_name,
                scope=self._scope,
            )
            payload = {'name': registered, 'regular': p, 'registered_name': registered, 'mode': 'single'}

        self.registered_font_name = registered
        if callable(self._on_font_loaded_cb):
            self._on_font_loaded_cb(registered, payload)

    @classmethod
    def pick_font(
        cls,
        engine=None,
        *,
        on_font_loaded: Callable[[str, dict[str, Any]], None],
        **kwargs,
    ) -> StyledFontDialog:
        dlg = cls(engine, on_font_loaded=on_font_loaded, **kwargs)
        dlg.open()
        return dlg


Factory.register('StyledFontDialog', cls=StyledFontDialog)
