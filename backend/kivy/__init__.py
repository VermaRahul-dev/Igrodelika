# backend/kivy/__init__.py
from __future__ import annotations

import os
os.environ.setdefault('KIVY_AUDIO', 'sdl2')

from kivy.config import Config
Config.set('input', 'mouse', 'mouse,disable_multitouch')