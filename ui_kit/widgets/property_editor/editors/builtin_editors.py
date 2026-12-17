from __future__ import annotations
from typing import Any
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout

from ....dialogs.styled_color_dialog import StyledColorDialog
from ...styled_button import StyledButton
from ...styled_color_picker import rgba_to_hex
from ...styled_dropdown import StyledDropdown
from ...styled_label import StyledLabel
from ...styled_slider import StyledSlider
from ...styled_switch import StyledSwitch
from ...styled_text_input import StyledTextInput
from . import EditorBuildResult, EditorContext, register_editor


@register_editor('bool', 'boolean')
def build_bool_editor(ctx: EditorContext) -> EditorBuildResult:
    guard = {'syncing': False}
    sw = StyledSwitch(
        checked=bool(ctx.value),
        style='switch-compact',
        theme=ctx.theme,
        pos_y = "center"
    )
    sw.bind(checked=lambda _i, v: None if guard['syncing'] else ctx.on_change(bool(v)))

    def _setter(v):
        guard['syncing'] = True
        sw.checked = bool(v)
        guard['syncing'] = False

    return sw, _setter


@register_editor('range', 'slider')
def build_range_editor(ctx: EditorContext) -> EditorBuildResult:
    guard = {'syncing': False}
    is_float = isinstance(ctx.value, float) or (ctx.step and float(ctx.step) % 1 != 0)

    box = BoxLayout(orientation='horizontal', spacing=dp(8), size_hint=(1, 1))
    slider = StyledSlider(
        min_value=float(ctx.min_val),
        max_value=float(ctx.max_val),
        step=float(ctx.step),
        value=float(ctx.value if ctx.value is not None else ctx.min_val),
        theme=ctx.theme,
        size_hint=(1, None),
        height=dp(32),
        pos_hint={'center_y': 0.5},
    )
    readout = StyledLabel(
        text=f'{slider.value:.2f}' if is_float else f'{int(round(slider.value))}',
        style='body-small',
        auto_translate=False,
        size_hint=(None, 1),
        width=dp(44),
        halign='right',
        valign='middle',
    )

    def _on_slide(_i, v):
        casted = float(v) if is_float else int(round(v))
        readout.text = f'{casted:.2f}' if is_float else str(casted)
        if not guard['syncing']:
            ctx.on_change(casted)

    slider.bind(value=_on_slide)
    box.add_widget(slider)
    box.add_widget(readout)

    def _setter(v):
        guard['syncing'] = True
        slider.value = float(v)
        guard['syncing'] = False

    return box, _setter


@register_editor('choice', 'enum', 'select')
def build_choice_editor(ctx: EditorContext) -> EditorBuildResult:
    guard = {'syncing': False}
    dd = StyledDropdown(
        items=list(ctx.options),
        value=ctx.value,
        trailing_icon='chevron-down',
        style='dropdown',
        menu_width_mode='field',
        auto_translate=ctx.auto_translate,
        theme=ctx.theme,
        size_hint=(1, None),
        height=dp(32),
        pos_hint={'center_y': 0.5},
    )

    def _on_pick(instance, *_args):
        if not guard['syncing']:
            ctx.on_change(instance.value)

    dd.bind(on_select=_on_pick)

    def _setter(v):
        guard['syncing'] = True
        dd.value = v
        guard['syncing'] = False

    return dd, _setter


