from __future__ import annotations

import json
from pathlib import Path
import pytest

from game_core.assets.asset_manager import AssetManager
from game_core.assets.loaders import SoundLoaderA, TextureLoaderA
from asset_kit.path_resolver import AssetPathResolver


# ---------------------------------------------------------------------- #
#  Mock Loaders (без зависимостей от Kivy)
# ---------------------------------------------------------------------- #

class DummyTextureLoader(TextureLoaderA):
    def __init__(self, fail_on: set[str] | None = None, default_size: tuple[int, int] = (256, 256)):
        self.calls: list[Path] = []
        self.slice_calls: list[tuple[Any, int, int, int, int, str]] = []
        self.fail_on = fail_on or set()
        self.default_size = default_size

    def load(self, path: Path):
        self.calls.append(path)
        if path.stem in self.fail_on:
            raise RuntimeError(f"Corrupted texture: {path}")
        return f"TEX<{path.name}>"

    def get_size(self, texture) -> tuple[int, int]:
        return self.default_size

    def get_sub_region(
        self,
        texture,
        x: int,
        y: int,
        w: int,
        h: int,
        origin: str = 'top_left',
    ):
        self.slice_calls.append((texture, x, y, w, h, origin))
        return f"SUB<{texture}:{x},{y},{w},{h}:{origin}>"


class DummySoundLoader(SoundLoaderA):
    def __init__(self, fail_on: set[str] | None = None):
        self.calls: list[tuple[Path, bool]] = []
        self.fail_on = fail_on or set()

    def load(self, path: Path, streaming: bool = False):
        self.calls.append((path, streaming))
        if path.stem in self.fail_on:
            raise RuntimeError(f"Corrupted audio: {path}")
        return f"SND<{path.name}:stream={streaming}>"


@pytest.fixture
def env(tmp_path: Path):
    """Создаёт временный проект с папками ассетов и чистый AssetManager."""
    for sub in ('textures', 'images', 'icons', 'sfx', 'music', 'levels', 'lang', 'animations'):
        (tmp_path / 'assets' / sub).mkdir(parents=True)
    (tmp_path / 'resources' / 'levels').mkdir(parents=True)

    resolver = AssetPathResolver(project_root=tmp_path)
    tex_loader = DummyTextureLoader()
    snd_loader = DummySoundLoader()
    mgr = AssetManager(
        resolver=resolver,
        texture_loader=tex_loader,
        sound_loader=snd_loader,
    )
    return tmp_path, mgr, tex_loader, snd_loader


# ---------------------------------------------------------------------- #
#  1. Localization (load_lang, tr, dynamic language switching)
# ---------------------------------------------------------------------- #

def test_localization_nested_keys_and_formatting(env):
    root, mgr, _, _ = env
    lang_ru = root / 'assets' / 'lang' / 'ru' / 'ui.json'
    lang_ru.parent.mkdir(parents=True)
    lang_ru.write_text(
        json.dumps({
            'hud': {
                'title': 'Туман войны',
                'steps': 'Шагов до цели: {count}',
            },
            'btn_ok': 'Принять',
        }, ensure_ascii=False),
        encoding='utf-8',
    )

    mgr.lang = 'ru'
    mgr.load_lang('ui')

    assert mgr.tr('hud.title') == 'Туман войны'
    assert mgr.tr('btn_ok') == 'Принять'
    assert mgr.tr('hud.steps', count=7) == 'Шагов до цели: 7'


def test_localization_missing_key_and_bad_format_args(env):
    root, mgr, _, _ = env
    (root / 'assets' / 'lang' / 'strings.json').write_text(
        json.dumps({'greet': 'Hello, {player}!'}),
        encoding='utf-8',
    )
    mgr.load_lang('strings')

    assert mgr.tr('unknown.key') == 'unknown.key'
    assert mgr.tr('unknown.key', default='Fallback') == 'Fallback'
    assert mgr.tr('greet', wrong_var='Alex') == 'Hello, {player}!'


