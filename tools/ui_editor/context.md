Вот актуальный контекст **только по `tools/ui_editor`** — то, что сейчас реально в коде (по нашим бандлам/правкам/скрину), без `ui_tree`/сериализации.

---

# `CONTEXT_UI_EDITOR.md` — состояние `tools/ui_editor`

## Запуск
```bash
python -m tools.ui_editor
```
`app.py` → `UIEditorApp.build()`:
- грузит **все** `kv/*.kv` (`Builder.load_file`);
- создаёт `EditorVM()`;
- `UIEditorRoot(vm=...)`.

## Структура (фактическая)
```
tools/ui_editor/
    __main__.py
    app.py                      # UIEditorApp, run()
    kv/main.kv                  # <UIEditorRoot>, <VisualTab>
    vm/editor_vm.py             # EditorVM
    widgets/
        ui_editor_root.py       # UIEditorRoot (toolbar + tabs + status)
        text_tab.py             # заглушка
        visual_tab/
            __init__.py
            visual_tab.py       # VisualTab (vm + ссылки palette/tree/preview/inspector)
        dialogs/
            __init__.py
            file_dialog.py      # FileDialog (open/save)
            new_dialog.py       # NewDialog (App/Screen/Cancel)
        palette_panel/
            __init__.py
            palette_panel.py    # PalettePanel (button/label/container)
        tree_panel/
            __init__.py
            tree_panel.py       # TreePanel (header + ScrollView)
            tree_layout.py      # TreeLayout (FloatLayout, drag&drop)
            tree_node_widget.py # TreeNodeWidget (click/drag)
            node_wrapper.py     # NodeWrapper (display)
        preview_panel/
            __init__.py
            preview_panel.py    # PreviewPanel (заглушка: Selected: ...)
        inspector_panel/
            __init__.py         # InspectorPanel
            inspector_panel.py  # header + SectionPanel(s) + generic
            section_panel.py    # SectionPanel (схлопывание) — ПРОБЛЕМНОЕ МЕСТО
            field_row.py        # FieldRow (label + editor, target_provider)
            editor_factory.py   # create_editor(FieldSpec) -> widget
            editors/
                __init__.py
                id_editor.py        # IdEditor (формат + rename_node)
                text_editor.py      # TextEditor (single/multiline)
                number_editor.py
                dimension_editor.py
                dimension_pair.py
                color_editor.py     # ColorEditor (hex + превью)
                enum_editor.py      # EnumEditor (Spinner)
                bool_editor.py
                readonly_editor.py
```

## `main.kv`
- `<UIEditorRoot>`: тулбар (`New`/`Open`/`Save`/`Save As` + `file_path` + `*` dirty) → разделитель → `TabbedPanel` (`Visual`/`Text`) → статус-бар (`vm.error`).
- `<VisualTab>`: `Splitter`(palette) | `Splitter`(tree) | `PreviewPanel` (flex) | `Splitter`(inspector).
- `<VisualTab>` имеет `ObjectProperty`: `palette`, `tree`, `preview`, `inspector` + `id` у панелей; `VisualTab.on_vm`/`on_kv_post` → `_apply_vm` (раздаёт `vm` по ссылкам).

## `EditorVM` (текущий API)
`EventDispatcher`, свойства: `loaded_root: UINode`, `selected_node: UINode`, `file_path`, `dirty`, `error`.
События: `on_tree_changed`, `on_node_props_changed`.

Методы:
- **File**: `new()`, `open(path)` (loader, без root-обёртки), `save()`, `save_as(path)`.
- **Sync**: `sync_to_text() -> str`, `sync_from_text(text)`.
- **New**: `new_app()`, `new_screen()` (без `root`-обёртки; `loaded_root = screen/app`).
- **Tree**: `add_node(type_name, node_id=None)` (в контейнер → внутрь, иначе → после), `remove_node(node)`, `move_node(source, target, "inside"|"after")`.
- **Rename**: `rename_node(node, new_id) -> bool` (проверка формата/уникальности/резерва; ключ в `parent.data`, `data["id"]`, `name` если авто).
- **Props**: `set_node_prop(node, key, value)` → `data[key]=value` + `dispatch("on_node_props_changed")`.
- **Helpers**: `_is_container` (`uitype in {"app","screen","root","container","widget"}` и не section), `_unique_key(base)` (по `walk()`), `_attach`, `_move_after`.

## `TreePanel` (работает)
- `NodeWrapper` — `uinode`, `depth`, `is_expanded`, `children` (из `get_ui_children`), `is_leaf`, `text` (`name`/`id`/`uitype`).
- `TreeLayout(FloatLayout)` — `set_root(root)`, `do_layout` (y по flatten), `handle_drop` (`inside` если `vm._is_container`, иначе `after`), `_find_target_at`, `_is_descendant`, `draging`.
- `TreeNodeWidget` — свой drag (grab, порог 8dp), click → select; **повторный клик** → toggle expand. `_is_dragging`/`_drag_start_pos`.
- `TreePanel` — bind `loaded_root`, `on_tree_changed`, `selected_node` → `set_root` + `_highlight_selected`.

## `PalettePanel`
`node_types = ["button","label","container"]`, клик → `vm.add_node(type_name)`. Ошибок нет.

## `InspectorPanel` (в работе)
- `vm = ObjectProperty`; `on_vm` → bind `selected_node` + `on_node_props_changed` → `_rebuild`.
- `_rebuild(node)`:
  - `meta`-блок (`BoxLayout`, `title=""`): `type` (`ReadonlyEditor`), `id` (`IdEditor`), `name` (`FieldRow`/`TextEditor`), generic (ключи `data` не в `schema.fields`, не `{uitype,id,name}`, не `UINode`).
  - секции: `for sec_name in schema.sections` → `SectionPanel(sec_name, sec_schema.fields, vm, target_provider=_ensure_section, initial_node=existing)`.
