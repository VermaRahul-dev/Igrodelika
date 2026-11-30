"""
ViewModelSpec: declarative spec for a ViewModel.

Used by:
    - UINode.view_model (declares which ViewModel is bound to a node)
    - ViewModelGenerator (generates a scaffold .py file)
"""
from __future__ import annotations

from typing import Dict, Optional


class ViewModelSpec:
    """..."""

    __slots__ = ("class_name", "module", "base", "fields", "commands")

    def __init__(
        self,
        class_name: str = "",
        module: Optional[str] = None,
        base: Optional[str] = None,
        fields: Optional[Dict[str, str]] = None,
        commands: Optional[Dict[str, str]] = None,
    ):
        self.class_name = class_name
        self.module = module
        self.base = base
        self.fields = fields or {}
        self.commands = commands or {}

    @classmethod
    def from_dict(cls, d) -> "ViewModelSpec":
        if isinstance(d, str):
            return cls(class_name=d)
        if not isinstance(d, dict):
            return cls()
        return cls(
            class_name=d.get("class", d.get("class_name", "")),
            module=d.get("module"),
            base=d.get("base"),
            fields=d.get("fields") or {},
            commands=d.get("commands") or {},
        )

    def to_dict(self, collapse: bool = True) -> dict:
        result: dict = {}
        if self.class_name:
            result["class"] = self.class_name
        if self.module:
            result["module"] = self.module
        if self.base:
            result["base"] = self.base
        if self.fields:
            result["fields"] = self.fields
        if self.commands:
            result["commands"] = self.commands
        return result

    def __repr__(self) -> str:
        return f"<ViewModelSpec class={self.class_name!r} module={self.module!r}>"