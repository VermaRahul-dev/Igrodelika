from __future__ import annotations

from enum import Enum


class Hint(Enum):
    NONE = "none"; 
    FILL = "fill"; 
    WRAP = "wrap"; 
    FIXED = "fixed"
    CENTER = "center"; 
    START = "start"; 
    END = "end"; 
    STRETCH = "stretch"


class LayoutType(Enum):
    FRAME = "frame"; 
    VBOX = "vbox"; 
    HBOX = "hbox"; 
    GRID = "grid"; 
    STACK = "stack"


class BorderStyle(Enum):
    NONE = "none"; SOLID = "solid"; DASHED = "dashed"; DOTTED = "dotted"


UNSET = object()      # sentinel: FieldSpec.default не задан