def test_localization_hot_switch_reloads_all_files(env):
    root, mgr, _, _ = env
    (root / 'assets' / 'lang' / 'ru').mkdir(parents=True)
    (root / 'assets' / 'lang' / 'en').mkdir(parents=True)

    (root / 'assets' / 'lang' / 'ru' / 'menu.json').write_text(
        json.dumps({'play': 'Играть'}), encoding='utf-8'
    )
    (root / 'assets' / 'lang' / 'en' / 'menu.json').write_text(
        json.dumps({'play': 'Play'}), encoding='utf-8'
    )
    (root / 'assets' / 'lang' / 'ru' / 'errors.json').write_text(
        json.dumps({'blocked': 'Путь закрыт'}), encoding='utf-8'
    )
    (root / 'assets' / 'lang' / 'en' / 'errors.json').write_text(
        json.dumps({'blocked': 'Path blocked'}), encoding='utf-8'
    )

    mgr.lang = 'ru'
    mgr.load_lang('menu')
    mgr.load_lang('errors')
    assert mgr.tr('play') == 'Играть'
    assert mgr.tr('blocked') == 'Путь закрыт'

    mgr.lang = 'en'
    assert mgr.tr('play') == 'Play'
    assert mgr.tr('blocked') == 'Path blocked'


def test_localization_single_file_by_lang_code_fallback(env):
    root, mgr, _, _ = env
    (root / 'assets' / 'lang' / 'ru.json').write_text(
        json.dumps({'exit': 'Выход'}), encoding='utf-8'
    )

    mgr.lang = 'ru'
    mgr.load_lang('non_existent_bundle')
    assert mgr.tr('exit') == 'Выход'


# ---------------------------------------------------------------------- #
#  2. Data & Levels Caching (load_data)
# ---------------------------------------------------------------------- #

def test_load_data_caches_and_supports_force_reload(env):
    root, mgr, _, _ = env
    lvl_file = root / 'assets' / 'levels' / 'stage_1.json'
    lvl_file.write_text(json.dumps({'rows': 10, 'cols': 15}), encoding='utf-8')

    d1 = mgr.load_data('levels', 'stage_1')
    assert d1 == {'rows': 10, 'cols': 15}

    lvl_file.write_text(json.dumps({'rows': 99, 'cols': 99}), encoding='utf-8')
    assert mgr.load_data('levels', 'stage_1') == {'rows': 10, 'cols': 15}
    assert mgr.load_data('levels', 'stage_1', force=True) == {'rows': 99, 'cols': 99}


# ---------------------------------------------------------------------- #
#  3. Textures Loading, Caching, Misses & Qualifiers
# ---------------------------------------------------------------------- #

def test_load_texture_caches_by_stem_and_full_path(env):
    root, mgr, tex_loader, _ = env
    tex_path = root / 'assets' / 'textures' / 'duck.png'
    tex_path.write_bytes(b'png')

    t1 = mgr.load_texture('duck')
    t2 = mgr.load_texture('duck.png')
    t3 = mgr.load_texture(tex_path)

    assert t1 == 'TEX<duck.png>'
    assert t1 == t2 == t3
    assert len(tex_loader.calls) == 1


def test_load_texture_negative_cache_and_invalidation(env):
    root, mgr, tex_loader, _ = env

    assert mgr.load_texture('ghost') is None
    assert mgr.load_texture('ghost') is None

    (root / 'assets' / 'textures' / 'ghost.png').write_bytes(b'png')
    assert mgr.load_texture('ghost') is None

    mgr.invalidate_textures('ghost')
    assert mgr.load_texture('ghost') == 'TEX<ghost.png>'
    assert len(tex_loader.calls) == 1


def test_load_texture_corrupted_file_handled_gracefully(env):
    root, mgr, tex_loader, _ = env
    tex_loader.fail_on.add('broken')
    (root / 'assets' / 'textures' / 'broken.png').write_bytes(b'bad')

    assert mgr.load_texture('broken') is None
    assert len(tex_loader.calls) == 1


def test_load_texture_with_screen_and_density_qualifiers(env):
    root, mgr, _, _ = env
    base = root / 'assets' / 'textures' / 'icon.png'
    hd = root / 'assets' / 'textures' / 'large-hdpi' / 'icon.png'
    hd.parent.mkdir(parents=True)

    base.write_bytes(b'sd')
    hd.write_bytes(b'hd')

    assert mgr.load_texture('icon') == 'TEX<icon.png>'

    mgr.screen = 'large'
    mgr.density = 'hdpi'
    mgr.invalidate_textures()
    mgr.load_texture('icon')
    assert mgr.resolver.resolve('textures', 'icon') == hd


