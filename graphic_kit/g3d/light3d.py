from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class PointLight3D:
    """Точечный источник света для 3D-сцены (фонарь, факел, лампа, костёр)."""

    x: float = 0.0
    y: float = 2.0
    z: float = 0.0
    color: tuple[float, float, float] = (1.0, 0.92, 0.78)
    intensity: float = 1.0
    radius: float = 8.0
    enabled: bool = True
    light_id: str | None = None

    @property
    def position(self) -> tuple[float, float, float]:
        return (self.x, self.y, self.z)

    @position.setter
    def position(self, value: tuple[float, float, float]) -> None:
        self.x = float(value[0])
        self.y = float(value[1])
        self.z = float(value[2])

    @property
    def color_rgba(self) -> tuple[float, float, float, float]:
        """Цвет с интенсивностью в альфа-канале для быстрой передачи в шейдер (vec4)."""
        return (
            float(self.color[0]),
            float(self.color[1]),
            float(self.color[2]),
            float(self.intensity) if self.enabled else 0.0,
        )

    @classmethod
    def from_spec(cls, spec: dict[str, Any]) -> PointLight3D:
        """Создать точечный источник света из записи манифеста `.world`."""
        raw_pos = spec.get('position') or spec.get('pos') or (0.0, 2.0, 0.0)
        raw_col = spec.get('color') or (1.0, 0.92, 0.78)
        return cls(
            x=float(raw_pos[0]) if len(raw_pos) >= 1 else 0.0,
            y=float(raw_pos[1]) if len(raw_pos) >= 2 else 2.0,
            z=float(raw_pos[2]) if len(raw_pos) >= 3 else 0.0,
            color=(
                float(raw_col[0]) if len(raw_col) >= 1 else 1.0,
                float(raw_col[1]) if len(raw_col) >= 2 else 0.92,
                float(raw_col[2]) if len(raw_col) >= 3 else 0.78,
            ),
            intensity=float(spec.get('intensity', 1.0)),
            radius=float(spec.get('radius', 8.0)),
            enabled=bool(spec.get('enabled', True)),
            light_id=str(spec['id']) if 'id' in spec else None,
        )
