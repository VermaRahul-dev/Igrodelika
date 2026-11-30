class Pseudo3dText:
    def __init__(self):
        self.light_x = -3.0
        self.light_y = -3.0
        self.shadow_alpha = 0.4
        self.user_text = "Pseudo 3D text!"
        self.layers_count = 25  
        self.volume_depth = 0.6 
        self.letter_spacing = 0.0  
        self.font_size_val = 60.0  
        self.current_font = "Roboto" 
        self.text_color = [1.0, 1.0, 1.0, 1.0]    
        self.volume_color = [0.2, 0.2, 0.2, 1.0] 
        self.bg_color = [0.0, 0.0, 0.0, 0.0]     
        self.is_bold = True       # ДОБАВЛЕНО: Флаг жирности
        self.is_italic = False    # ДОБАВЛЕНО: Флаг наклона

    def to_dict(self):
        return {
            "light_x": self.light_x, "light_y": self.light_y, "shadow_alpha": self.shadow_alpha,
            "user_text": self.user_text, "layers_count": self.layers_count, "volume_depth": self.volume_depth,
            "letter_spacing": self.letter_spacing, "font_size_val": self.font_size_val,
            "current_font": self.current_font, "text_color": self.text_color, "volume_color": self.volume_color,
            "bg_color": self.bg_color, "is_bold": self.is_bold, "is_italic": self.is_italic
        }

    def from_dict(self, data):
        self.light_x = data.get("light_x", -3.0)
        self.light_y = data.get("light_y", -3.0)
        self.shadow_alpha = data.get("shadow_alpha", 0.4)
        self.user_text = data.get("user_text", "MVVM 3D")
        self.layers_count = data.get("layers_count", 25)
        self.volume_depth = data.get("volume_depth", 0.6)
        self.letter_spacing = data.get("letter_spacing", 0.0)
        self.font_size_val = data.get("font_size_val", 60.0)
        self.current_font = data.get("current_font", "Roboto")
        self.text_color = data.get("text_color", [1.0, 1.0, 1.0, 1.0])
        self.volume_color = data.get("volume_color", [0.2, 0.2, 0.2, 1.0])
        self.bg_color = data.get("bg_color", [0.0, 0.0, 0.0, 0.0])
        self.is_bold = data.get("is_bold", True)
        self.is_italic = data.get("is_italic", False)