# ---------------------------------------------------------------------- #
#  4. Audio (SFX vs Music streaming)
# ---------------------------------------------------------------------- #

def test_load_sound_and_music_streaming_flags(env):
    root, mgr, _, snd_loader = env
    (root / 'assets' / 'sfx' / 'boom.wav').write_bytes(b'wav')
    (root / 'assets' / 'music' / 'battle.ogg').write_bytes(b'ogg')

    sfx = mgr.load_sound('boom')
    mus = mgr.load_music('battle')

    assert sfx == 'SND<boom.wav:stream=False>'
    assert mus == 'SND<battle.ogg:stream=True>'
    assert len(snd_loader.calls) == 2

    assert mgr.load_sound('boom') == sfx
    assert len(snd_loader.calls) == 2


def test_load_sound_localized_and_corrupted(env):
    root, mgr, _, snd_loader = env
    snd_loader.fail_on.add('bad_sfx')

    (root / 'assets' / 'sfx' / 'bad_sfx.wav').write_bytes(b'bad')
    assert mgr.load_sound('bad_sfx') is None

    ru_voice = root / 'assets' / 'sfx' / 'ru' / 'victory.wav'
    ru_voice.parent.mkdir(parents=True)
    ru_voice.write_bytes(b'ru')

    mgr.lang = 'ru'
    assert mgr.load_sound('victory') == 'SND<victory.wav:stream=False>'


def test_asset_manager_without_loaders_does_not_crash(tmp_path: Path):
    mgr = AssetManager(resolver=AssetPathResolver(project_root=tmp_path))
    assert mgr.load_texture('anything') is None
    assert mgr.load_sound('anything') is None
    assert mgr.load_music('anything') is None


# ---------------------------------------------------------------------- #
#  5. App-local overrides (prepend_paths) & invalidate_all
# ---------------------------------------------------------------------- #

def test_prepend_paths_and_invalidate_all(env):
    root, mgr, _, _ = env
    (root / 'assets' / 'levels' / 'map.json').write_text(
        json.dumps({'source': 'global'}), encoding='utf-8'
    )

    demo_dir = root / 'demo-ui' / 'minesweeper'
    local_map = demo_dir / 'assets' / 'levels' / 'map.json'
    local_map.parent.mkdir(parents=True)
    local_map.write_text(json.dumps({'source': 'minesweeper'}), encoding='utf-8')

    assert mgr.load_data('levels', 'map') == {'source': 'global'}

    mgr.prepend_paths(demo_dir)
    assert mgr.load_data('levels', 'map') == {'source': 'global'}

    mgr.invalidate_all()
    assert mgr.load_data('levels', 'map') == {'source': 'minesweeper'}


# ---------------------------------------------------------------------- #
#  6. Unified Texture Bundles, Sub-Regions & Animation Compilation
# ---------------------------------------------------------------------- #

def test_resolve_texture_sub_rect_caching(env):
    root, mgr, tex_loader, _ = env
    (root / 'assets' / 'textures' / 'sheet.png').write_bytes(b'png')

    r1 = mgr.resolve_texture('sheet', region=[10, 20, 32, 32], origin='top_left')
    r2 = mgr.resolve_texture('sheet', region=[10, 20, 32, 32], origin='top_left')

    assert r1 == 'SUB<TEX<sheet.png>:10,20,32,32:top_left>'
    assert r1 == r2
    assert len(tex_loader.calls) == 1
    assert len(tex_loader.slice_calls) == 1


