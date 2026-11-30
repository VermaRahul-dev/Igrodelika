"""NodeWrapper — display data for one tree row (built from UINode)."""
from __future__ import annotations

from common.ui_tree import UINode


class NodeWrapper:
    def __init__(self, uinode: UINode, depth: int = 0):
        self.uinode = uinode
        self.depth = depth
        self.is_expanded = True
        self.children = [NodeWrapper(c, depth + 1) for c in uinode.get_ui_children()]

    @property
    def is_leaf(self) -> bool:
        return not self.children

    @property
    def text(self) -> str:
        n = self.uinode
        label = n.node_id or n.name or n.uitype or "?"
        t = n.uitype or "?"
        if n.name and n.name != label:
            return f"{label} ({t}) — {n.name}"
        return f"{label} ({t})"

    def flatten(self):
        yield self
        if self.is_expanded:
            for c in self.children:
                yield from c.flatten()