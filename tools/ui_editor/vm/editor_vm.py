"""
EditorVM — central state for the UI Editor (new ui_tree).

Signals:
    on_tree_changed        tree structure changed (add/remove/move/sync)
    on_node_props_changed  a node's data was changed via set_node_prop
    selected_node          ObjectProperty — currently selected UINode
    loaded_root            ObjectProperty — root UINode (type="root" wrapper)
"""
from __future__ import annotations

from typing import Optional

from kivy.event import EventDispatcher
from kivy.properties import BooleanProperty, ObjectProperty, StringProperty

from common.ui_tree import NodeFactory, UINode, UITreeLoader, UITreeSaver
from common.utils.serialization import TextDicLoader


class EditorVM(EventDispatcher):
    loaded_root = ObjectProperty(None, allownone=True)
    selected_node = ObjectProperty(None, allownone=True)
    file_path = StringProperty("")
    dirty = BooleanProperty(False)
    error = StringProperty("")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.register_event_type("on_tree_changed")
        self.register_event_type("on_node_props_changed")

    def on_tree_changed(self, *args): pass
    def on_node_props_changed(self, *args): pass

    def force_refresh_tree(self):
        self.dispatch("on_tree_changed", self.loaded_root)

    # ------------------------------------------------------------------ #
    #  File ops
    # ------------------------------------------------------------------ #

    def new(self):
        self.loaded_root = None
        self.selected_node = None
        self.file_path = ""
        self.dirty = False
        self.error = ""
        self.dispatch("on_tree_changed", None)

    def open(self, path: str):
        self.error = ""
        try:
            self.loaded_root = UITreeLoader.from_file(path)
            self.file_path = path
            self.selected_node = None
            self.dirty = False
            self.dispatch("on_tree_changed", self.loaded_root)
        except Exception as exc:
            self.error = f"Failed to open {path}: {exc}"
            raise

    def save(self):
        self.error = ""
        if self.loaded_root is None:
            self.error = "Nothing to save"; return
        if not self.file_path:
            self.error = "No file path — use Save As"; return
        try:
            UITreeSaver.save(self.loaded_root, self.file_path)
            self.dirty = False
        except Exception as exc:
            self.error = f"Failed to save: {exc}"; raise

    def save_as(self, path: str):
        self.file_path = path
        self.save()

    # ------------------------------------------------------------------ #
    #  Text <-> Visual sync
    # ------------------------------------------------------------------ #

    def sync_to_text(self) -> str:
        if self.loaded_root is None:
            return ""
        return UITreeSaver.to_string(self.loaded_root)

    def sync_from_text(self, text: str):
        self.error = ""
        try:
            raw = TextDicLoader.txt_to_dict(text)
            self.loaded_root = UITreeLoader.from_dict(raw)
            self.dirty = True
            self.dispatch("on_tree_changed", self.loaded_root)
        except Exception as exc:
            self.error = f"Syntax error: {exc}"; raise

    # ------------------------------------------------------------------ #
    #  New app / screen
    # ------------------------------------------------------------------ #

    def new_app(self, name: str = "App", title: str = "Untitled"):
        root = NodeFactory().create("root", {})
        app = NodeFactory().create("app", {"title": title}, key=name)
        self._attach(root, name, app)
        self.loaded_root = root
        self.selected_node = app
        self.file_path = ""
        self.dirty = True
        self.error = ""
        self.dispatch("on_tree_changed", root)

    def new_screen(self, name: str = "main", title: str = "Main"):
        screen = NodeFactory().create("screen", {"title": title}, key=name)
        self.loaded_root = screen
        self.selected_node = screen
        self.file_path = ""
        self.dirty = True
        self.error = ""
        self.dispatch("on_tree_changed", screen)

    # ------------------------------------------------------------------ #
    #  Add / remove / move
    # ------------------------------------------------------------------ #

    def add_node(self, type_name: str, node_id: Optional[str] = None) -> Optional[UINode]:
        if self.loaded_root is None:
            self.error = "Create or open a UI first"
            return None

        sel = self.selected_node
        key = node_id or self._unique_key(type_name)
        node = NodeFactory().create(type_name, {}, key=key)

        if sel is None:
            parent = self.loaded_root
        elif self._is_container(sel):
            parent = sel
        else:
            parent = sel.parent or self.loaded_root

        self._attach(parent, key, node)
        # non-container selected -> insert right after it (not appended at end)
        if sel is not None and not self._is_container(sel) and parent is (sel.parent or self.loaded_root):
            self._move_after(parent, key, sel)

        self.selected_node = node
        self.dirty = True
        self.dispatch("on_tree_changed", self.loaded_root)
        return node
    
    def remove_node(self, node: UINode):
        if node is None or node.parent is None:
            return
        parent = node.parent
        key = next((k for k, v in parent.data.items() if v is node), None)
        if key is not None:
            del parent.data[key]
        self.selected_node = parent
        self.dirty = True
        self.dispatch("on_tree_changed", self.loaded_root)

    def move_node(self, source: UINode, target: UINode, position: str = "inside") -> bool:
        if source is None or target is None or source is target:
            return False
        if self.loaded_root is None:
            return False

        # cycle guard: source cannot be moved into its own descendant
        anc = target.parent
        while anc is not None:
            if anc is source:
                self.error = "Cannot move node into its own descendant"
                return False
            anc = anc.parent

        old_parent = source.parent
        if old_parent is None:
            self.error = "Source has no parent"
            return False

        if position == "inside":
            if not self._is_container(target):
                self.error = "Target cannot have children"
                return False
            new_parent = target
        elif position == "after":
            new_parent = target.parent
            if new_parent is None:
                self.error = "Target has no parent"
                return False
        else:
            self.error = f"Unknown position: {position}"
            return False

        # remove from old parent
        old_key = next((k for k, v in old_parent.data.items() if v is source), None)
        if old_key is not None:
            del old_parent.data[old_key]

        # keep id/name on move; only generate if it was missing
        new_key = old_key or self._unique_key(source.uitype or "node")
        new_parent.data[new_key] = source
        source.parent = new_parent

        # "after" -> place immediately after target (dict order)
        if position == "after" and target.parent is new_parent:
            self._move_after(new_parent, new_key, target)

        self.selected_node = source
        self.dirty = True
        self.dispatch("on_tree_changed", self.loaded_root)
        return True


    def rename_node(self, node: UINode, new_id: str) -> bool:
        if node is None or not new_id or new_id == node.node_id:
            return False
        parent = node.parent
        if parent is None:
            self.error = "Cannot rename root"
            return False

        # unique across the whole tree (exclude self)
        existing = set()
        if self.loaded_root is not None:
            for n in self.loaded_root.walk():
                if n is node:
                    continue
                if n.node_id:
                    existing.add(n.node_id)
                if n.name:
                    existing.add(n.name)
        if new_id in existing:
            self.error = f"Id already exists: {new_id}"
            return False

        # find old key in parent.data
        old_key = next((k for k, v in parent.data.items() if v is node), None)
        if old_key is None:
            self.error = "Node is not attached to its parent"
            return False

        # rename key in parent.data (preserve order)
        new_data = {}
        for k, v in parent.data.items():
            new_data[new_id if k == old_key else k] = v
        parent.data.clear()
        parent.data.update(new_data)

        # sync id; update name only if it was auto (== old id)
        old_id = node.node_id
        node.data["id"] = new_id
        if node.data.get("name") in (None, old_id):
            node.data["name"] = new_id

        self.selected_node = node
        self.dirty = True
        self.dispatch("on_tree_changed", self.loaded_root)
        return True

    # ------------------------------------------------------------------ #
    #  Props (Inspector)
    # ------------------------------------------------------------------ #

    def set_node_prop(self, node: UINode, key: str, value) -> None:
        if node is None or key == "type":
            return
        if value is None:
            node.data.pop(key, None)
        else:
            node.data[key] = value
        self.dirty = True
        self.dispatch("on_node_props_changed", node, key)

    # ------------------------------------------------------------------ #
    #  Helpers
    # ------------------------------------------------------------------ #

    # ------------------------------------------------------------------ #
    #  Helpers
    # ------------------------------------------------------------------ #

    _CONTAINER_TYPES = {"app", "screen", "root", "container", "widget"}

    def _is_container(self, node: UINode) -> bool:
        """Node can hold children: known container type and not a section."""
        return node.uitype in self._CONTAINER_TYPES and not node.has_tag("section")

    def _unique_key(self, base: str) -> str:
        existing = set()
        if self.loaded_root is not None:
            for n in self.loaded_root.walk():
                if n.node_id:
                    existing.add(n.node_id)
                if n.name:
                    existing.add(n.name)
        if base not in existing:
            return base
        i = 1
        while f"{base}_{i}" in existing:
            i += 1
        return f"{base}_{i}"

    @staticmethod
    def _attach(parent: UINode, key: str, child: UINode) -> None:
        parent.data[key] = child
        child.parent = parent

    @staticmethod
    def _move_after(parent: UINode, key: str, after: UINode) -> None:
        """Reorder parent.data so that `key` sits immediately after `after`."""
        if key not in parent.data:
            return
        value = parent.data.pop(key)
        new_data = {}
        inserted = False
        for k, v in parent.data.items():
            new_data[k] = v
            if v is after:
                new_data[key] = value
                inserted = True
        if not inserted:
            new_data[key] = value
        parent.data.clear()
        parent.data.update(new_data)