# import os
# os.environ['KIVY_IMAGE'] = 'pil,sdl2'
from kivy.app import App

from draft.pseudo3dtext.widgets.pseudo3d_text_tool import Pseudo3dTextTool


class Pseudo3dTextApp(App):
    def build(self):
        return Pseudo3dTextTool()

if __name__ == "__main__":
    Pseudo3dTextApp().run()