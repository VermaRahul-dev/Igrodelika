"""EditorFactory — FieldSpec.editor -> editor widget."""
from .editors import (
    BoolEditor,
    ColorEditor,
    DimensionEditor,
    DimensionPairEditor,
    EnumEditor,
    NumberEditor,
    ReadonlyEditor,
    TextEditor,
)


def create_editor(spec):
    ed = spec.editor if spec else "text"
    if ed == "text":
        return TextEditor(multiline=False)
    if ed == "code":
        return TextEditor(multiline=True)
    if ed == "number":
        return NumberEditor()
    if ed == "dimension":
        return DimensionEditor()
    if ed == "dimension_pair":
        return DimensionPairEditor()
    if ed == "color":
        return ColorEditor()
    if ed == "enum":
        return EnumEditor(choices=spec.choices if spec else None)
    if ed == "bool":
        return BoolEditor()
    if ed == "readonly":
        return ReadonlyEditor()
    return TextEditor(multiline=False)