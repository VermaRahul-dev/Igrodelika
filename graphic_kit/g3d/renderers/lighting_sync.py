from __future__ import annotations

from typing import Any

from ..graphic3d import Graphic3D


class SceneLightingSync:
    """Synchronizes global sky/sun/moon lighting and nearby point lights with Graphic3D."""

    @staticmethod
    def sync(g3d: Graphic3D, world: Any) -> None:
        if world is None or not hasattr(g3d, 'set_lighting'):
            return

        sky = next(
            (e for e in world.entities if not e.destroyed and hasattr(e, 'cycle')),
            None,
        )
        if sky is not None and getattr(sky, 'cycle', None) is not None:
            cycle = sky.cycle
            s_dir = tuple(float(v) for v in cycle.sun_dir)
            s_col = tuple(float(v) for v in cycle.sun_color)
            m_dir = tuple(float(v) for v in getattr(cycle, 'moon_dir', (-s_dir[0], -s_dir[1], -s_dir[2])))
            m_col = tuple(float(v) for v in getattr(cycle, 'moon_color', (0.78, 0.86, 1.0, 1.0)))

            # Плавное переключение направленного света между Солнцем (день) и Луной (ночь)
            if s_dir[1] >= -0.05:
                active_dir = s_dir
                active_col = s_col
            else:
                active_dir = m_dir
                moon_strength = 0.45 * abs(float(getattr(cycle, 'moon_phase', 0.5)))
                active_col = (
                    m_col[0] * moon_strength,
                    m_col[1] * moon_strength,
                    m_col[2] * moon_strength,
                    1.0,
                )

            # Ослабление прямого света при плотной облачности
            cloud_shade = (
                1.0
                - float(getattr(cycle, 'cloud_coverage', 0.0))
                * float(getattr(cycle, 'cloud_density', 0.0))
                * 0.7
            )
            sun_dir = active_dir
            sun_col = (
                active_col[0] * cloud_shade,
                active_col[1] * cloud_shade,
                active_col[2] * cloud_shade,
                active_col[3] if len(active_col) >= 4 else 1.0,
            )
            ambient = float(getattr(cycle, 'ambient', 0.55)) * (0.65 + 0.35 * cloud_shade)
        else:
            sun_dir = (0.4, 0.8, 0.5)
            sun_col = (1.0, 1.0, 1.0, 1.0)
            ambient = 0.55

        lights = getattr(world, 'lights', None) or ()
        g3d.set_lighting(
            sun_dir=sun_dir,
            sun_color=sun_col,
            ambient=ambient,
            lights=lights,
        )
