"""TreeLayout — FloatLayout arranging TreeNodeWidgets by y (flatten order)."""
from kivy.metrics import dp
from kivy.properties import ObjectProperty
from kivy.uix.floatlayout import FloatLayout

from .node_wrapper import NodeWrapper
from .tree_node_widget import TreeNodeWidget


class TreeLayout(FloatLayout):
    vm = ObjectProperty(None, allownone=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.size_hint_y = None
        self.draging = False
        self._root_wrappers = []
        self._widget_by_wrapper = {}

    # ------------------------------------------------------------------ #
    #  Set data
    # ------------------------------------------------------------------ #

    def set_root(self, root):
        expand_states = {}
        def collect(w):
            expand_states[id(w.uinode)] = w.is_expanded
            for c in w.children:
                collect(c)
        for r in self._root_wrappers:
            collect(r)

        self._widget_by_wrapper.clear()
        self.clear_widgets()
        self._root_wrappers = []

        if root is None:
            self.refresh_layout(); return

        wrapper = NodeWrapper(root, depth=0)
        wrapper.is_expanded = expand_states.get(id(root), True)
        self._apply_expand_states(wrapper, expand_states)
        self._root_wrappers = [wrapper]

        self._build_widgets()
        self.refresh_layout()

    def _apply_expand_states(self, wrapper, expand_states):
        wrapper.is_expanded = expand_states.get(id(wrapper.uinode), wrapper.is_expanded)
        for c in wrapper.children:
            self._apply_expand_states(c, expand_states)

    def _build_widgets(self):
        self.clear_widgets()
        self._widget_by_wrapper.clear()

        visible = []
        for r in self._root_wrappers:
            visible.extend(r.flatten())

        current_selected = self.vm.selected_node if self.vm else None

        for wrapper in visible:
            widget = TreeNodeWidget(wrapper=wrapper, tree_layout=self)
            if current_selected is not None and wrapper.uinode is current_selected:
                widget.set_selected(True)
            self._widget_by_wrapper[id(wrapper)] = widget
            self.add_widget(widget)

    # ------------------------------------------------------------------ #
    #  Layout
    # ------------------------------------------------------------------ #

    def refresh_layout(self):
        self._build_widgets()
        self.do_layout()

    def do_layout(self, *args):
        if self.draging:
            return
        if not self._root_wrappers:
            self.height = 0; return

        visible = []
        for r in self._root_wrappers:
            visible.extend(r.flatten())

        row_height = dp(28)
        self.height = max(row_height * len(visible), 0)
        current_y = self.height
        for wrapper in visible:
            widget = self._widget_by_wrapper.get(id(wrapper))
            if widget is None:
                continue
            widget.x = self.x
            widget.width = self.width
            widget.height = row_height
            current_y -= row_height
            widget.y = self.y + current_y

    # ------------------------------------------------------------------ #
    #  Drag & drop
    # ------------------------------------------------------------------ #

    def _find_target_at(self, pos, source_wrapper):
        local_x, local_y = self.to_local(*pos)
        for wrapper in self._iter_visible():
            if wrapper is source_wrapper:
                continue
            widget = self._widget_by_wrapper.get(id(wrapper))
            if widget is None:
                continue
            if (widget.x <= local_x <= widget.x + widget.width
                    and widget.y <= local_y <= widget.y + widget.height):
                return wrapper
        return None

    def _iter_visible(self):
        for r in self._root_wrappers:
            yield from r.flatten()

    def _is_descendant(self, ancestor, candidate) -> bool:
        node = candidate
        while node is not None:
            if node is ancestor:
                return True
            node = node.parent
        return False

    def handle_drop(self, pos, source_wrapper):
        if source_wrapper is None or self.vm is None:
            self.refresh_layout()
            return

        target_wrapper = self._find_target_at(pos, source_wrapper)
        if target_wrapper is not None and target_wrapper is not source_wrapper:
            src = source_wrapper.uinode
            tgt = target_wrapper.uinode
            if self._is_descendant(src, tgt):
                self.vm.error = "Cannot drop into own descendant"
            else:
                position = "inside" if self.vm._is_container(tgt) else "after"
                self.vm.move_node(src, tgt, position)

        self.refresh_layout()