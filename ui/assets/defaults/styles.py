# ui/defaults/styles.py
"""Built-in style rules (M3 types + state-specific overrides).

Values may be:
    - palette roles          ('primary', 'on_surface', ...) -> rgba from Theme.palette
    - spacing tokens         ('xs', 'sm', 'md', ...)         -> int from Theme.spacing
    - typography tokens      ('body_large', 'title_medium')  -> int from Theme.typography
    - icon-size tokens       ('icon_sm', 'icon_md', ...)     -> int from Theme.icons
    - dotted image refs      ('background_images.button.normal') -> path from Theme
    - literals               (numbers, bools, lists/tuples, '#rrggbb')

'extends' is resolved lazily by Style.resolve(); parent-child order in a
file does not matter.
"""
from __future__ import annotations

from typing import Any

BUILTIN_STYLES: dict[str, dict[str, Any]] = {
    # --- buttons (M3) ---
    'button': {
        'background_color': 'primary',
        'color': 'on_primary',
        'font_size': 'label_large',
        'bold': False,
        'padding': ['md', 'sm', 'md', 'sm'],
        'spacing': 'sm',
        'border_radius': ['sm', 'sm', 'sm', 'sm'],
        'border_width': [0, 0, 0, 0],
        'elevation': 0,
    },
    'tonal-button': {
        'extends': 'button',
        'background_color': 'secondary_container',
        'color': 'on_secondary_container',
    },
    'outlined-button': {
        'extends': 'button',
        'background_color': (0.0, 0.0, 0.0, 0.0),
        'color': 'primary',
        'border_width': [1, 1, 1, 1],
        'border_color': 'outline',
    },
    'text-button': {
        'extends': 'button',
        'background_color': (0.0, 0.0, 0.0, 0.0),
        'color': 'primary',
    },
    'elevated-button': {
        'extends': 'button',
        'background_color': 'surface',
        'color': 'primary',
        'elevation': 1,
    },
    'round-button': {
        'extends': 'button',
        'border_radius': [100, 100, 100, 100],
        'icon_size': 'icon_md',
        'padding': ['sm', 'sm', 'sm', 'sm'],
        'icon_gravity': 'center',
    },
    'icon-button': {
        'extends': 'button',
        'background_color': (0.0, 0.0, 0.0, 0.0),
        'disabled_bg_color': (0.0, 0.0, 0.0, 0.0),
        'color': 'on_surface_variant',
        'font_size': 'label_medium',
        'icon_size': 'icon_md',
        'padding': ['sm', 'sm', 'sm', 'sm'],
        'border_radius': ['lg', 'lg', 'lg', 'lg'],
        'spacing': 0,
    },

    # --- text ---
    'label': {
        'color': 'on_surface',
        'font_size': 'body_large',
        'bold': False,
    },
    'title': {
        'color': 'on_surface',
        'font_size': 'title_large',
        'bold': True,
    },
    'body': {'extends': 'label', 'font_size': 'body_large'},
    'body-large':   {'extends': 'label', 'font_size': 'body_large'},
    'body-medium':  {'extends': 'label', 'font_size': 'body_medium'},
    'body-small':   {'extends': 'label', 'font_size': 'body_small'},
    'label-large':  {'extends': 'label', 'font_size': 'label_large'},
    'label-medium': {'extends': 'label', 'font_size': 'label_medium'},
    'label-small':  {'extends': 'label', 'font_size': 'label_small'},
    'title-large':  {'extends': 'title', 'font_size': 'title_large'},
    'title-medium': {'extends': 'title', 'font_size': 'title_medium'},
    'title-small':  {'extends': 'title', 'font_size': 'title_small'},

    # --- input ---
    'text-input': {
        'background_color': 'surface_variant',
        'color': 'on_surface',
        # 'background_color': 'secondary_container',
        # 'color': 'on_secondary_container',
        'font_size': 'body_large',
        'bold': False,
        'padding': ['md', 'sm', 'md', 'sm'],
        'border_radius': ['sm', 'sm', 'sm', 'sm'],
        'border_width': [1, 1, 1, 1],
        'border_color': 'outline',
        'focused_border_color': 'primary',
        'line_color_normal': 'outline',
        'line_color_focus': 'primary',
    },

    # --- containers ---
    'panel': {
        'background_color': 'surface',
        'border_radius': ['md', 'md', 'md', 'md'],
        'padding': ['md', 'md', 'md', 'md'],
    },
    'panel-active': {
        'extends': 'panel',
        'border_color': 'active_border',
        'border_width': [2, 2, 2, 2],
    },
    'container': {
        'background_color': 'primary_container',
        #'border_radius': ['lg', 'lg', 'lg', 'lg'],
        'padding': ['lg', 'lg', 'lg', 'lg'],
    },
    'container-title': {
        'color': 'on_primary_container',
        'font_size': 'title_large',
        'bold': True,
    },
    'toolbar': {
        'background_color': 'surface_container',
        'border_color': 'outline_variant',
        'border_width': [0, 0, 0, 1],
        'padding': ['sm', 'sm', 'sm', 'sm'],
        'spacing': 'sm',
        'elevation': 1,
    },

    # --- feed / cards ---
    'card': {
        'background_color': 'surface',
        'border_color': 'outline_variant',
        'border_width': [1, 1, 1, 1],
        'border_radius': ['md', 'md', 'md', 'md'],
        'padding': ['md', 'md', 'md', 'md'],
        'elevation': 1,
    },
    'card-title': {'color': 'on_surface', 'font_size': 'title_medium', 'bold': True},
    'card-body':  {'color': 'on_surface_variant', 'font_size': 'body_medium', 'bold': False},
    'surface-card': {
        'extends': 'card',
        'background_color': 'surface_container_low',
    },


    # --- list & recycle-view ---
    'list': {
        'background_color': 'surface_container_low',
        'border_color': 'outline_variant',
        'border_width': [0, 0, 0, 0],
        'border_radius': ['md', 'md', 'md', 'md'],
        'padding': ['xs', 'xs', 'xs', 'xs'],
    },
    'recycle-view': {'extends': 'list', 'padding': ['xs', 'xs', 'xs', 'xs']},
     'list-item': {
            'background_color': 'surface',
            'color': 'on_surface',
            'selected_color': 'secondary_container',
            'content_selected_color': 'on_secondary_container',
            'font_size': 'body_medium',
            'icon_size': 'icon_lg',
            'bold': False,
            'padding': ['md', 'sm', 'md', 'sm'],
            'spacing': 'sm',
            'border_color': 'outline_variant',
            'border_width': [0,0,0,0],
            'border_radius': ['xs', 'xs', 'xs', 'xs'],
        },
    'list-section': {
        'background_color': 'surface_container',
        'color': 'primary',
        'font_size': 'label_medium',
        'icon_size': 'icon_sm',
        'bold': True,
        'padding': ['md', 'xs', 'md', 'xs'],
        'border_radius': ['xs', 'xs', 'xs', 'xs'],
    },
    'list-item-primary': {
        'extends': 'list-item',
        'background_color': 'primary',
        'color': 'on_primary',
        'border_radius': ['sm', 'sm', 'sm', 'sm'],
    },
    'list-item-secondary': {
        'extends': 'list-item',
        'background_color': 'secondary_container',
        'color': 'on_secondary_container',
        'border_radius': ['sm', 'sm', 'sm', 'sm'],
    },
    'list-section-primary': {
        'extends': 'list-section',
        'background_color': 'primary_container',
        'color': 'on_primary_container',
    },
    'list-panel': {
        'background_color': 'surface',
        'border_color': 'outline',
        'border_width': [1, 1, 1, 1],
        'border_radius': ['sm', 'sm', 'sm', 'sm'],
        'padding': ['sm', 'sm', 'sm', 'sm'],
    },
    'list-panel-active': {
        'extends': 'list-panel',
        'border_color': 'active_border',
        'border_width': [2, 2, 2, 2],
    },

    # --- misc ---
    'divider': {'background_color': 'outline_variant'},
    'error-text': {'color': 'error', 'font_size': 'label_medium', 'bold': False},

    # --- menu ---
    'menu': {
        'background_color': 'surface',
        'border_color': 'outline_variant',
        'border_width': [1, 1, 1, 1],
        'border_radius': ['sm', 'sm', 'sm', 'sm'],
        'padding': ['xs', 'xs', 'xs', 'xs'],
        'elevation': 0,
    },
    'menu-item': {
        'background_color': (0.0, 0.0, 0.0, 0.0),
        'color': 'on_surface',
        'selected_color': 'secondary_container',
        'content_selected_color': 'on_secondary_container',
        'font_size': 'body_medium',
        'bold': False,
        'padding': ['md', 'xs', 'md', 'xs'],
        'spacing': 'sm',
        'border_radius': ['xs', 'xs', 'xs', 'xs'],
    },
    'menu-item-danger': {'extends': 'menu-item', 'color': 'error'},
    'menu-section': {
        'color': 'on_surface_variant',
        'font_size': 'label_medium',
        'bold': True,
        'padding': ['md', 'sm', 'md', 'xs'],
    },
    'menubar': {
        'background_color': 'surface',
        'padding': ['xs', 'xs', 'xs', 'xs'],
        'spacing': 'xs',
        'elevation': 0,
    },
    'menubar-item': {
        'extends': 'button',
        'background_color': (0, 0, 0, 0),
        'color': 'on_surface',
        'font_size': 'body_medium',
        'bold': False,
        'padding': ['sm', 'xs', 'sm', 'xs'],
        'border_radius': ['xs', 'xs', 'xs', 'xs'],
    },

     # --- tabs ---
    'tab-item': {
        'extends': 'text-button',
        'color': 'on_surface_variant',
        'font_size': 'label_large',
        'icon_size': 'icon_md',
        'spacing': 'xs',
        'padding': ['md', 'xs', 'md', 'xs'],
        'border_radius': [0, 0, 0, 0],
        'border_width': [0, 0, 0, 3],
        'border_color': (0.0, 0.0, 0.0, 0.0),
        'activated_color': (0.0, 0.0, 0.0, 0.0),
        'activated_border_color': 'primary',
        'content_activated_color': 'primary',
    },
     'tab-item-underline-top': {
        'extends': 'tab-item',
        'border_width': [0, 3, 0, 0],
    },
    'tab-item-pill': {
        'extends': 'tab-item',
        'border_radius': ['lg', 'lg', 'lg', 'lg'],
        'border_width': [0, 0, 0, 0],
        'activated_color': 'secondary_container',
        'content_activated_color': 'on_secondary_container',
    },
    'tab-item-ide': {
        'extends': 'tab-item',
        'border_radius': [0, 0, 0, 0],
        'border_width': [0, 3, 0, 0],
        'activated_color': 'surface_variant',
        'activated_border_color': 'primary',
        'content_activated_color': 'on_surface',
    },


    'dropdown': {
        'background_color': 'surface_container_highest',
        'color': 'on_surface',
        'hint_color': 'on_surface_variant',
        'border_color': 'outline_variant',
        'border_width': 1,
        'border_radius': 8,
    },
    'outlined-dropdown': {
        'background_color': (0, 0, 0, 0),
        'color': 'on_surface',
        'hint_color': 'on_surface_variant',
        'border_color': 'outline',
        'border_width': 1,
        'border_radius': 8,
    },
    'filled-dropdown': {
        'background_color': 'surface_container_highest',
        'color': 'on_surface',
        'hint_color': 'on_surface_variant',
        'border_color': (0, 0, 0, 0),
        'border_width': 0,
        'border_radius': 8,
    },

    # --- switch ---
    'switch': {
        'background_color': (0.0, 0.0, 0.0, 0.0),
        'hover_color': (0.0, 0.0, 0.0, 0.0),
        'pressed_color': (0.0, 0.0, 0.0, 0.0),
        'focused_color': (0.0, 0.0, 0.0, 0.0),
        'color': 'on_surface',
        'font_size': 'body_large',
        'spacing': 'md',
        'padding': ['xs', 'xs', 'sm', 'xs'],
    },
    'switch-compact': {
        'extends': 'switch',
        'track_width': 40,
        'track_height': 24,
        'font_size': 'body_medium',
        'spacing': 'sm',
        'padding':[0,0,0,0],
    },
        'property-row': {
        'background_color': (0.0, 0.0, 0.0, 0.0),
        'border_color': 'outline_variant',
        'border_width': [0, 0, 0, 1],
        'padding': ['md', 'xs', 'md', 'xs'],
        'spacing': 0,
    },

        # --- combo box (editable, with filter) ---
    'combobox': {
        'background_color': 'surface_variant',
        'color': 'on_surface',
        'hint_color': 'on_surface_variant',
        'border_color': 'outline_variant',
        'border_width': 1,
        'border_radius': 8,
        'padding': ['md', 'xs', 'sm', 'xs'],   # L, T, R, B — под иконки
        'spacing': 'sm',
    },
    'combobox-outlined': {
        'extends': 'combobox',
        'background_color': (0, 0, 0, 0),
        'border_color': 'outline',
    },
    'combobox-filled': {
        'extends': 'combobox',
        'background_color': 'surface_variant',
        'border_color': (0, 0, 0, 0),
        'border_width': 0,
    },

}