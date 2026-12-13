# backend/kivy/__init__.py
from __future__ import annotations

from .kivy_impl import get_kivy_engine

from kivy.config import Config
Config.set('input', 'mouse', 'mouse,disable_multitouch')

__ALL__ = ['get_kivy_engine']