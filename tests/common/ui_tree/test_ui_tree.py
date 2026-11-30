"""Tests for common/ui_tree round-trip."""

import pytest

from common.ui_tree import (
    NodeFactory,
    UINode,
    UITreeLoader,
    UITreeSaver,
)
from common.ui_tree.enums import LayoutType
from common.utils.serialization import TextDicLoader

SAMPLE = """
<MyButton>:
    type: button
    text: OK

<MyWidget>:
    type: screen
    layout:
        layout_type: vbox

MyScreen:
    type: screen
    layout:
        size: (100%, 100%)
        layout_type: vbox
    btn_ok:
        type: MyButton
        text: Press
    lbl:
        type: label
    plain_prop: 23
"""


@pytest.fixture(autouse=True)
def fresh_factory():
    NodeFactory.reset_global()
    yield
    NodeFactory.reset_global()


@pytest.fixture
def root():
    raw = TextDicLoader.txt_to_dict(SAMPLE)
    return UITreeLoader.from_dict(raw)


# --------------------------------------------------------------------------- #
#  Parsing
# --------------------------------------------------------------------------- #

def test_schema_registered(root):
    f = NodeFactory()
    s = f.get("MyButton")
    assert s is not None
    assert s.base == "button"
    assert s.key_role == "id"            # inherited from base
    assert s.defaults == {"text": "OK"}


def test_root_is_node(root):
    assert isinstance(root, UINode)
    assert root.uitype == "screen"
    assert root.name == "MyScreen"
    assert root.node_id == "MyScreen"


def test_default_override(root):
    btn = root.data["btn_ok"]
    assert isinstance(btn, UINode)
    assert btn.uitype == "MyButton"
    assert btn.node_id == "btn_ok"
    assert btn.data["text"] == "Press"   # overrides default "OK"


def test_default_applied(root):
    lbl = root.data["lbl"]
    assert lbl.type == "label"
    assert lbl.node_id == "lbl"
    assert lbl.data["text"] == ""        # default from `label` schema


def test_section_is_section(root):
    layout = root.data["layout"]
    assert isinstance(layout, UINode)
    assert "section" in layout.info_tags
    assert layout.uitype == "layout"
    assert layout.data["size"] == ((100, "%"), (100, "%"))
    assert layout.data["layout_type"] == LayoutType.VBOX


def test_plain_prop(root):
    assert root.data["plain_prop"] == 23


def test_getters(root):
    children = root.get_ui_children()
    ids = {c.node_id or c.name for c in children}
    assert "btn_ok" in ids and "lbl" in ids
    sections = root.get_sections()
    assert any(s.type == "layout" for s in sections)


# --------------------------------------------------------------------------- #
#  Round-trip
# --------------------------------------------------------------------------- #

def test_roundtrip(root):
    txt = UITreeSaver.to_string(root)
    raw2 = TextDicLoader.txt_to_dict(txt)
    root2 = UITreeLoader.from_dict(raw2)

    assert root2.uitype == root.type
    assert root2.name == root.name

    b1, b2 = root.data["btn_ok"], root2.data["btn_ok"]
    assert b1.type == b2.type
    assert b1.node_id == b2.node_id
    assert b1.data["text"] == b2.data["text"]

    l1, l2 = root.data["layout"], root2.data["layout"]
    assert l1.data["size"] == l2.data["size"]
    assert l1.data["layout_type"] == l2.data["layout_type"]

    assert root2.data["plain_prop"] == 23


def test_default_not_serialized(root):
    txt = UITreeSaver.to_string(root)
    # label.text default "" must not appear as `text: ''`
    assert "text: ''" not in txt
    # <MyButton> default text: OK is a SCHEMA default -> may appear in <MyButton>:,
    # but not on the `btn_ok` instance (it has text: Press)
    # btn_ok section
    lines = txt.splitlines()
    # find btn_ok: and check next line
    for i, line in enumerate(lines):
        if line.strip() == "btn_ok:":
            following = lines[i + 1].strip()
            assert following.startswith("type: MyButton"), following
            # no text: "" line right after; text must be Press (non-default)
            assert lines[i + 2].strip() == "text: Press"
            break
    else:
        pytest.fail("btn_ok: not found in output")