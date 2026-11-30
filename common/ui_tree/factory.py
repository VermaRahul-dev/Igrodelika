from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from .node import UINode
from .schemas import BUILTIN_SCHEMAS


@dataclass
class Schema:
    name: str
    base: Optional[str] = None
    info_tags: set[str] = field(default_factory=set)
    key_role: str = "id"
    sections: list[str] = field(default_factory=list)
    fields: dict[str, Any] = field(default_factory=dict)
    defaults: dict[str, Any] = field(default_factory=dict)


class NodeFactory:
    """Shared schema registry (Kivy-Factory-like). `NodeFactory()` -> global."""

    _global_schemas: dict[str, Schema] = {}

    def __init__(self, schemas: Optional[dict[str, Any]] = None):
        self._schemas: dict[str, Schema] = (
            NodeFactory._global_schemas if schemas is None else {}
        )
        if schemas is not None:
            for k, v in schemas.items():
                self.register(k, **v)
        elif not NodeFactory._global_schemas:
            NodeFactory.reset_global()

    @classmethod
    def shared(cls) -> "NodeFactory":
        return cls()

    @classmethod
    def reset_global(cls) -> None:
        cls._global_schemas = {}
        for k, v in BUILTIN_SCHEMAS.items():
            cls._global_schemas[k] = cls._build_schema(k, **v)

    @classmethod
    def _build_schema(cls, name, base=None, info_tags=None, key_role="id",
                      sections=None, fields=None, defaults=None) -> Schema:
        s = Schema(name=name, base=base, info_tags=set(info_tags or ()),
                   key_role=key_role, sections=list(sections or ()),
                   fields=dict(fields or {}), defaults=dict(defaults or {}))
        if base and base in cls._global_schemas:
            b = cls._global_schemas[base]
            s.info_tags |= b.info_tags
            if not s.sections:
                s.sections = list(b.sections)
            merged = dict(b.fields)
            merged.update(s.fields)
            s.fields = merged
            if not info_tags and key_role == "id":
                s.key_role = b.key_role
        return s

    def register(self, name, *, base=None, info_tags=None, key_role="id",
                 sections=None, fields=None, defaults=None) -> None:
        self._schemas[name] = self._build_schema(
            name, base, info_tags, key_role, sections, fields, defaults)

    def get(self, name: str) -> Optional[Schema]:
        return self._schemas.get(name)

    def create(self, type_name: str, data: dict, *, key: Optional[str] = None) -> UINode:
        schema = self.get(type_name)
        info_tags = set(schema.info_tags) if schema else {"widget"}
        node = UINode(data=dict(data), info_tags=info_tags)
        node.uitype = type_name

        if key is not None and "id" not in node.data:
            node.data["id"] = key
        if "name" not in node.data and node.data.get("id"):
            node.data["name"] = node.data["id"]

        if schema:
            self.coerce(schema, node.data)
        return node

    @staticmethod
    def coerce(schema, data: dict) -> None:
        if schema is None:
            return
        for fname, spec in schema.fields.items():
            if fname not in data:
                continue
            v = data[fname]
            if isinstance(v, UINode):
                continue
            if spec.choices is not None and not isinstance(v, spec.choices):
                try:
                    data[fname] = spec.choices(v)
                except (ValueError, KeyError):
                    pass
            elif spec.type is bool:
                data[fname] = v if isinstance(v, bool) else str(v).lower() in ("true", "1", "yes")
            elif spec.type is not None and not isinstance(v, spec.type):
                try:
                    data[fname] = spec.type(v)
                except (TypeError, ValueError):
                    pass