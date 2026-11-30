"""
TreeNodeWidget — single row in the tree (label + indent + expand arrow + drag).

Custom drag (no DragBehavior) — like SortListItemView:
    on_touch_down: grab + record start
    on_touch_move: follow finger (y only)
    on_touch_up:   drop via tree_layout.handle_drop
"""
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ObjectProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label


_SELECTED_COLOR = (1, 1, 0, 1)
_NORMAL_COLOR = (1, 1, 1, 1)
_DRAG_THRESHOLD = 8


class TreeNodeWidget(BoxLayout):
    """Single tree row: expand arrow + label. Draggable (custom)."""

    wrapper = ObjectProperty(None, allownone=True)
    tree_layout = ObjectProperty(None, allownone=True)
    is_selected = BooleanProperty(False)

    # Class-level reference to the dragged wrapper
    _drag_source_wrapper = None

    def __init__(self, wrapper=None, tree_layout=None, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "horizontal"
        self.size_hint_y = None
        self.height = dp(28)
        self.spacing = dp(2)
        self.padding = (0, 0)

        self._drag_start_pos = None
        self._is_dragging = False

        self.wrapper = wrapper
        self.tree_layout = tree_layout

        if self.wrapper is not None:
            self._build()

    # ------------------------------------------------------------------ #
    #  Build UI
    # ------------------------------------------------------------------ #

    def _build(self):
        self.clear_widgets()
        wrapper = self.wrapper
        if wrapper is None:
            return

        # Indent
        indent = Label(
            size_hint_x=None,
            width=dp(wrapper.depth * 16),
            text="",
        )
        self.add_widget(indent)

        # Expand/collapse arrow
        if wrapper.is_leaf:
            arrow = Label(text="", size_hint_x=None, width=dp(20))
        else:
            arrow = Label(
                text="▼" if wrapper.is_expanded else "▶",
                size_hint_x=None,
                width=dp(20),
                font_size=dp(12),
            )
        self.add_widget(arrow)


        # Label
        self._label = Label(
            text=wrapper.text,
            halign="left",
            valign="middle",
            color=_SELECTED_COLOR if self.is_selected else _NORMAL_COLOR,
            size_hint=(1, 1),
        )
        self._label.bind(size=lambda *a: setattr(self._label, "text_size", (self._label.width, None)))
        self.add_widget(self._label)

    def _on_toggle_expand(self, *args):
        if self.wrapper is None:
            return
        self.wrapper.is_expanded = not self.wrapper.is_expanded
        print(f"[toggle_expand] {self.wrapper.uinode.node_id} is_expanded = {self.wrapper.is_expanded}")
        if self.tree_layout is not None:
            self.tree_layout.refresh_layout()

    # ------------------------------------------------------------------ #
    #  Selection / highlight
    # ------------------------------------------------------------------ #

    def set_selected(self, selected: bool):
        self.is_selected = selected
        if hasattr(self, "_label") and self._label is not None:
            self._label.color = _SELECTED_COLOR if selected else _NORMAL_COLOR

    # ------------------------------------------------------------------ #
    #  Custom drag (no DragBehavior)
    # ------------------------------------------------------------------ #

    def on_touch_down(self, touch):
        # Only left mouse button / touch
        if getattr(touch, "is_mouse_scrolling", False):
            return super().on_touch_down(touch)

        if self.collide_point(*touch.pos):
            touch.grab(self)
            self._drag_start_pos = touch.pos
            self._is_dragging = False
            return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if touch.grab_current is not self:
            return super().on_touch_move(touch)

        if self._drag_start_pos is None:
            return super().on_touch_move(touch)

        dx = touch.pos[0] - self._drag_start_pos[0]
        dy = touch.pos[1] - self._drag_start_pos[1]

        if not self._is_dragging and (abs(dx) > _DRAG_THRESHOLD or abs(dy) > _DRAG_THRESHOLD):
            # Start drag
            self._is_dragging = True
            TreeNodeWidget._drag_source_wrapper = self.wrapper
            if self.tree_layout is not None:
                self.tree_layout.draging = True
            self.opacity = 0.6

        if self._is_dragging:
            self.y = touch.y - self.height / 2
            return True

        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if touch.grab_current is not self:
            return super().on_touch_up(touch)

        touch.ungrab(self)
        self.opacity = 1.0

        if self._is_dragging:
            # --- Drop ---
            if self.tree_layout is not None:
                self.tree_layout.draging = False
                self.tree_layout.handle_drop(touch.pos, self.wrapper)
        else:
            # --- Simple click ---
            if (
                self.wrapper is not None
                and self.tree_layout is not None
                and self.tree_layout.vm is not None
                and self.collide_point(*touch.pos)
            ):
                vm = self.tree_layout.vm
                already_selected = vm.selected_node is self.wrapper.uinode

                # 1. Select + highlight
                vm.selected_node = self.wrapper.uinode
                for widget in self.tree_layout._widget_by_wrapper.values():
                    widget.set_selected(widget.wrapper.uinode is self.wrapper.uinode)

                # 2. Toggle expand only if it was already selected (and not leaf)
                if already_selected and not self.wrapper.is_leaf:
                    self.wrapper.is_expanded = not self.wrapper.is_expanded
                    self.tree_layout.refresh_layout()
        self._drag_start_pos = None
        self._is_dragging = False
        return True