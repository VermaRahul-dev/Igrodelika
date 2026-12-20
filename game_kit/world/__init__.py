"""Auto-generated package exports for `world`."""

from .collision_mixin import (
    CollisionEvent,
    WorldCollisionMixin,
)
from .hazards import *
from . import hazards as _hazards
from .protocols import *
from . import protocols as _protocols
from .registry import EntityRegistry
from .selection import SelectionManager
from .teams import (
    Relation,
    TeamConfig,
    TeamController,
    TeamManager,
)
from .world import World

__all__ = [
    "CollisionEvent",
    "WorldCollisionMixin",
    *_hazards.__all__,
    *_protocols.__all__,
    "EntityRegistry",
    "SelectionManager",
    "Relation",
    "TeamConfig",
    "TeamController",
    "TeamManager",
    "World",
]
