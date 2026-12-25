"""2D world environment component: gravity, wind, ambient lighting, 2D point lights, parallax layers, and optional TileMap."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from graphic_kit.g2d.renderers.scene2d_renderer import ParallaxLayer2D


@dataclass(slots=True)
class PointLight2D:
    """2D point light descriptor for lit 2D shaders (torches, explosions, muzzle flashes)."""

    light_id: str
    x: float
    y: float
    radius: float = 200.0
    color: tuple[float, float, float, float] = (1.0, 0.85, 0.55, 1.0)
    intensity: float = 1.0
    enabled: bool = True


@dataclass(slots=True)
class Environment2D:
    """Composable environment & atmosphere controller attached to `World2D`."""

    mode: str = "platformer"  # 'platformer' | 'beatemup' | 'shooter' | 'fighter' | 'topdown'
    gravity: tuple[float, float] = (0.0, -980.0)
    wind: tuple[float, float] = (0.0, 0.0)
    ground_y: float | None = None
    floor_bounds: tuple[float, float] | None = None  # (min_y, max_y) для 2.5D-улицы (Golden Axe)
    lane_tolerance: float | None = None

    ambient_color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
    lights: list[PointLight2D] = field(default_factory=list)
    parallax_layers: list[ParallaxLayer2D] = field(default_factory=list)
    tile_map: Any = None

    def clear(self) -> None:
        self.lights.clear()
        self.parallax_layers.clear()
        self.tile_map = None

    def add_parallax_layer(self, layer: ParallaxLayer2D) -> ParallaxLayer2D:
        self.parallax_layers.append(layer)
        return layer

    def add_light(self, light: PointLight2D) -> PointLight2D:
        self.lights.append(light)
        return light

    def apply_forces(self, entities: Any, dt: float) -> None:
        """Apply environment gravity and wind to dynamic 2D rigid bodies."""
        gx, gy = self.gravity
        wx, wy = self.wind
        if gx == 0.0 and gy == 0.0 and wx == 0.0 and wy == 0.0:
            return

        # В режимах beatemup / topdown / shooter глобальная гравитация Y не тянет объекты вниз по экрану
        use_gravity = self.mode == "platformer"
        for ent in entities:
            if getattr(ent, "destroyed", False):
                continue
            rb = getattr(ent, "rigid_body", None)
            if rb is None or getattr(ent, "props", {}).get("ignore_gravity", False):
                continue
            g_scale = float(getattr(ent, "props", {}).get("gravity_scale", 1.0))
            if use_gravity:
                rb.speed_x += gx * g_scale * dt
                rb.speed_y += gy * g_scale * dt
            if wx != 0.0 or wy != 0.0:
                inv_m = (1.0 / rb.mass) if rb.mass > 0.0 else 0.0
                rb.speed_x += wx * inv_m * dt
                rb.speed_y += wy * inv_m * dt
