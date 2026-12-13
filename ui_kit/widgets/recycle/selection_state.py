from kivy.event import EventDispatcher
from kivy.properties import ListProperty, NumericProperty, OptionProperty


class SelectionState(EventDispatcher):
    """Single source of truth for current and selected items in StyledRecycleView.

    - current: index of the focused item (-1 if none).
    - selected: list of selected indices.
    - selection_mode: 'none' | 'single' | 'single-toggle' | 'multiple'.
    """
    current = NumericProperty(-1)
    selected = ListProperty([])
    selection_mode = OptionProperty(
        'multiple',
        options=('none', 'single', 'single-toggle', 'multiple'),
    )

    def set_current(self, index: int) -> None:
        """Sets the current (focused) index."""
        self.current = index

    def toggle(self, index: int) -> None:
        """Toggles selection of the item at `index` based on `selection_mode`."""
        if self.selection_mode == 'none':
            return

        if self.selection_mode == 'multiple':
            if index in self.selected:
                self.selected = [i for i in self.selected if i != index]
            else:
                self.selected = self.selected + [index]
        elif self.selection_mode in ('single', 'single-toggle'):
            if self.selection_mode == 'single-toggle' and index in self.selected:
                self.selected = []
            else:
                self.selected = [index]

    def clear(self) -> None:
        """Clears both current index and selection."""
        self.selected = []
        self.current = -1