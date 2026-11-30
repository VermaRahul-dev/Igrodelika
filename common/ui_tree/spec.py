from __future__ import annotations


from .enums import UNSET


class FieldSpec:
    """
    Metadata describing a single editable field.

    A FieldSpec is *declarative* — it tells editors/parsers/savers:
      - how to edit the field       (``editor``)
      - what Python type it holds   (``type`` / ``choices``)
      - its default value           (``default``)
      - how to present it to users  (``label`` / ``help`` / ``multiline``)
      - whether to persist it       (``persist``)

    It contains NO behaviour: no rendering, no validation logic.
    Those are handled by editor widgets / NodeFactory / UITreeSaver.

    Field categories (by persistence policy):
      - Meta fields (type/id/name)   -> not in FieldSpec; special-cased.
      - Predefined fields            -> in schema.fields, usually with a default;
                                        saved only if value != default.
      - User-defined fields          -> not in schema.fields; always saved.

    Attributes:
        editor (str):
            Editor kind used by Inspector. One of:
            "text", "code", "number", "dimension", "dimension_pair",
            "color", "enum", "bool", "readonly".

        type (type | None):
            Python type for coercion (int/float/str/bool/Enum...).
            Used by NodeFactory.coerce to convert raw file values.

        default (Any):
            Default value. Use ``UNSET`` (sentinel) to mean "no default".
            - ``default is UNSET``  -> field has no default; always saved.
            - ``default = None``    -> explicit None default.
            - ``default = ""``      -> empty-string default.
            Note: a value equal to the default is NOT saved (unless
            ``persist="always"``).

        choices (Enum class | list | None):
            Allowed values. For ``editor="enum"`` pass an Enum class;
            Inspector renders a Spinner with ``[e.value for e in choices]``.
            Also used by NodeFactory.coerce to convert str -> Enum member.

        label (str):
            Human-readable label shown in Inspector.
            If empty, the field key is used.

        help (str):
            Optional tooltip/help text for the field.

        multiline (bool):
            For ``editor="code"``: render a multiline TextInput.

        persist (str):
            Persistence policy:
              - "auto"        -> derived: "always" if no default, else "if_changed"
              - "always"      -> always write to file (even if == default)
              - "if_changed"  -> write only if value != default
              - "never"       -> never write (computed/cached values)
            Use ``effective_persist()`` to get the resolved policy.
    """

    __slots__ = (
        "editor", "type", "default", "choices",
        "label", "help", "multiline", "persist",
    )

    def __init__(self, editor="text", *, type=None, default=UNSET,
                 choices=None, label="", help="", multiline=False,
                 persist="auto"):
        self.editor = editor          # editor kind (see class docstring)
        self.type = type              # Python type for coercion
        self.default = default        # default value; UNSET means "no default"
        self.choices = choices        # Enum class or list of allowed values
        self.label = label            # human-readable label ("" -> use key)
        self.help = help              # optional help/tooltip text
        self.multiline = multiline    # for editor="code"
        self.persist = persist        # "auto" | "always" | "if_changed" | "never"

    def effective_persist(self) -> str:
        """
        Resolve the actual persistence policy.

        - "auto" -> "always" when there is no default, else "if_changed".
        - other values are returned unchanged.
        """
        if self.persist != "auto":
            return self.persist
        return "always" if self.default is UNSET else "if_changed"

    def __repr__(self):
        return (
            f"FieldSpec(editor={self.editor!r}, type={self.type!r}, "
            f"default={self.default!r}, choices={self.choices!r}, "
            f"persist={self.persist!r})"
        )