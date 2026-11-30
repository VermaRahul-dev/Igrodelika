"""InspectorPanel — header (type/id/name) + schema sections + generic props."""
from kivy.properties import ObjectProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from common.ui_tree import NodeFactory, UINode

from .editor_factory import create_editor
from .editors import IdEditor, ReadonlyEditor, TextEditor
from .field_row import FieldRow
from .section_panel import SectionPanel


class InspectorPanel(BoxLayout):
    vm = ObjectProperty(None, allownone=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "vertical"
        self.spacing = 4
        self.padding = 4
        self._node = None

        self.add_widget(Label(text="Inspector", size_hint_y=None, height="30dp", bold=True))

        self._body = BoxLayout(orientation="vertical", size_hint_y=None, spacing=4)
        self._body.bind(minimum_height=self._body.setter("height"))

        scroll = ScrollView()
        scroll.add_widget(self._body)
        self.add_widget(scroll)

    def on_vm(self, instance, vm):
        if vm is not None:
            vm.bind(selected_node=self._on_selected)
            vm.bind(on_node_props_changed=self._on_props_changed)
            self._rebuild(vm.selected_node)

    def _on_selected(self, *args):
        self._rebuild(self.vm.selected_node if self.vm else None)

    def _on_props_changed(self, *args):
        pass

    def _rebuild(self, node):
        self._body.clear_widgets()
        self._node = node
        if node is None:
            self._body.add_widget(Label(text="(select a node)", size_hint_y=None, height="30dp"))
            return

        f = NodeFactory()
        schema = f.get(node.uitype) if node.uitype else None

        # ---------- meta + generic (title="") ----------
        meta = BoxLayout(orientation="vertical", spacing=2, size_hint_y=None)
        meta.bind(minimum_height=meta.setter("height"))
        meta.add_widget(self._labeled("type", self._readonly(node.uitype or "")))

        id_ed = IdEditor(vm=self.vm, node=node)
        id_ed.load(node)
        meta.add_widget(self._labeled("id", id_ed))

        name_spec = schema.fields.get("name") if schema else None
        name_ed = create_editor(name_spec) if name_spec else TextEditor(multiline=False)
        meta.add_widget(FieldRow("name", name_spec, name_ed, self.vm,
                                 target_provider=lambda n=node: n, initial_node=node))

        known = set(schema.fields.keys()) if schema else set()
        skip = {"uitype", "id", "name"}
        for key, value in node.data.items():
            if key in known or key in skip or isinstance(value, UINode):
                continue
            meta.add_widget(FieldRow(key, None, create_editor(None), self.vm,
                                     target_provider=lambda n=node: n, initial_node=node))
        self._body.add_widget(meta)

        # ---------- sections ----------
        if schema is not None and schema.sections and "section" not in node.info_tags:
            for sec_name in schema.sections:
                sec_schema = f.get(sec_name)
                if sec_schema is None:
                    continue
                existing = self._get_section(node, sec_name)
                self._body.add_widget(SectionPanel(
                    sec_name, sec_schema.fields, self.vm,
                    target_provider=lambda n=node, s=sec_name: self._ensure_section(n, s),
                    initial_node=existing,
                ))

    @staticmethod
    def _labeled(label, widget):
        row = BoxLayout(orientation="horizontal", size_hint_y=None, height="36dp", spacing=4)
        lbl = Label(text=label, size_hint_x=None, width="100dp",
                    halign="left", valign="middle")
        lbl.bind(size=lambda *a: setattr(lbl, "text_size", (lbl.width, None)))
        row.add_widget(lbl)
        row.add_widget(widget)
        return row

    def _readonly(self, value):
        ed = ReadonlyEditor()
        ed.load(value)
        return ed

    @staticmethod
    def _get_section(node, sec_name):
        v = node.data.get(sec_name)
        return v if isinstance(v, UINode) else None

    def _ensure_section(self, node, sec_name):
        existing = self._get_section(node, sec_name)
        if existing is not None:
            return existing
        f = NodeFactory()
        sec_schema = f.get(sec_name)
        tags = set(sec_schema.info_tags) if sec_schema else set()
        tags.add("section")
        sec = UINode(data={"uitype": sec_name}, info_tags=tags)
        sec.parent = node
        node.data[sec_name] = sec
        return sec