"""Base stateless declarative builder for headless `World` instances."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from game_kit.world.world import World


def deep_merge_spec(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge `override` on top of `base` without mutating inputs."""
    result: dict[str, Any] = dict(base)
    for key, val in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(val, dict):
            result[key] = deep_merge_spec(result[key], val)
        else:
            result[key] = val
    return result


class WorldBuilder:
    """Stateless declarative builder populating any `World` from a manifest dictionary."""

    @classmethod
    def build(
        cls,
        world: World,
        manifest: dict[str, Any] | None = None,
        **overrides: Any,
    ) -> Any:
        """Clear `world`, populate environment and entities from `manifest`, and bind builder class."""
        world.clear()

        raw = manifest.get("world", manifest) if isinstance(manifest, dict) else {}
        cfg: dict[str, Any] = dict(raw) if isinstance(raw, dict) else {}
        cfg.update(overrides)
        world.metadata = cfg
        world._builder_cls = cls

        cls._register_object_types(world, cfg)
        cls.build_environment(world, cfg)

        initial_objects = cfg.get("spawn") if "spawn" in cfg else cfg.get("objects")
        cls.spawn(world, initial_objects)
        cls.post_build(world, cfg)
        return world


    @classmethod
    def _register_object_types(cls, world: World, cfg: dict[str, Any]) -> None:
        """Extract `object_type` and `object_types` definitions into `world.object_types`."""
        world.object_types.clear()

        raw_single_type = cfg.get("object_type")
        if isinstance(raw_single_type, dict):
            t_name = str(raw_single_type.get("name") or raw_single_type.get("kind") or "").strip()
            if t_name:
                spec = dict(raw_single_type)
                spec.setdefault("kind", t_name)
                spec.pop("id", None)
                spec.pop("entity_id", None)
                world.object_types[t_name] = spec

        raw_multi_types = cfg.get("object_types")
        if isinstance(raw_multi_types, dict):
            for t_name, t_spec in raw_multi_types.items():
                if isinstance(t_spec, dict):
                    clean_name = str(t_name).strip()
                    spec = dict(t_spec)
                    spec.setdefault("kind", clean_name)
                    spec.pop("id", None)
                    spec.pop("entity_id", None)
                    world.object_types[clean_name] = spec

    @classmethod
    def get_object_type(cls, world: World, type_name: str) -> dict[str, Any] | None:
        """Look up an entity prefab in `world.object_types`, falling back to `AssetManager`."""
        key = str(type_name).strip()
        if not key:
            return None
        if key in world.object_types:
            return world.object_types[key]

        try:
            from asset_kit.manager.asset_manager import AssetManager

            mgr = AssetManager.default()
            getter = getattr(mgr, "get_object_type", None)
            if callable(getter):
                return getter(key)
            cached = mgr.cache.get("object_types", key)
            if cached is not None and isinstance(cached.value, dict):
                return cached.value
        except Exception:
            pass
        return None

    @classmethod
    def resolve_entity_spec(cls, world: World, spec: dict[str, Any]) -> dict[str, Any]:
        """Merge prefab template referenced by `spec['type']` with instance overrides."""
        type_key = str(spec.get("type") or "").strip()
        if not type_key:
            return dict(spec)

        base_spec = cls.get_object_type(world, type_key)
        if isinstance(base_spec, dict):
            merged = deep_merge_spec(base_spec, spec)
            merged.pop("type", None)
            return merged

        cleaned = dict(spec)
        cleaned.pop("type", None)
        return cleaned

    @classmethod
    def spawn(cls, world: World, objects_spec: list[dict[str, Any]] | None = None) -> None:
        """Populate `world` entities from `objects_spec` or fall back to `world.spawn_default()`."""
        if objects_spec:
            for idx, spec in enumerate(objects_spec):
                if not isinstance(spec, dict):
                    continue
                resolved = cls.resolve_entity_spec(world, spec)
                entity = cls.create_entity(world, resolved, idx)
                if entity is not None:
                    world.add_entity(entity)
        else:
            world.spawn_default()

    @classmethod
    def spawn_entity(cls, world: World, type_name: str, **overrides: Any) -> Any:
        """Instantiate and register a single entity in `world` from a named prefab."""
        raw_spec: dict[str, Any] = {"type": type_name, **overrides}
        resolved = cls.resolve_entity_spec(world, raw_spec)
        entity = cls.create_entity(world, resolved, len(world.entities))
        if entity is not None:
            world.add_entity(entity)
        return entity

    # ------------------------------------------------------------------ #
    #  Hooks for dimension-specific builders (TileWorldBuilder / World3DBuilder)
    # ------------------------------------------------------------------ #

    @classmethod
    def build_environment(cls, world: World, cfg: dict[str, Any]) -> None:
        """Build spatial structures (e.g. `TileMap` layers or 3D scene/colliders)."""

    @classmethod
    def create_entity(cls, world: World, spec: dict[str, Any], index: int = 0) -> Any:
        """Instantiate a single world entity from a resolved manifest dictionary."""
        return None

    @classmethod
    def post_build(cls, world: World, cfg: dict[str, Any]) -> None:
        """Optional hook invoked after environment setup and initial entity spawn."""



    @classmethod
    def spawn(cls, world: World, objects_spec: list[dict[str, Any]] | None = None) -> None:
        """Populate `world` entities from `objects_spec` or fall back to `world.spawn_default()`."""
        if objects_spec:
            for idx, spec in enumerate(objects_spec):
                if not isinstance(spec, dict):
                    continue
                resolved = cls.resolve_entity_spec(world, spec)
                entity = cls.create_entity(world, resolved, idx)
                if entity is not None:
                    world.add_entity(entity)
        else:
            world.spawn_default()
        world.on_spawned()