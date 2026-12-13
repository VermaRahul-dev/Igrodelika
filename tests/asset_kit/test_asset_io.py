from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import pytest

from asset_kit.io.asset_io import AssetIO
from asset_kit.io.backends import TextureBackend
from asset_kit.path_resolver import AssetPathResolver
from graphic_kit.textures.texture import Texture


@dataclass
class DummyModel:
    title: str
    hp: int

    def to_dict(self) -> dict:
        return {'title': self.title, 'hp': self.hp}

    @classmethod
    def from_dict(cls, data: dict) -> 'DummyModel':
        return cls(title=data['title'], hp=int(data['hp']))


class StubTextureBackend(TextureBackend):
    def load(self, path: Path, name: str | None = None) -> Texture:
        return Texture(name=name or path.stem, width=64, height=64, source=str(path))

    def save(self, texture: Texture, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'SAVED_PNG')
        return path

    def get_sub_region(self, texture, x, y, w, h, origin='top_left', name=None):
        return None


def test_direct_path_io_works_without_resolver(tmp_path: Path):
    io = AssetIO(resolver=None, texture_backend=StubTextureBackend())

    # Прямое сохранение и загрузка словаря
    target_json = tmp_path / 'sub' / 'config.json'
    io.save_dict({'volume': 0.8}, target_json)
    loaded, path = io.load_dict(target_json)
    assert path == target_json
    assert loaded == {'volume': 0.8}

    # Прямое сохранение и загрузка текстуры
    tex = Texture(name='gen', width=32, height=32)
    target_png = tmp_path / 'exports' / 'gen.png'
    io.save_texture(tex, target_png)
    loaded_tex, _ = io.load_texture(target_png)
    assert loaded_tex.name == 'gen'

    # Вызов по str без резолвера должен падать с RuntimeError
    with pytest.raises(RuntimeError, match='AssetPathResolver'):
        io.load_texture('gen')


def test_managed_io_with_resolver_and_codecs(tmp_path: Path):
    (tmp_path / 'assets' / 'levels').mkdir(parents=True)
    resolver = AssetPathResolver(project_root=tmp_path)
    resolver.prepend_paths(tmp_path)

    io = AssetIO(resolver=resolver)
    io.register_codec('levels', DummyModel.from_dict, lambda m: m.to_dict())

    model = DummyModel(title='Dungeon', hp=150)
    saved = io.save_object(model, 'lvl_01', kind='levels', fmt='json')
    assert saved == tmp_path / 'assets' / 'levels' / 'lvl_01.json'

    restored, resolved = io.load_object('lvl_01', kind='levels')
    assert resolved == saved
    assert restored == model
