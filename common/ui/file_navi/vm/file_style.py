class FileStyle:
    def __init__(self, 
                 icon_source: str = "", 
                 text_color: list = None, 
                 is_bold: bool = False,
                 bg_normal: list = None,
                 bg_alternate: list = None,
                 bg_active: list = None,
                 bg_selected: list = None,
                 bg_selected_active: list = None):
        
        self.icon_source = icon_source
        self.text_color = text_color if (text_color and len(text_color) == 4) else [1, 1, 1, 1]  # Жесткая защита от []
        self.is_bold = is_bold
        
        self.bg_normal = bg_normal or [0.14, 0.14, 0.14, 1]
        self.bg_alternate = bg_alternate or [0.18, 0.18, 0.18, 1]
        self.bg_active = bg_active or [0.1, 0.4, 0.6, 1]
        self.bg_selected = bg_selected or [0.3, 0.3, 0.3, 1]
        self.bg_selected_active = bg_selected_active or [0.2, 0.5, 0.8, 1]