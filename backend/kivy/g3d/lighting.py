from __future__ import annotations

from typing import Any

from kivy.graphics.opengl import (
    GL_CURRENT_PROGRAM,
    glGetIntegerv,
    glGetUniformLocation,
    glUniform1f,
    glUniform1i,
    glUniform3f,
    glUniform4f,
)

class KivyLightingState:
    """Хранит состояние солнечного и точечного освещения и загружает uniforms в активный шейдер."""

    __slots__ = ('sun_dir', 'sun_color', 'ambient', 'light_count', 'lights_data')

    def __init__(self) -> None:
        self.sun_dir: tuple[float, float, float] = (0.4, 0.8, 0.5)
        self.sun_color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
        self.ambient: float = 0.65
        self.light_count: int = 0
        self.lights_data: list[tuple[float, float, float, float, float, float, float, float]] = []

    def update(
        self,
        *,
        sun_dir: tuple[float, float, float] = (0.4, 0.8, 0.5),
        sun_color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
        ambient: float = 0.65,
        lights: list[Any] | tuple[Any, ...] = (),
    ) -> None:
        self.sun_dir = (float(sun_dir[0]), float(sun_dir[1]), float(sun_dir[2]))
        self.sun_color = (
            float(sun_color[0]),
            float(sun_color[1]),
            float(sun_color[2]),
            float(sun_color[3]) if len(sun_color) >= 4 else 1.0,
        )
        self.ambient = float(ambient)

        parsed: list[tuple[float, float, float, float, float, float, float, float]] = []
        for light in lights:
            if not getattr(light, 'enabled', True):
                continue
            rgba = light.color_rgba
            parsed.append((
                float(light.x),
                float(light.y),
                float(light.z),
                rgba[0],
                rgba[1],
                rgba[2],
                rgba[3],
                float(light.radius),
            ))
            if len(parsed) >= 8:
                break

        self.light_count = len(parsed)
        self.lights_data = parsed

    def upload(self, *_args: Any) -> None:
        prog = glGetIntegerv(GL_CURRENT_PROGRAM)[0]
        if prog <= 0:
            return

        loc_sd = glGetUniformLocation(prog, b'u_sun_dir')
        if loc_sd >= 0:
            glUniform3f(loc_sd, self.sun_dir[0], self.sun_dir[1], self.sun_dir[2])

        loc_sc = glGetUniformLocation(prog, b'u_sun_color')
        if loc_sc >= 0:
            glUniform4f(loc_sc, self.sun_color[0], self.sun_color[1], self.sun_color[2], self.sun_color[3])

        loc_amb = glGetUniformLocation(prog, b'u_ambient')
        if loc_amb >= 0:
            glUniform1f(loc_amb, self.ambient)

        loc_cnt = glGetUniformLocation(prog, b'u_light_count')
        if loc_cnt >= 0:
            glUniform1i(loc_cnt, self.light_count)

        for idx, (lx, ly, lz, cr, cg, cb, ca, rad) in enumerate(self.lights_data):
            loc_p = glGetUniformLocation(prog, f'u_light_pos[{idx}]'.encode('ascii'))
            if loc_p >= 0:
                glUniform3f(loc_p, lx, ly, lz)

            loc_c = glGetUniformLocation(prog, f'u_light_color[{idx}]'.encode('ascii'))
            if loc_c >= 0:
                glUniform4f(loc_c, cr, cg, cb, ca)

            loc_r = glGetUniformLocation(prog, f'u_light_radius[{idx}]'.encode('ascii'))
            if loc_r >= 0:
                glUniform1f(loc_r, rad)
