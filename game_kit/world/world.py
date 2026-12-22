from __future__ import annotations

from abc import ABC, abstractmethod
from collections import defaultdict
from typing import Any, Callable

from .collision_mixin import WorldCollisionMixin
from .collision_resolver import BaseCollisionResolver, NullCollisionResolver
from .protocols import WorldCommand
from .registry import EntityRegistry
from .selection import SelectionManager
from .teams import TeamManager


class World(WorldCollisionMixin, ABC):
    """Base headless simulation world decoupled from UI, rendering, and manifest parsing."""

    def __init__(
        self,
        team_count: int = 2,
        *,
        selection_enabled: bool = True,
        time_scale: float = 1.0,
        paused: bool = False,
    ) -> None:
        self.time: float = 0.0
        self.time_scale: float = float(time_scale)
        self.paused: bool = bool(paused)

        self.teams = TeamManager(team_count=team_count)
        self.selection_enabled: bool = bool(selection_enabled)
        self.selection: SelectionManager | None = (
            SelectionManager() if self.selection_enabled else None
        )
        self.entities = EntityRegistry()
        self.metadata: dict[str, Any] = {}
        self.object_types: dict[str, dict[str, Any]] = {}
        self._builder_cls: Any = None

        self.collision_resolver: BaseCollisionResolver = self._create_collision_resolver()

        self._commands: list[WorldCommand] = []
        self._events: list[Any] = []
        self._listeners: dict[type, list[Callable[[Any], None]]] = defaultdict(list)

    def _create_collision_resolver(self) -> BaseCollisionResolver:
        """Factory hook allowing subclasses (`World2D`, `TileWorld`, `World3D`) to install a custom resolver."""
        return NullCollisionResolver(self)

    # ------------------------------------------------------------------ #
    # Lifecycle & Runtime Spawning
    # ------------------------------------------------------------------ #

    def clear(
        self,
        *,
        entities: bool = True,
        queues: bool = True,
        reset_time: bool = True,
    ) -> None:
        """Reset world state completely or selectively."""
        if reset_time:
            self.time = 0.0
        if queues:
            self._commands.clear()
            self._events.clear()
        if entities:
            self.clear_entities()
            self.collision_resolver.clear()

    def spawn_entity(self, type_name: str, **overrides: Any) -> Any:
        """Instantiate and register a single entity from a named prefab via the bound builder."""
        from game_kit.world.world_builder import WorldBuilder

        builder_cls = self._builder_cls or WorldBuilder
        return builder_cls.spawn_entity(self, type_name, **overrides)

    def respawn(self, objects_spec: list[dict[str, Any]] | None = None) -> None:
        """Repopulate entities from `objects_spec` (or `self.metadata`) via the bound builder."""
        from game_kit.world.world_builder import WorldBuilder

        builder_cls = self._builder_cls or WorldBuilder
        spec = objects_spec if objects_spec is not None else (
            self.metadata.get("spawn") if "spawn" in self.metadata else self.metadata.get("objects")
        )
        builder_cls.spawn(self, spec)

    def spawn_default(self) -> None:
        """Populate default entities programmatically when `objects` is omitted."""

    def on_spawned(self) -> None:
        """Optional lifecycle hook invoked right after initial entities are spawned."""

    # ------------------------------------------------------------------ #
    # Simulation Step
    # ------------------------------------------------------------------ #

    def update(self, dt: float) -> None:
        """Advance simulation by `dt` seconds when unpaused."""
        if self.paused or not (dt > 0.0):
            return
        scaled_dt = dt * self.time_scale
        self.time += scaled_dt

        if self._commands:
            cmds, self._commands = self._commands, []
            for cmd in cmds:
                self.handle_command(cmd)

        self.update_world(scaled_dt)
        self.collision_resolver.resolve()
        self.prune_destroyed()
        self.flush_events()

        ai_commands = self.teams.collect_commands(scaled_dt, self)
        if ai_commands:
            self._commands.extend(ai_commands)

    @abstractmethod
    def update_world(self, dt: float) -> None:
        """Advance domain-specific world simulation by `scaled_dt`."""

    # ------------------------------------------------------------------ #
    # Commands
    # ------------------------------------------------------------------ #

    def handle_command(self, command: WorldCommand) -> None:
        """Execute a single queued command (override in concrete worlds)."""

    def send_command(self, command: WorldCommand) -> None:
        """Enqueue a command to be executed on the next simulation tick."""
        self._commands.append(command)

    # ------------------------------------------------------------------ #
    # Events
    # ------------------------------------------------------------------ #

    def on(self, event_type: type, handler: Callable[[Any], None]) -> Callable[[Any], None]:
        """Subscribe `handler` to `event_type` (including subclasses via MRO)."""
        self._listeners[event_type].append(handler)
        return handler

    def off(self, event_type: type, handler: Callable[[Any], None]) -> None:
        """Unsubscribe `handler` from `event_type` if registered."""
        handlers = self._listeners.get(event_type)
        if handlers and handler in handlers:
            handlers.remove(handler)

    def emit_event(self, event: Any) -> None:
        """Queue an event for delivery during `flush_events()`."""
        self._events.append(event)

    def drain_events(self) -> list[Any]:
        """Return and clear all queued events."""
        events, self._events = self._events, []
        return events

    def flush_events(self) -> None:
        """Dispatch all queued events immediately to listeners and team AI."""
        for ev in self.drain_events():
            for cls in type(ev).__mro__:
                for handler in self._listeners.get(cls, ()):
                    handler(ev)
            self.teams.dispatch_event(ev, self)

    # ------------------------------------------------------------------ #
    # Entities
    # ------------------------------------------------------------------ #

    def add_entity(self, entity: Any) -> Any:
        """Register `entity` in the world registry and emit `EntitySpawnedEvent`."""
        from game_kit.world.protocols import EntitySpawnedEvent

        self.entities.add(entity)
        self.emit_event(EntitySpawnedEvent(entity_id=entity.entity_id))
        return entity

    def remove_entity(self, entity_id: str) -> None:
        """Remove `entity_id` from selection (if active) and entity registry."""
        from game_kit.world.protocols import EntityDespawnedEvent

        if self.selection is not None:
            self.selection.remove(entity_id)
        if self.entities.get(entity_id) is not None:
            self.entities.remove(entity_id)
            self.emit_event(EntityDespawnedEvent(entity_id=entity_id))

    def prune_destroyed(self) -> None:
        """Invoke `on_destroy` and remove all entities marked `destroyed`."""
        to_remove = [e for e in self.entities if getattr(e, "destroyed", False)]
        for entity in to_remove:
            hook = getattr(entity, "on_destroy", None)
            if callable(hook):
                hook(self)
            self.remove_entity(entity.entity_id)

    def clear_entities(self) -> None:
        """Clear selection and remove all registered entities."""
        if self.selection is not None:
            self.selection.clear()
        self.entities.clear()


__all__ = [
    "World",
]
