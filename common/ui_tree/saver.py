from __future__ import annotations

from enum import Enum

from .enums import UNSET
from .factory import NodeFactory
from .node import UINode


class UITreeSaver:
    """UINode -> text (round-trip with UITreeLoader)."""

    @classmethod
    def to_string(cls, root: UINode, factory: NodeFactory | None = None) -> str:
        f = factory or NodeFactory()
        lines: list[str] = []

        builtin = set(__import__("common.ui_tree.schemas", fromlist=["BUILTIN_SCHEMAS"]).BUILTIN_SCHEMAS)
        for name, schema in f._schemas.items():
            if name in builtin:
                continue
            lines.extend(cls._emit_schema(name, schema, f, level=0))
            lines.append("")

        if root.uitype == "root":
            for key, value in root.data.items():
                cls._emit_entry(key, value, f, level=0, out=lines)
        else:
            key = root.name or root.node_id or root.uitype or "root"
            cls._emit_node(root, f, level=0, key=key, out=lines)

        return "\n".join(lines).rstrip() + "\n"

    @classmethod
    def save(cls, root: UINode, path, factory: NodeFactory | None = None) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(cls.to_string(root, factory=factory))

    @classmethod
    def _emit_schema(cls, name, schema, f, level) -> list[str]:
        ind = "    " * level
        out = [f"{ind}<{name}>:"]
        if schema.base:
            out.append(f"{ind}    type: {schema.base}")
        for k, v in schema.defaults.items():
            out.append(f"{ind}    {k}: {cls._fmt(v)}")
        return out

    @classmethod
    def _emit_entry(cls, key, value, f, level, out):
        if isinstance(value, UINode):
            cls._emit_node(value, f, level, key=key, out=out)
        elif isinstance(value, dict):
            ind = "    " * level
            out.append(f"{ind}{key}:")
            for k, v in value.items():
                cls._emit_entry(k, v, f, level + 1, out)
        else:
            ind = "    " * level
            out.append(f"{ind}{key}: {cls._fmt(value)}")

    @classmethod
    def _emit_node(cls, node: UINode, f, level: int, key: str, out: list[str]) -> None:
        ind = "    " * level
        out.append(f"{ind}{key}:")
        sub = level + 1
        sind = "    " * sub

        if node.uitype and node.uitype != key:
            out.append(f"{sind}uitype: {cls._fmt(node.uitype)}")

        schema = f.get(node.uitype) if node.uitype else None
        schema_defaults = schema.defaults if schema else {}
        fields = schema.fields if schema else {}

        skip: set[str] = {"uitype"}
        if node.node_id and node.node_id == key:
            skip.add("id")
        if node.name and node.name == key:
            skip.add("name")

        for k, v in node.data.items():
            if k in skip or isinstance(v, UINode):
                continue
            if k in schema_defaults:
                eff = schema_defaults[k]
            elif k in fields and fields[k].default is not UNSET:
                eff = fields[k].default
            else:
                eff = UNSET
            if eff is not UNSET and v == eff:
                continue
            out.append(f"{sind}{k}: {cls._fmt(v)}")

        for k, v in node.data.items():
            if not isinstance(v, UINode):
                continue
            if "section" in v.info_tags and len(v.data) <= 1 and not v.get_ui_children():
                continue
            cls._emit_entry(k, v, f, sub, out)

    @staticmethod
    def _is_dim_pair(v) -> bool:
        return (isinstance(v, tuple) and len(v) == 2
                and isinstance(v[0], (int, float)) and isinstance(v[1], str))

    @classmethod
    def _fmt(cls, value) -> str:
        if isinstance(value, Enum):
            return value.value
        if isinstance(value, bool):
            return "true" if value else "false"
        if value is None:
            return "null"
        if cls._is_dim_pair(value):
            return f"{value[0]}{value[1]}"
        if isinstance(value, (list, tuple)) and value and all(cls._is_dim_pair(x) for x in value):
            open_, close = ("(", ")") if isinstance(value, tuple) else ("[", "]")
            return open_ + ", ".join(f"{n}{u}" for n, u in value) + close
        if isinstance(value, (list, tuple)):
            return "[" + ", ".join(cls._fmt(v) for v in value) + "]"
        if isinstance(value, dict):
            return "{}" if not value else "{" + ", ".join(f"{k}: {cls._fmt(v)}" for k, v in value.items()) + "}"
        if isinstance(value, str):
            if value == "" or any(c in value for c in ":#[]{}'\""):
                return f"'{value}'" if '"' not in value else f'"{value}"'
            return value
        return repr(value)