@register_editor('color', 'rgba')
def build_color_editor(ctx: EditorContext) -> EditorBuildResult:
    from kivy.graphics import Color, Line, RoundedRectangle
    from kivy.uix.widget import Widget

    cur_rgba = list(ctx.value) if ctx.value else [0.4, 0.31, 0.64, 1.0]

    box = BoxLayout(
        orientation='horizontal',
        spacing=dp(8),
        size_hint=(1, None),
        height=dp(30),
        pos_hint={'center_y': 0.5},
    )

    # Живой прямоугольник-образец цвета
    swatch = Widget(size_hint=(None, 1), width=dp(42))
    with swatch.canvas:
        swatch_color = Color(*cur_rgba)
        swatch_rect = RoundedRectangle(pos=swatch.pos, size=swatch.size, radius=[dp(6)])
        Color(0.5, 0.5, 0.5, 0.45)
        swatch_border = Line(
            rounded_rectangle=[swatch.x, swatch.y, swatch.width, swatch.height, dp(6)],
            width=1,
        )

    def _sync_swatch(*_a):
        swatch_rect.pos = swatch.pos
        swatch_rect.size = swatch.size
        swatch_border.rounded_rectangle = [swatch.x, swatch.y, swatch.width, swatch.height, dp(6)]

    swatch.bind(pos=_sync_swatch, size=_sync_swatch)

    # Компактная кнопка с HEX-кодом
    btn = StyledButton(
        text=rgba_to_hex(tuple(cur_rgba)),
        style='tonal-button',
        font_size="12sp",
        auto_translate=False,
        theme=ctx.theme,
        size_hint=(1, 1),
    )

    def _apply_color(rgba):
        col = tuple(rgba)
        swatch_color.rgba = col
        btn.text = rgba_to_hex(col)
        ctx.on_change(col)

    def _open_picker(*_a):
        current = ctx.get_current_value()
        dlg = StyledColorDialog(
            color=current if current is not None else cur_rgba,
            theme=ctx.theme,
            on_select=_apply_color,
        )
        dlg.open()

    def _on_swatch_touch(inst, touch):
        if inst.collide_point(*touch.pos):
            _open_picker()
            return True
        return False

    swatch.bind(on_touch_down=_on_swatch_touch)
    btn.bind(on_release=_open_picker)

    box.add_widget(swatch)
    box.add_widget(btn)

    def _setter(v):
        col = tuple(v)
        swatch_color.rgba = col
        btn.text = rgba_to_hex(col)

    return box, _setter



@register_editor('text', 'str', 'int', 'float')
def build_text_or_number_editor(ctx: EditorContext) -> EditorBuildResult:
    guard = {'syncing': False}
    flt = 'int' if ctx.kind == 'int' else ('float' if ctx.kind == 'float' else None)
    inp = StyledTextInput(
        text='' if ctx.value is None else str(ctx.value),
        input_filter=flt,
        auto_translate=False,
        multiline=False,
        theme=ctx.theme,
        size_y = 40,
        pos_y = "center"
        #pos_hint={'center_y': 0.5},
    )

    def _on_text(_i, txt: str):
        if guard['syncing']:
            return
        if ctx.kind == 'int':
            try:
                ctx.on_change(int(txt) if txt.strip() not in ('', '-') else 0)
            except ValueError:
                pass
        elif ctx.kind == 'float':
            try:
                ctx.on_change(float(txt) if txt.strip() not in ('', '-', '.') else 0.0)
            except ValueError:
                pass
        else:
            ctx.on_change(txt)

    inp.bind(text=_on_text)

    def _setter(v):
        guard['syncing'] = True
        inp.text = '' if v is None else str(v)
        guard['syncing'] = False

    return inp, _setter


@register_editor('font', 'font_family')
def build_font_editor(ctx: EditorContext) -> EditorBuildResult:
    from ....dialogs.styled_font_dialog import StyledFontDialog

    cur_font = '' if ctx.value is None else str(ctx.value)

    box = BoxLayout(
        orientation='horizontal',
        spacing=dp(6),
        size_hint=(1, None),
        height=dp(32),
        pos_hint={'center_y': 0.5},
    )

    btn = StyledButton(
        text=cur_font or 'Default',
        icon='format-font',
        style='tonal-button',
        font_size='12sp',
        auto_translate=False,
        theme=ctx.theme,
        size_hint=(1, 1),
    )

    def _apply_font(font_name: str, _payload: dict) -> None:
        btn.text = font_name or 'Default'
        ctx.on_change(font_name)

    def _open_picker(*_a) -> None:
        StyledFontDialog.pick_font(
            theme=ctx.theme,
            on_font_loaded=_apply_font,
        )

    btn.bind(on_release=_open_picker)
    box.add_widget(btn)

    def _setter(v) -> None:
        btn.text = str(v) if v else 'Default'

    return box, _setter


