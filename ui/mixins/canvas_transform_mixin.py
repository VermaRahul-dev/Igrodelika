from __future__ import annotations

from kivy.graphics import PopMatrix, PushMatrix, Rotate, Scale
from kivy.properties import BooleanProperty, NumericProperty


class CanvasTransformMixin:
    """Mixin applying 2D rotation, scaling, and flipping via Kivy matrix instructions."""

    angle = NumericProperty(0.0)       # CCW degrees around widget center
    scale_x = NumericProperty(1.0)
    scale_y = NumericProperty(1.0)
    flip_x = BooleanProperty(False)
    flip_y = BooleanProperty(False)

    def __init__(self, **kwargs):
        self._rot_instr = None
        self._scale_instr = None
        self._push_instr = None
        self._pop_instr = None
        super().__init__(**kwargs)
        self.bind(
            pos=self._sync_transform,
            size=self._sync_transform,
            angle=self._on_transform_changed,
            scale_x=self._on_transform_changed,
            scale_y=self._on_transform_changed,
            flip_x=self._on_transform_changed,
            flip_y=self._on_transform_changed,
        )
        self._ensure_transform_instructions()

    def _has_transform(self) -> bool:
        return (
            float(self.angle) != 0.0
            or float(self.scale_x) != 1.0
            or float(self.scale_y) != 1.0
            or bool(self.flip_x)
            or bool(self.flip_y)
        )

    def _effective_scale(self) -> tuple[float, float]:
        sx = float(self.scale_x) * (-1.0 if self.flip_x else 1.0)
        sy = float(self.scale_y) * (-1.0 if self.flip_y else 1.0)
        return sx, sy

    def _on_transform_changed(self, *a) -> None:
        self._ensure_transform_instructions()
        self._sync_transform()

    def _sync_transform(self, *a) -> None:
        if not self._has_transform() or self._rot_instr is None or self._scale_instr is None:
            return
        cx, cy = self.center
        sx, sy = self._effective_scale()
        self._rot_instr.origin = (cx, cy)
        self._rot_instr.angle = float(self.angle)
        self._scale_instr.origin = (cx, cy)
        self._scale_instr.x = sx
        self._scale_instr.y = sy

    def _ensure_transform_instructions(self) -> None:
        if self.canvas is None:
            return

        if not self._has_transform():
            if self._push_instr is not None:
                for instr in (self._push_instr, self._rot_instr, self._scale_instr):
                    if instr is not None and instr in self.canvas.before.children:
                        self.canvas.before.remove(instr)
                self._push_instr = None
                self._rot_instr = None
                self._scale_instr = None
            if self._pop_instr is not None:
                if self._pop_instr in self.canvas.after.children:
                    self.canvas.after.remove(self._pop_instr)
                self._pop_instr = None
            return

        if self._push_instr is None:
            sx, sy = self._effective_scale()
            self._push_instr = PushMatrix()
            self._rot_instr = Rotate(angle=float(self.angle), origin=self.center)
            self._scale_instr = Scale(x=sx, y=sy, origin=self.center)
            self.canvas.before.insert(0, self._push_instr)
            self.canvas.before.insert(1, self._rot_instr)
            self.canvas.before.insert(2, self._scale_instr)

        if self._pop_instr is None:
            self._pop_instr = PopMatrix()
            self.canvas.after.add(self._pop_instr)

        self._sync_transform()

