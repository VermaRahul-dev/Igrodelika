from kivy.metrics import dp

DEFAULT_SPACING: dict[str, int] = {
    'xs': 4, 'sm': 8, 'md': 16, 'lg': 24, 'xl': 32, 'xxl': 48,
}

DEFAULT_TYPOGRAPHY: dict[str, int] = {
    'display_large': 57, 'display_medium': 45, 'display_small': 36,
    'headline_large': 32, 'headline_medium': 28, 'headline_small': 24,
    'title_large': 22, 'title_medium': 16, 'title_small': 14,
    'body_large': 16, 'body_medium': 14, 'body_small': 12,
    'label_large': 14, 'label_medium': 12, 'label_small': 11,
}

DEFAULT_ICON_SIZES: dict[str, int] = {
    'icon_xs': dp(16), 'icon_sm': dp(24), 'icon_md': dp(32),
    'icon_lg': dp(48), 'icon_xl': dp(64),
}

DEFAULT_CONTRAST: dict[str, float] = {
    'pressed': 0.12, 'hover': 0.08, 'focused': 0.12, 'selected': 0.08,
    'activated': 0.12, 'disabled_bg': 0.12, 'disabled_text': 0.38,
}