from kivy.core.window import Window
from kivy.uix.scrollview import ScrollView

class _NoKeyScrollView(ScrollView):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        for attr in ('_on_key_down', 'on_key_down', '_on_keyboard_down'):
            cb = getattr(self, attr, None)
            if cb is not None:
                try:
                    Window.unbind(on_key_down=cb)
                except Exception:
                    pass