from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .mesh import Mesh, VertexFormat
    from .model import Model, ModelPart
    from .sound_pool import SoundPool
    from .texture import Texture
    from .shader import ShaderAsset

__all__ = ['Texture', 'VertexFormat', 'Mesh', 'ModelPart', 'Model', 'SoundPool', 'ShaderAsset']


def __getattr__(name: str):
    if name == 'Texture':
        from .texture import Texture
        return Texture
    if name == 'SoundPool':
        from .sound_pool import SoundPool
        return SoundPool
    if name == 'ShaderAsset':
        from .shader import ShaderAsset
        return ShaderAsset
    if name in ('Mesh', 'VertexFormat'):
        from . import mesh
        return getattr(mesh, name)
    if name in ('Model', 'ModelPart'):
        from . import model
        return getattr(model, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
