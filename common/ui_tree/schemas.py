from __future__ import annotations

from .enums import Hint, LayoutType
from .spec import FieldSpec

BUILTIN_SCHEMAS: dict[str, dict] = {
    "layout": {
        "info_tags": {"section", "layout"}, "key_role": "section",
        "fields": {
            "size":   FieldSpec("dimension_pair"),
            "pos":    FieldSpec("dimension_pair"),
            "width":  FieldSpec("dimension"),
            "height": FieldSpec("dimension"),
            "hint":   FieldSpec("enum", choices=Hint),
        },
    },
    "layout_manager": {
        "info_tags": {"section", "layout_manager"}, "key_role": "section",
        "fields": {
            "type":    FieldSpec("enum", choices=LayoutType, default=LayoutType.FRAME),
            "padding": FieldSpec("dimension"),
            "margin":  FieldSpec("dimension"),
            "spacing": FieldSpec("dimension"),
        },
    },
    "background": {
        "info_tags": {"section", "background"}, "key_role": "section",
        "fields": {"color": FieldSpec("color")},
    },
    "events": {
        "info_tags": {"section", "events"}, "key_role": "section",
        "fields": {
            "on_press":   FieldSpec("code"),
            "on_release": FieldSpec("code"),
        },
    },

    "widget": {
        "info_tags": {"widget"}, "key_role": "id",
        "sections": ["layout", "layout_manager", "background", "events"],
        "fields": {"name": FieldSpec("text", type=str)},
    },
    "screen": {"base": "widget", "info_tags": {"widget", "screen"},
               "fields": {"title": FieldSpec("text", type=str, default="")}},
    "button": {"base": "widget", "info_tags": {"widget", "control", "button"},
               "fields": {"text":     FieldSpec("text", type=str, default=""),
                          "on_press": FieldSpec("code")}},
    "label":  {"base": "widget", "info_tags": {"widget", "control", "label"},
               "fields": {"text": FieldSpec("text", type=str, default="")}},

    "root": {"info_tags": {"root"}, "key_role": "registry"},
}