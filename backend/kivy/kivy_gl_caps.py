# backend/kivy/kivy_gl_caps.py
from __future__ import annotations

import ctypes
import re
import sys
from typing import Any, Callable

from di.engine import Engine
from graphic_kit.gl_capabilities import GLCapabilities


def get_gl_instancing_funcs() -> tuple[Callable[..., Any] | None, Callable[..., Any] | None]:
    """
    Пытается получить glDrawElementsInstanced и glVertexAttribDivisor
    сначала из kivy.graphics.opengl, а затем напрямую из системной библиотеки OpenGL через ctypes.
    """
    import kivy.graphics.opengl as kgl

    draw_instanced = getattr(kgl, "glDrawElementsInstanced", None)
    attrib_divisor = getattr(kgl, "glVertexAttribDivisor", None)
    if draw_instanced and attrib_divisor:
        return draw_instanced, attrib_divisor

    platform = sys.platform
    try:
        if platform == "win32":
            opengl32 = ctypes.windll.opengl32
            wglGetProcAddress = opengl32.wglGetProcAddress
            wglGetProcAddress.restype = ctypes.c_void_p
            wglGetProcAddress.argtypes = [ctypes.c_char_p]

            p_draw = wglGetProcAddress(b"glDrawElementsInstanced")
            p_div = wglGetProcAddress(b"glVertexAttribDivisor")
            if p_draw and p_div:
                DRAW_TYPE = ctypes.WINFUNCTYPE(
                    None, ctypes.c_uint, ctypes.c_int, ctypes.c_uint, ctypes.c_void_p, ctypes.c_int
                )
                DIV_TYPE = ctypes.WINFUNCTYPE(None, ctypes.c_uint, ctypes.c_uint)
                return DRAW_TYPE(p_draw), DIV_TYPE(p_div)
        else:
            posix_libs = {
                "darwin": "/System/Library/Frameworks/OpenGL.framework/OpenGL",
                "linux": "libGL.so.1",
                "linux2": "libGL.so.1",
            }
            lib_name = posix_libs.get(platform)
            if lib_name:
                libgl = ctypes.CDLL(lib_name)
                draw_fn = getattr(libgl, "glDrawElementsInstanced", None)
                div_fn = getattr(libgl, "glVertexAttribDivisor", None)
                if draw_fn and div_fn:
                    draw_fn.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_uint, ctypes.c_void_p, ctypes.c_int]
                    div_fn.argtypes = [ctypes.c_uint, ctypes.c_uint]
                    return draw_fn, div_fn
    except Exception:
        pass

    return None, None


def detect_and_store_kivy_gl() -> GLCapabilities:
    """Определяет версию OpenGL и записывает результат в Engine.gl."""
    if Engine.gl.backend_name == "kivy" and Engine.gl.major > 0:
        return Engine.gl

    from kivy.graphics.opengl import (
        GL_RENDERER,
        GL_SHADING_LANGUAGE_VERSION,
        GL_VERSION,
        glGetString,
    )

    def _decode(val: Any) -> str:
        if isinstance(val, bytes):
            return val.decode("utf-8", errors="ignore")
        return str(val) if val else ""

    raw_ver = glGetString(GL_VERSION)
    if not raw_ver:
        return Engine.gl

    ver = _decode(raw_ver)
    glsl = _decode(glGetString(GL_SHADING_LANGUAGE_VERSION))
    rend = _decode(glGetString(GL_RENDERER))

    is_es = "OpenGL ES" in ver
    major, minor = 2, 0
    match = re.search(r"(\d+)\.(\d+)", ver)
    if match:
        major, minor = int(match.group(1)), int(match.group(2))

    version_ok = (major >= 3) if is_es else ((major > 3) or (major == 3 and minor >= 3))

    funcs_available = False
    if version_ok:
        draw_fn, div_fn = get_gl_instancing_funcs()
        funcs_available = (draw_fn is not None) and (div_fn is not None)

    caps = GLCapabilities(
        backend_name="kivy",
        version_str=ver,
        glsl_version_str=glsl,
        renderer_str=rend,
        major=major,
        minor=minor,
        is_es=is_es,
        supports_instancing=version_ok and funcs_available,
    )
    Engine.gl = caps
    return caps


def get_gl_vao_funcs() -> tuple[Callable[..., Any] | None, Callable[..., Any] | None, Callable[..., Any] | None]:
    """Возвращает (glGenVertexArrays, glBindVertexArray, glDeleteVertexArrays) через ctypes."""
    import kivy.graphics.opengl as kgl

    gen_vao = getattr(kgl, "glGenVertexArrays", None)
    bind_vao = getattr(kgl, "glBindVertexArray", None)
    del_vao = getattr(kgl, "glDeleteVertexArrays", None)
    if gen_vao and bind_vao and del_vao:
        return gen_vao, bind_vao, del_vao

    platform = sys.platform
    try:
        if platform == "win32":
            wglGetProcAddress = ctypes.windll.opengl32.wglGetProcAddress
            wglGetProcAddress.restype = ctypes.c_void_p
            wglGetProcAddress.argtypes = [ctypes.c_char_p]

            p_gen = wglGetProcAddress(b"glGenVertexArrays")
            p_bind = wglGetProcAddress(b"glBindVertexArray")
            p_del = wglGetProcAddress(b"glDeleteVertexArrays")
            if p_gen and p_bind and p_del:
                GEN_TYPE = ctypes.WINFUNCTYPE(None, ctypes.c_int, ctypes.POINTER(ctypes.c_uint))
                BIND_TYPE = ctypes.WINFUNCTYPE(None, ctypes.c_uint)
                DEL_TYPE = ctypes.WINFUNCTYPE(None, ctypes.c_int, ctypes.POINTER(ctypes.c_uint))
                return GEN_TYPE(p_gen), BIND_TYPE(p_bind), DEL_TYPE(p_del)
        else:
            posix_libs = {
                "darwin": "/System/Library/Frameworks/OpenGL.framework/OpenGL",
                "linux": "libGL.so.1",
                "linux2": "libGL.so.1",
            }
            lib_name = posix_libs.get(platform)
            if lib_name:
                libgl = ctypes.CDLL(lib_name)
                gen_fn = getattr(libgl, "glGenVertexArrays", None)
                bind_fn = getattr(libgl, "glBindVertexArray", None)
                del_fn = getattr(libgl, "glDeleteVertexArrays", None)
                if gen_fn and bind_fn and del_fn:
                    gen_fn.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_uint)]
                    bind_fn.argtypes = [ctypes.c_uint]
                    del_fn.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_uint)]
                    return gen_fn, bind_fn, del_fn
    except Exception:
        pass

    return None, None, None
