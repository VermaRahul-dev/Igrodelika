from __future__ import annotations

import weakref
from typing import Iterator, Optional



class UINode:
    """One class for every node. `data` holds type/id/name, props, sections, children."""

    _class_info_tags: set[str] = set()

    __slots__ = ("data", "info_tags", "_parent_ref", "__weakref__")

    def __init__(self, data: Optional[dict] = None, *, info_tags=None):
        self.data: dict = data if data is not None else {}
        self.info_tags: set[str] = set(self._class_info_tags) | set(info_tags or ())
        self._parent_ref = None

    # ---- @property over data ----
    @property
    def uitype(self) -> Optional[str]: return self.data.get("uitype")
    @uitype.setter
    def uitype(self, v): self.data["uitype"] = v

    @property
    def node_id(self) -> Optional[str]: return self.data.get("id")
    @node_id.setter
    def node_id(self, v): self.data["id"] = v

    @property
    def name(self) -> Optional[str]: return self.data.get("name")
    @name.setter
    def name(self, v): self.data["name"] = v

    # ---- parent ----
    @property
    def parent(self) -> Optional["UINode"]:
        return self._parent_ref() if self._parent_ref else None

    @parent.setter
    def parent(self, new):
        self._parent_ref = weakref.ref(new) if new is not None else None

    # ---- children over data ----
    def get_ui_children(self) -> list["UINode"]:
        return [v for v in self.data.values()
                if isinstance(v, UINode) and "section" not in v.info_tags]

    def get_sections(self) -> list["UINode"]:
        return [v for v in self.data.values()
                if isinstance(v, UINode) and "section" in v.info_tags]

    def walk(self) -> Iterator["UINode"]:
        yield self
        for child in self.get_ui_children():
            yield from child.walk()

    def find_by_id(self, node_id: str) -> Optional["UINode"]:
        for n in self.walk():
            if n.node_id == node_id:
                return n
        return None

    def has_tag(self, tag: str) -> bool:
        return tag in self.info_tags

    def __repr__(self):
        return (f"<UINode type={self.uitype!r} id={self.node_id!r} "
                f"name={self.name!r} tags={sorted(self.info_tags)}>")