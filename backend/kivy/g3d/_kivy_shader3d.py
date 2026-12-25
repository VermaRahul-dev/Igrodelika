from __future__ import annotations

from typing import Any

from kivy.graphics import RenderContext
from kivy.graphics.transformation import Matrix

from graphic_kit.shaders.shader import ShaderAsset


class _KivyShader3D:
    """
    Wrapper around a Kivy `RenderContext` representing an isolated 3D shader pass.

    Why a separate RenderContext per shader?
    ----------------------------------------
    In Kivy, each `RenderContext` compiles and binds its own GLSL vertex and
    fragment shaders. Wrapping it in `_KivyShader3D` allows `KivyGraphic3D` to
    switch between different rendering pipelines (e.g., standard lit meshes,
    GPU-skinned characters, skyboxes, or wind-animated foliage) while keeping
    projection matrices and custom uniforms cleanly encapsulated.
    """

    __slots__ = ('ctx',)

    def __init__(self, ctx: RenderContext) -> None:
        self.ctx = ctx

    def set_uniform(self, name: str, value: Any) -> None:
        """Upload a uniform variable (float, vec2, vec3, mat4, etc.) to this shader."""
        self.ctx[name] = value

    def set_projection(self, proj_mat: Matrix) -> None:
        """Update the `projection_mat` uniform when camera perspective changes."""
        self.ctx['projection_mat'] = proj_mat

    @classmethod
    def from_asset(cls, asset: ShaderAsset, proj_mat: Matrix) -> _KivyShader3D | None:
        """
        Compile a `ShaderAsset` into a `_KivyShader3D` instance.

        Returns `None` and logs compilation errors if GLSL compilation fails.
        """
        try:
            ctx = RenderContext(
                use_parent_projection=False,
                use_parent_modelview=False,
                vs=asset.vertex_source,
                fs=asset.fragment_source,
            )
        except Exception as exc:
            print(f'[KivyGraphic3D] Shader compilation error ({asset.name}): {exc}')
            return None

        if not ctx.shader.success:
            print(f'[KivyGraphic3D] Shader failed to compile ({asset.name}): {ctx.shader.log}')
            return None

        ctx['projection_mat'] = proj_mat
        return cls(ctx)
