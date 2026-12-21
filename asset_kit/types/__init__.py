from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from graphic_kit.g3d.m3d.mesh import Mesh, VertexFormat
    from graphic_kit.g3d.m3d.model import Model, ModelPart
    from sound_kit.sound_pool import SoundPool
    from graphic_kit.textures.texture import Texture
    from graphic_kit.shaders.shader import ShaderAsset

__all__ = ['Texture', 'VertexFormat', 'Mesh', 'ModelPart', 'Model', 'SoundPool', 'ShaderAsset']


def __getattr__(name: str):
    if name == 'Texture':
        from graphic_kit.textures.texture import Texture
        return Texture
    if name == 'SoundPool':
        from sound_kit.sound_pool import SoundPool
        return SoundPool
    if name == 'ShaderAsset':
        from graphic_kit.shaders.shader import ShaderAsset
        return ShaderAsset
    if name in ('Mesh', 'VertexFormat'):
        from graphic_kit.g3d.m3d import mesh
        return getattr(mesh, name)
    if name in ('Model', 'ModelPart'):
        from graphic_kit.g3d.m3d import model
        return getattr(model, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
