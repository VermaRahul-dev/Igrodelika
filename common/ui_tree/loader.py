from __future__ import annotations

from typing import Any, Optional

from common.utils.serialization import TextDicLoader
from syntax.ast.value_section_nodes import SectionDict

from .factory import NodeFactory
from .node import UINode


class UITreeLoader:
    """dict (from TextDicLoader) -> UINode tree.

    Two passes:
      1. collect `<Name>:` schemas (and `include_schemas` subtrees) into factory.
      2. build the node tree.

    `include:` / `include_schemas:` are expected to be already resolved
    to dicts by TextDicLoader + FileResolver(resolve_keys={...}).
    """

    @classmethod
    def from_file(cls, path, factory: Optional[NodeFactory] = None,
                  resolver=None) -> UINode:
        raw = TextDicLoader.load(path, resolver=resolver)
        return cls.from_dict(raw, factory=factory)

    @classmethod
    def from_dict(cls, raw: dict, factory: Optional[NodeFactory] = None) -> UINode:
        f = factory or NodeFactory()
        cls._collect_schemas(raw, f)
        return cls._build_root(raw, f)

    # ------------------------------------------------------------------ #
    #  Pass 1: schemas
    # ------------------------------------------------------------------ #

    @classmethod
    def _collect_schemas(cls, raw: dict, f: NodeFactory) -> None:
        for key, value in raw.items():
            if cls._is_schema_key(key):
                cls._register_schema(key[1:-1], value, f)
            elif key == "include_schemas" and isinstance(value, dict):
                cls._collect_schemas(value, f)

    @staticmethod
    def _is_schema_key(key: Any) -> bool:
        return isinstance(key, str) and len(key) > 2 and key[0] == "<" and key[-1] == ">"

    @classmethod
    def _register_schema(cls, name: str, value: Any, f: NodeFactory) -> None:
        d = dict(value) if isinstance(value, dict) else {}
        base = d.pop("type", None)
        f.register(name, base=base, defaults=d)

    # ------------------------------------------------------------------ #
    #  Pass 2: tree
    # ------------------------------------------------------------------ #

    @classmethod
    def _build_root(cls, raw: dict, f: NodeFactory) -> UINode:
        keys = [k for k in raw.keys()
                if not cls._is_schema_key(k) and k != "include_schemas"]
        if len(keys) == 1:
            return cls._as_node(cls._build_value(keys[0], raw[keys[0]], f),
                                fallback_type=keys[0])

        root = f.create("root", {}, key=None)
        for k in keys:
            child = cls._as_node(cls._build_value(k, raw[k], f), fallback_type=k)
            cls._attach(root, k, child)
        return root

    @classmethod
    def _as_node(cls, value: Any, fallback_type: str) -> UINode:
        """Ensure the root is always a node."""
        if isinstance(value, UINode):
            return value
        # plain dict / scalar at root -> wrap
        node = UINode(data={}, info_tags={"widget"})
        node.uitype = fallback_type
        if isinstance(value, dict):
            node.data.update(value)
        else:
            node.data["value"] = value
        return node

    @classmethod
    def _build_value(cls, key: str, value: Any, f: NodeFactory) -> Any:
        # include: already resolved to dict -> merge in-place (as if inline)
        if key == "include" and isinstance(value, dict):
            return {k: cls._build_value(k, v, f) for k, v in value.items()}

        # list -> map
        if isinstance(value, list):
            return [cls._build_value(str(i), v, f) for i, v in enumerate(value)]

        # plain dict with `type` -> node
        if isinstance(value, dict) and "uitype" in value:
            return cls._node_from_dict(value, f, key=key,
                                       type_name=value["uitype"])

        # SectionDict: usage of a registered widget (rule 4)
        if isinstance(value, SectionDict):
            schema = f.get(key)
            if schema is not None and schema.key_role == "id":
                return cls._node_from_dict(value, f, key=key, type_name=key)
            # section (rule 3/6): known section or generic
            return cls._section(key, value, f, schema)

        # plain dict -> recurse as mapping (becomes props data)
        if isinstance(value, dict):
            return {k: cls._build_value(k, v, f) for k, v in value.items()}

        # scalar -> value
        return value

    @classmethod
    def _node_from_dict(cls, raw: dict, f: NodeFactory, *, key: str,
                        type_name: str) -> UINode:
        # recurse children/sections first
        built: dict[str, Any] = {}
        for k, v in raw.items():
            if k == "uitype":
                continue
            built[k] = cls._build_value(k, v, f)
        node = f.create(type_name, built, key=key)
        for v in node.data.values():
            if isinstance(v, UINode):
                v.parent = node
        return node

    @classmethod
    def _section(cls, name: str, raw: SectionDict, f: NodeFactory, schema) -> UINode:
        tags = set(schema.info_tags) if schema else set()
        tags.add("section")
        node = UINode(data={"uitype": name}, info_tags=tags)
        for k, v in raw.items():
            node.data[k] = cls._build_value(k, v, f)
        NodeFactory.coerce(schema, node.data)      # ← добавить
        for v in node.data.values():
            if isinstance(v, UINode):
                v.parent = node
        return node

    @staticmethod
    def _attach(parent: UINode, key: str, child: Any) -> None:
        parent.data[key] = child
        if isinstance(child, UINode):
            child.parent = parent