- `_ensure_section(node, sec_name)` — lazy: если `node.data[sec_name]` нет — создать `UINode(data={"uitype": sec_name}, info_tags=...)`, `_attach`, вернуть.
- `_get_section` — вернуть существующую (или `None`).

## `SectionPanel` — **ГЛАВНАЯ ПРОБЛЕМА**
- Сейчас: `BoxLayout` (`size_hint_y=None`), header (`▼/▶`, фон) + `_body` (`BoxLayout`, `FieldRow`s).
- **Симптомы**: при collapse/expand **наезжают** секции друг на друга; `events` «залезает» на `background`; «иногда не разворачивается».
- **Причина**: `minimum_height`/`height` не синхронизируются в нужный момент; `opacity=0` не убирает детей из layout; `_body.height=0` перезаписывается `minimum_height`; порядок `do_layout`.
- **Попытки** (неудачные): `bind(minimum_height=...)`, `_refresh_height`, `clear_widgets/add_widget` — наезды остаются.
- **Что нужно**: **независимый** `SectionPanel` (без `UINode`/`FieldRow` внутри) — принимает **готовые виджеты** (строки) + `title`; collapse = `body.disabled=True`, `body.opacity=0`, `body.height=0`; expand = вернуть `body.minimum_height`; **жёсткий** `SectionPanel.height = header + (0 if collapsed else body.minimum_height)`; без магии `minimum_height`-bind на `SectionPanel` (только `_body`).

## `PreviewPanel` — заглушка
`on_vm` → bind `loaded_root`/`on_tree_changed`/`selected_node` → `_on_loaded_ui_changed`: показывает «(preview not implemented yet)\nSelected: <id> [<uitype>]». **Реального рендера нет** (`WIDGET_MAP` — TODO).

## `TextTab` — заглушка
(пустой/`Label`). `sync_to_text`/`sync_from_text` в VM **есть**, но `TextTab` их **не использует**. TODO: `TextInput` + кнопки Sync + bind `vm`.

## Что **работает**
- `New → Screen` → `main`; `New → App` (без экранов); палитра (`button`/`label`/`container`); дерево (select/toggle/drag&drop); `rename` (`id`); `save`/`open` (round-trip `uitype:`); инспектор: `type`/`id`/`name` + **секции** (`layout`/`layout_manager`/`background`/`events`), lazy-create; `set_node_prop`.

## Что **сломано / не сделано**
1. **`SectionPanel`** — наезды, «иногда не разворачивается». **Приоритет №1.**
2. **`PreviewPanel`** — нет рендера (`WIDGET_MAP`).
3. **`TextTab`** — нет синхронизации (Visual ↔ Text).
4. **`IdPicker`** (ссылки на `id`) — отложен.
5. **`data`-секция** (биндинги) — отложена.
6. **`events`** — одна секция (позже — `touch_events`/`resize_events`).
7. **Универсальность** (`SectionPanel`/`InspectorPanel` без `ui_tree`) — через **адаптеры**, позже.

## Решения (зафиксировано)
- `type` → **`uitype`** (ключ `data["uitype"]`); `id` — ключ в `parent.data` + `data["id"]`; `name` — `data["name"]` (по умолчанию = `id`; в файл — если `≠ id`).
- `id` — **редактируется** (`IdEditor`: формат `[A-Za-z_][A-Za-z0-9_]*`, `_RESERVED={uitype,id,name}`, `rename_node`); `name` — `TextEditor`; `type` — readonly.
- `layout_manager` — секция (`type`/`padding`/`margin`/`spacing`); `layout` — геометрия (`size`/`pos`/`width`/`height`/`hint`); `content_params` — **удалён**; `background` — `color`; `events` — `on_press`/`on_release`.
- Пустые секции **не сохраняются** (saver: `len(data)<=1` → skip); в инспекторе — **видны** (из `schema.sections`).
- `persist`: `auto` → `always` (нет `default`) / `if_changed` (есть); `create` **не** материализует дефолты.
- Bundle: `FileUtils.bundle`/`unbundle` (шапка `# src:`, `unbundle` из шапки, `recursive`); `bundle.py` (CLI/интерактив).

## Следующие шаги (предложение)
1. **`SectionPanel`** — переписать: **независимый** (принимает `list[widget]` + `title`), collapse = `height=0`/`opacity=0`/`disabled=True`, expand = `minimum_height`; `SectionPanel.height` — **явно** (header + body). **Приоритет №1.**
2. **`PreviewPanel`** — `WIDGET_MAP` (`uitype` → Kivy widget), рекурсивный рендер `UINode` → `Widget`; bind `selected_node`/`on_tree_changed`.
3. **`TextTab`** — `TextInput` + Sync (`vm.sync_to_text`/`sync_from_text`).
4. **Адаптеры** (`UINodeAdapter`/`DictAdapter`) — для независимости `InspectorPanel`/`SectionPanel`.
5. **`IdPicker`**, `data`-секция, `events`-split — позже.

---

Коротко: **приложение работает** (дерево/палитра/rename/save/open/инспектор-поля), **но `SectionPanel` — болен** (наезды/не expand), **`Preview`/`Text` — заглушки**. Следующий фокус — **`SectionPanel` (независимый) → `PreviewPanel` → `TextTab`**.