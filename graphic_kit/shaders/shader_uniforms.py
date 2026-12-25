from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any, Iterator, Mapping

# Соответствие Python-полей и GLSL uniform-имён
_FIELD_TO_GLSL: dict[str, str] = {
    'time': 'u_time',
    'resolution': 'u_resolution',
    'sun_dir': 'u_sun_dir',
    'sun_color': 'u_sun_color',
    'ambient': 'u_ambient',
    'cloud_coverage': 'u_cloud_coverage',
    'wind_speed': 'u_wind_speed',
    'wind_strength': 'u_wind_strength',
    'dryness': 'u_dryness',
    'dry_color': 'u_dry_color',
    'procedural_blades': 'u_procedural_blades',
    'grass_blend_color': 'u_grass_blend_color',
    'fog_color': 'u_fog_color',
    'fog_density': 'u_fog_density',
}

_GLSL_TO_FIELD: dict[str, str] = {v: k for k, v in _FIELD_TO_GLSL.items()}

@dataclass(slots=True)
class ShaderUniforms:
    """
    Typed container for standard 2D/3D engine shader uniforms with an `extra` dictionary
    for custom user-defined parameters.

    Why use `ShaderUniforms` instead of a raw dict?
    -----------------------------------------------
    - Provides IDE autocompletion and type safety for built-in shaders (sky, foliage,
      terrain, water, post-process).
    - Omits unset (`None`) fields during serialization (`to_dict()`) so partial overrides
      on a `ModelPart` do not overwrite global scene uniforms like `u_time` or `u_sun_dir`.
    - Seamlessly accepts arbitrary custom uniforms via `extra` or `set('u_my_param', val)`.
    """

    # Общие / 2D + 3D системные параметры
    time: float | None = None
    resolution: tuple[float, float] | None = None

    # Освещение и небо (sky3d / lit3d)
    sun_dir: tuple[float, float, float] | None = None
    sun_color: tuple[float, float, float, float] | None = None
    ambient: float | None = None
    cloud_coverage: float | None = None

    # Ветер и растительность (foliage_wind)
    wind_speed: tuple[float, float] | None = None
    wind_strength: float | None = None
    dryness: float | None = None
    dry_color: tuple[float, float, float, float] | None = None
    procedural_blades: float | None = None

    # Ландшафт и атмосфера (lit3d / fog)
    grass_blend_color: tuple[float, float, float, float] | None = None
    fog_color: tuple[float, float, float, float] | None = None
    fog_density: float | None = None

    # Произвольные пользовательские uniforms (ключи вида 'u_custom_val')
    extra: dict[str, Any] = field(default_factory=dict)

    def set(self, name: str, value: Any) -> ShaderUniforms:
        """Set either a known typed field (by Python or 'u_*' name) or an entry in `extra`."""
        field_name = _GLSL_TO_FIELD.get(name, name)
        if field_name in _FIELD_TO_GLSL:
            setattr(self, field_name, value)
        else:
            gl_name = name if name.startswith('u_') else f'u_{name}'
            self.extra[gl_name] = value
        return self

    def update(self, other: ShaderUniforms | Mapping[str, Any] | None = None, **kwargs: Any) -> ShaderUniforms:
        """Merge values from another `ShaderUniforms`, a dict, or keyword arguments."""
        if isinstance(other, ShaderUniforms):
            for f in fields(self):
                if f.name == 'extra':
                    self.extra.update(other.extra)
                else:
                    val = getattr(other, f.name)
                    if val is not None:
                        setattr(self, f.name, val)
        elif isinstance(other, Mapping):
            for k, v in other.items():
                self.set(str(k), v)

        for k, v in kwargs.items():
            self.set(k, v)
        return self

    def to_dict(self) -> dict[str, Any]:
        """Serialize all non-None typed uniforms and `extra` into a flat `{gl_name: value}` dict."""
        out: dict[str, Any] = {}
        for py_name, gl_name in _FIELD_TO_GLSL.items():
            val = getattr(self, py_name)
            if val is not None:
                out[gl_name] = val
        if self.extra:
            out.update(self.extra)
        return out

    def copy(self) -> ShaderUniforms:
        """Return a shallow copy with cloned `extra` dictionary."""
        cloned = ShaderUniforms(extra=dict(self.extra))
        for py_name in _FIELD_TO_GLSL:
            setattr(cloned, py_name, getattr(self, py_name))
        return cloned

    # Совместимость с кодом, ожидающим dict/Mapping (items, keys, __iter__, __getitem__)
    def items(self):
        return self.to_dict().items()

    def keys(self):
        return self.to_dict().keys()

    def values(self):
        return self.to_dict().values()

    def __iter__(self) -> Iterator[str]:
        return iter(self.to_dict())

    def __len__(self) -> int:
        return len(self.to_dict())

    def __getitem__(self, key: str) -> Any:
        return self.to_dict()[key]

    def __bool__(self) -> bool:
        return any(getattr(self, k) is not None for k in _FIELD_TO_GLSL) or bool(self.extra)