def test_register_bundle_textures_regions_and_animations(env):
    root, mgr, tex_loader, _ = env
    (root / 'assets' / 'textures' / 'grass_tile.png').write_bytes(b'png')
    (root / 'assets' / 'textures' / 'icon.png').write_bytes(b'png')
    (root / 'assets' / 'textures' / 'duck_sheet.png').write_bytes(b'png')

    manifest = root / 'assets' / 'animations' / 'duck.json'
    manifest.write_text(
        json.dumps({
            'texture': [
                'grass_tile.png',
                {'name': 'boss_icon', 'source': 'icon.png'},
                {
                    'name': 'duck_sheet',
                    'source': 'duck_sheet.png',
                    'origin': 'top_left',
                    'frame_size': (53, 43),
                    'regions': {
                        'duck1': {'x': 0, 'y': 0},
                        'duck2': {'x': 53, 'y': 0},
                    },
                },
            ],
            'animations': {
                'duck': {
                    'frames': 'duck1, duck2',
                    'fps': 8,
                    'loop': True,
                },
                'flap_once': {
                    'frames': ['duck_sheet:duck1', 'duck2'],
                    'default_duration': 0.15,
                    'loop_count': 1,
                    'on_complete': 'hide',
                },
            },
        }),
        encoding='utf-8',
    )

    mgr.load_bundle('duck')

    assert 'boss_icon' in mgr._textures, f"textures={list(mgr._textures.keys())}, bundles={mgr._bundles}"
    # 1. Прямые текстуры и алиасы
    assert mgr.resolve_texture('grass_tile') == 'TEX<grass_tile.png>'
    assert mgr.resolve_texture('boss_icon') == 'TEX<icon.png>'
    assert mgr.resolve_texture('duck_sheet') == 'TEX<duck_sheet.png>'

    # 2. Регионы доступны и по короткому имени, и через 'texture:region'
    reg1 = mgr.resolve_texture('duck1')
    assert reg1 == 'SUB<TEX<duck_sheet.png>:0,0,53,43:top_left>'
    assert mgr.resolve_texture('duck_sheet:duck1') == reg1
    assert mgr.resolve_texture('duck2') == 'SUB<TEX<duck_sheet.png>:53,0,53,43:top_left>'

    # 3. Скомпилированные клипы анимаций
    clip_duck = mgr.get_animation('duck')
    assert clip_duck is not None
    assert clip_duck['loop_count'] == 0
    assert clip_duck['default_duration'] == pytest.approx(0.125)
    assert len(clip_duck['frames']) == 2
    first_frame = clip_duck['frames'].__getitem__(0)
    assert first_frame['texture'] == reg1
    assert mgr.get_animation('duck_sheet:duck') == clip_duck

    clip_once = mgr.get_animation('flap_once')
    assert clip_once is not None
    assert clip_once['loop_count'] == 1
    assert clip_once['on_complete'] == 'hide'
    assert clip_once['default_duration'] == pytest.approx(0.15)


def test_ambiguous_region_names_require_qualified_ref(env):
    root, mgr, _, _ = env
    (root / 'assets' / 'textures' / 'hero.png').write_bytes(b'png')
    (root / 'assets' / 'textures' / 'enemy.png').write_bytes(b'png')

    mgr.register_asset_bundle({
        'texture': [
            {
                'name': 'hero',
                'source': 'hero.png',
                'frame_size': 32,
                'regions': {'idle_0': {'x': 0, 'y': 0}},
            },
            {
                'name': 'enemy',
                'source': 'enemy.png',
                'frame_size': 32,
                'regions': {'idle_0': {'x': 0, 'y': 0}},
            },
        ],
    })

    # Короткое имя 'idle_0' отключено из-за конфликта имен в двух листах
    assert mgr.get_region('idle_0') is None
    assert mgr.resolve_texture('hero:idle_0') == 'SUB<TEX<hero.png>:0,0,32,32:top_left>'
    assert mgr.resolve_texture('enemy:idle_0') == 'SUB<TEX<enemy.png>:0,0,32,32:top_left>'

    # Попытка скомпилировать клип с неоднозначным именем без префикса вызывает ValueError
    with pytest.raises(ValueError, match='Ambiguous frame'):
        mgr.register_asset_bundle({
            'texture': [
                {'name': 'hero', 'source': 'hero.png', 'frame_size': 32, 'regions': {'idle_0': {'x': 0, 'y': 0}}},
                {'name': 'enemy', 'source': 'enemy.png', 'frame_size': 32, 'regions': {'idle_0': {'x': 0, 'y': 0}}},
            ],
            'animations': {
                'bad_clip': {'frames': 'idle_0'},
            },
        })