@register_editor('file', 'path', 'asset')
def build_file_editor(ctx: EditorContext) -> EditorBuildResult:
    from pathlib import Path
    from ....dialogs.styled_file_dialog import StyledFileDialog

    cur_val = '' if ctx.value is None else str(ctx.value)

    box = BoxLayout(
        orientation='horizontal',
        spacing=dp(6),
        size_hint=(1, None),
        height=dp(32),
        pos_hint={'center_y': 0.5},
    )

    btn = StyledButton(
        text=Path(cur_val).name if cur_val else 'Выбрать файл...',
        icon='file-outline',
        style='tonal-button',
        font_size='12sp',
        auto_translate=False,
        theme=ctx.theme,
        size_hint=(1, 1),
    )

    def _apply_path(selected: Any) -> None:
        path_str = selected[0] if isinstance(selected, (list, tuple)) and selected else str(selected or '')
        if path_str:
            btn.text = Path(path_str).name
            ctx.on_change(path_str)

    def _open_picker(*_a) -> None:
        filters = getattr(ctx, 'options', None) or None
        dlg = StyledFileDialog(
            mode='open_file',
            multiple=False,
            filters=list(filters) if filters else None,
            theme=ctx.theme,
            on_select=_apply_path,
        )
        dlg.open()

    btn.bind(on_release=_open_picker)
    box.add_widget(btn)

    def _setter(v) -> None:
        s = str(v) if v else ''
        btn.text = Path(s).name if s else 'Выбрать файл...'

    return box, _setter


@register_editor('dir', 'directory', 'folder')
def build_dir_editor(ctx: EditorContext) -> EditorBuildResult:
    from pathlib import Path
    from ....dialogs.styled_file_dialog import StyledDirDialog

    cur_val = '' if ctx.value is None else str(ctx.value)

    box = BoxLayout(
        orientation='horizontal',
        spacing=dp(6),
        size_hint=(1, None),
        height=dp(32),
        pos_hint={'center_y': 0.5},
    )

    btn = StyledButton(
        text=Path(cur_val).name if cur_val else 'Выбрать папку...',
        icon='folder-outline',
        style='tonal-button',
        font_size='12sp',
        auto_translate=False,
        theme=ctx.theme,
        size_hint=(1, 1),
    )

    def _apply_dir(selected: Any) -> None:
        dir_str = selected[0] if isinstance(selected, (list, tuple)) and selected else str(selected or '')
        if dir_str:
            btn.text = Path(dir_str).name or dir_str
            ctx.on_change(dir_str)

    def _open_picker(*_a) -> None:
        dlg = StyledDirDialog(
            theme=ctx.theme,
            on_select=_apply_dir,
        )
        dlg.open()

    btn.bind(on_release=_open_picker)
    box.add_widget(btn)

    def _setter(v) -> None:
        s = str(v) if v else ''
        btn.text = Path(s).name if s else 'Выбрать папку...'

    return box, _setter


@register_editor('vec2', 'vec3', 'point', 'offset')
def build_vector_editor(ctx: EditorContext) -> EditorBuildResult:
    guard = {'syncing': False}
    dims = 3 if ctx.kind == 'vec3' else 2
    vals = list(ctx.value) if isinstance(ctx.value, (list, tuple)) else [0.0] * dims
    while len(vals) < dims:
        vals.append(0.0)

    box = BoxLayout(
        orientation='horizontal',
        spacing=dp(4),
        size_hint=(1, None),
        height=dp(32),
        pos_hint={'center_y': 0.5},
    )

    inputs: list[StyledTextInput] = []
    for idx in range(dims):
        inp = StyledTextInput(
            text=str(vals[idx]),
            input_filter='float',
            auto_translate=False,
            multiline=False,
            theme=ctx.theme,
            size_hint=(1, 1),
        )

        def _make_cb(i: int):
            def _on_txt(_inst, txt: str) -> None:
                if guard['syncing']:
                    return
                try:
                    vals[i] = float(txt) if txt.strip() not in ('', '-', '.') else 0.0
                    ctx.on_change(tuple(vals))
                except ValueError:
                    pass
            return _on_txt

        inp.bind(text=_make_cb(idx))
        inputs.append(inp)
        box.add_widget(inp)

    def _setter(v) -> None:
        guard['syncing'] = True
        seq = list(v) if isinstance(v, (list, tuple)) else [0.0] * dims
        for i, inp in enumerate(inputs):
            val = seq[i] if i < len(seq) else 0.0
            vals[i] = float(val)
            inp.text = str(val)
        guard['syncing'] = False

    return box, _setter
