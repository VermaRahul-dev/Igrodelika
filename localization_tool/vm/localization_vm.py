from kivy.event import EventDispatcher
from kivy.properties import ListProperty, StringProperty, BooleanProperty, NumericProperty, ObjectProperty
from vfs import *
from pathlib import Path


class LocalizationToolViewModel(EventDispatcher):
    