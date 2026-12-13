from __future__ import annotations

from .canvas_draw_mixin import CanvasDrawMixin, _any_nonzero, _has_color
from .localization_mixin import LocalizationMixin
from .state_interaction_mixin import StateInteractionMixin
from .style_theme_mixin import StyleThemeMixin
from .auto_size_mixin import AutoSizeMixin

class StyledWidgetMixin(
    AutoSizeMixin,
    LocalizationMixin,
    StateInteractionMixin,
    CanvasDrawMixin,
    StyleThemeMixin,
):
    """Unified style, theme, state, drawing, and localization mixin for all Styled* widgets."""
    pass
