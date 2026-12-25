# backend/kivy/__init__.py
from __future__ import annotations
import os

# 1. Настраиваем ВСЕ бэкенды Kivy в одном месте ДО любого импорта kivy
os.environ.setdefault("KIVY_AUDIO", "sdl2")
if os.name == "nt":
    os.environ.setdefault("KIVY_GL_BACKEND", "sdl2")

# 2. Конфигурация Kivy — строго до импорта подмодулей (Window, Input и др.)
from kivy.config import Config
Config.set('input', 'mouse', 'mouse,disable_multitouch')

# 3. Импорт фабрики движка
from .kivy_impl import get_kivy_engine

__all__ = ['get_kivy_engine']
