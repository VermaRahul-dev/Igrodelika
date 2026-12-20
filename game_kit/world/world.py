from __future__ import annotations

from abc import ABC, abstractmethod
from collections import defaultdict
from typing import Any, Callable

from .protocols import WorldCommand
from .registry import EntityRegistry
from .selection import SelectionManager
from .teams import TeamManager
from .collision_mixin import CollisionEvent, WorldCollisionMixin

def _deep_merge_spec(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge `override` on top of `base` without mutating inputs."""
    result: dict[str, Any] = dict(base)
    for key, val in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(val, dict):
            result[key] = _deep_merge_spec(result[key], val)
        else:
            result[key] = val
    return result


class World(WorldCollisionMixin, ABC):
    """Base headless simulation world decoupled from UI and rendering.

    Provides a dimension-agnostic lifecycle (``build`` -> ``clear`` ->
    ``_build_environment`` -> ``spawn``), command/event queues, team AI
    hooks, and entity management suitable for 2D tile worlds, continuous 2D
    arenas, and 3D worlds alike.
    """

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

        self._commands: list[WorldCommand] = []
        self._events: list[Any] = []
        self._listeners: dict[type, list[Callable[[Any], None]]] = defaultdict(list)

    # ------------------------------------------------------------------ #
    # Lifecycle: Build, Clear, Spawn
    # ------------------------------------------------------------------ #

    def build(self, manifest: dict[str, Any] | None = None, **overrides: Any) -> None:
        """Construct the world from a declarative manifest or default setup."""
        self.clear()
        raw = manifest.get('world', manifest) if isinstance(manifest, dict) else {}
        cfg: dict[str, Any] = dict(raw) if isinstance(raw, dict) else {}
        cfg.update(overrides)
        self.metadata = cfg

        self.object_types.clear()
        raw_single_type = cfg.get('object_type')
        if isinstance(raw_single_type, dict):
            t_name = str(raw_single_type.get('name') or raw_single_type.get('kind') or '').strip()
            if t_name:
                spec = dict(raw_single_type)
                spec.setdefault('kind', t_name)
                spec.pop('id', None)
                spec.pop('entity_id', None)
                self.object_types[t_name] = spec

        raw_multi_types = cfg.get('object_types')
        if isinstance(raw_multi_types, dict):
            for t_name, t_spec in raw_multi_types.items():
                if isinstance(t_spec, dict):
                    clean_name = str(t_name).strip()
                    spec = dict(t_spec)
                    spec.setdefault('kind', clean_name)
                    spec.pop('id', None)
                    spec.pop('entity_id', None)
                    self.object_types[clean_name] = spec

        self._build_environment(cfg)
        initial_objects = cfg.get('spawn') if 'spawn' in cfg else cfg.get('objects')
        self.spawn(initial_objects)


    def _build_environment(self, cfg: dict[str, Any]) -> None:
        """Build spatial structures (e.g. ``TileMap`` layers or 3D scene/navmesh)."""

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

    def get_object_type(self, type_name: str) -> dict[str, Any] | None:
        """Look up an entity prefab by name in local world types, then in AssetManager."""
        key = str(type_name).strip()
        if not key:
            return None
        if key in self.object_types:
            return self.object_types[key]

        try:
            from asset_kit.manager.asset_manager import AssetManager
            mgr = AssetManager.default()
            getter = getattr(mgr, 'get_object_type', None)
            if callable(getter):
                return getter(key)
            cached = mgr.cache.get('object_types', key)
            if cached is not None and isinstance(cached.value, dict):
                return cached.value
        except Exception:
            pass
        return None

    def resolve_entity_spec(self, spec: dict[str, Any]) -> dict[str, Any]:
        """Merge prefab template referenced by `spec['type']` with instance overrides."""
        type_key = str(spec.get('type') or '').strip()
        if not type_key:
            return dict(spec)
        base_spec = self.get_object_type(type_key)
        if isinstance(base_spec, dict):
            merged = _deep_merge_spec(base_spec, spec)
            merged.pop('type', None)
            return merged
        cleaned = dict(spec)
        cleaned.pop('type', None)
        return cleaned

    def spawn(self, objects_spec: list[dict[str, Any]] | None = None) -> None:
        """Populate entities from ``objects_spec`` or fall back to ``spawn_default()``."""
        if objects_spec:
            for idx, spec in enumerate(objects_spec):
                if not isinstance(spec, dict):
                    continue
                resolved = self.resolve_entity_spec(spec)
                entity = self._create_entity_from_spec(resolved, idx)
                if entity is not None:
                    self.add_entity(entity)
        else:
            self.spawn_default()

    def spawn_entity(self, type_name: str, **overrides: Any) -> Any:
        """Instantiate and register a single entity from a named prefab with overrides."""
        raw_spec: dict[str, Any] = {'type': type_name, **overrides}
        resolved = self.resolve_entity_spec(raw_spec)
        entity = self._create_entity_from_spec(resolved, len(self.entities))
        if entity is not None:
            self.add_entity(entity)
        return entity

    def _create_entity_from_spec(self, spec: dict[str, Any], index: int) -> Any:
        """Instantiate a single world entity from a manifest dictionary."""
        return None

    def spawn_default(self) -> None:
        """Populate default entities programmatically when ``objects`` is omitted."""

    # ------------------------------------------------------------------ #
    # Simulation Step
    # ------------------------------------------------------------------ #

    def update(self, dt: float) -> None:
        """Advance simulation by ``dt`` seconds when unpaused."""
        if self.paused or not (dt > 0.0):
            return
        scaled_dt = dt * self.time_scale
        self.time += scaled_dt

        if self._commands:
            cmds, self._commands = self._commands, []
            for cmd in cmds:
                self.handle_command(cmd)

        self.update_world(scaled_dt)
        self.resolve_collisions()
        self.prune_destroyed()
        self.flush_events()

        ai_commands = self.teams.collect_commands(scaled_dt, self)
        if ai_commands:
            self._commands.extend(ai_commands)

    @abstractmethod
    def update_world(self, dt: float) -> None:
        """Advance domain-specific world simulation by ``scaled_dt``."""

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
        """Subscribe ``handler`` to ``event_type`` (including subclasses via MRO)."""
        self._listeners[event_type].append(handler)
        return handler

    def off(self, event_type: type, handler: Callable[[Any], None]) -> None:
        """Unsubscribe ``handler`` from ``event_type`` if registered."""
        handlers = self._listeners.get(event_type)
        if handlers and handler in handlers:
            handlers.remove(handler)

    def emit_event(self, event: Any) -> None:
        """Queue an event for delivery during ``flush_events()``."""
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
        """Register ``entity`` in the world registry and emit ``EntitySpawnedEvent``."""
        from game_kit.world.protocols import EntitySpawnedEvent

        self.entities.add(entity)
        self.emit_event(EntitySpawnedEvent(entity_id=entity.entity_id))
        return entity

    def remove_entity(self, entity_id: str) -> None:
        """Remove ``entity_id`` from selection (if active) and entity registry."""
        from game_kit.world.protocols import EntityDespawnedEvent

        if self.selection is not None:
            self.selection.remove(entity_id)
        if self.entities.get(entity_id) is not None:
            self.entities.remove(entity_id)
            self.emit_event(EntityDespawnedEvent(entity_id=entity_id))
            
    def prune_destroyed(self) -> None:
        """Invoke ``on_destroy`` and remove all entities marked ``destroyed``."""
        to_remove = [e for e in self.entities if getattr(e, 'destroyed', False)]
        for entity in to_remove:
            hook = getattr(entity, 'on_destroy', None)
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
