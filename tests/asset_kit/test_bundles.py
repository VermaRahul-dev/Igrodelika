from __future__ import annotations

import importlib
from pathlib import Path
import subprocess
import sys
import pytest

from asset_kit.asset_cache import CacheScope
from asset_kit.manager.asset_manager import AssetManager
from asset_kit.bundles import BundleContext, BundleLoader
from asset_kit.bundles.handlers import (
    AnimationSectionHandler,
    MapSectionHandler,
    ModelSectionHandler,
    ShaderSectionHandler,
    TextureSectionHandler,
    TilesetSectionHandler,
    WorldSectionHandler,
)
from asset_kit.path_resolver import AssetPathResolver


@pytest.fixture
def bundle_env(tmp_path: Path):
    """Создаёт изолированное окружение с папками ассетов и чистым AssetManager."""
    assets_root = tmp_path / 'assets'
    for kind in ('textures', 'worlds', 'models', 'shaders', 'tilesets', 'tilemaps', 'animations'):
        (assets_root / kind).mkdir(parents=True)

    resolver = AssetPathResolver(roots=[assets_root], project_root=tmp_path)
    mgr = AssetManager(resolver=resolver)
    return mgr, assets_root


# ------------------------------------------------------------------ #
#  1. Архитектурная проверка импортов (без циклических зависимостей)
# ------------------------------------------------------------------ #

def test_bundles_and_manager_clean_subprocess_import():
    """Импорт всех подпакетов в чистом процессе Python не вызывает ImportError."""
    import os

    repo_root = Path(__file__).resolve().parents[2]
    env = os.environ.copy()
    env['PYTHONPATH'] = os.pathsep.join([str(repo_root), *sys.path])
    code = (
        "import asset_kit;"
        "import asset_kit.asset_manager;"
        "import asset_kit.bundles;"
        "import asset_kit.bundles.handlers;"
        "import asset_kit.manager;"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 0, proc.stderr


# ------------------------------------------------------------------ #
#  2. BundleLoader: резолв суффиксов (.world, .model, .shader) и история
# ------------------------------------------------------------------ #

def test_bundle_loader_resolves_default_suffixes(bundle_env):
    mgr, assets_dir = bundle_env

    world_file = assets_dir / 'worlds' / 'arena.world'
    world_file.write_text('rows: 10\ncols: 10\n', encoding='utf-8')



    shader_file = assets_dir / 'shaders' / 'glow.shader'
    shader_file.write_text('id: glow\n', encoding='utf-8')

    raw_w, path_w = mgr.bundles.load('arena')
    assert path_w == world_file
    assert raw_w == {'rows': 10, 'cols': 10}

    raw_s, path_s = mgr.bundles.load('glow')
    assert path_s == shader_file
    assert raw_s == {'id': 'glow'}

def test_bundle_loader_caches_manifest_reads_until_cleared(bundle_env):
    mgr, assets_dir = bundle_env

    bundle_file = assets_dir / 'worlds' / 'level1.world'
    bundle_file.write_text('rows: 8\ncols: 8\n', encoding='utf-8')

    raw1, _ = mgr.bundles.load('level1')
    assert raw1['rows'] == 8

    # Меняем файл на диске — без force должен вернуться закэшированный манифест
    bundle_file.write_text('rows: 16\ncols: 16\n', encoding='utf-8')
    raw_cached, _ = mgr.bundles.load('level1')
    assert raw_cached['rows'] == 8

    # После очистки истории или с force=True читается актуальный файл
    mgr.bundles.clear_manifest_history()
    raw_fresh, _ = mgr.bundles.load('level1')
    assert raw_fresh['rows'] == 16

# ------------------------------------------------------------------ #
#  3. WorldSectionHandler: рекурсивное наследование `shared`
# ------------------------------------------------------------------ #

def test_world_shared_top_level_and_layers_inheritance(bundle_env):
    mgr, _ = bundle_env

    manifest = {
        'shared': {
            'rows': 15,
            'cols': 15,
            'fog_enabled': False,
            'layers': {
                'shared': {'default': 0, 'passable': True},
                'board': {'z_index': 0},
                'canopy': {'z_index': 3, 'passable': False},
            },
            'objects': [
                {'id': 'player_tank', 'row': 14, 'col': 4}
            ],
        },
        'worlds': {
            'level_1': {
                'label': 'level.classic',
                'layers': {
                    'board': {'grid': [[1, 0], [0, 1]]},
                    'canopy': {'grid': [[0, 2], [2, 0]]},
                },
            },
            'level_2': {
                'rows': 20,  # переопределяем общий rows
                'fog_enabled': True,
                'layers': {
                    'board': {'grid': [[3, 3]]},
                },
            },
        },
    }

    parsed = mgr.bundles.parse(manifest)
    worlds = parsed['worlds']

    assert 'shared' not in worlds
    lvl1 = worlds['level_1']
    lvl2 = worlds['level_2']

    # Ключ `shared` вычищен из итоговых миров и слоёв
    assert 'shared' not in lvl1
    assert 'shared' not in lvl1['layers']

    # level_1 унаследовал rows/cols/fog_enabled/objects и свойства слоёв
    assert lvl1['rows'] == 15
    assert lvl1['cols'] == 15
    assert lvl1['fog_enabled'] is False
    assert lvl1['objects'] == [{'id': 'player_tank', 'row': 14, 'col': 4}]
    assert lvl1['layers']['board'] == {
        'default': 0,
        'passable': True,
        'z_index': 0,
        'grid': [[1, 0], [0, 1]],
    }
    assert lvl1['layers']['canopy'] == {
        'default': 0,
        'passable': False,
        'z_index': 3,
        'grid': [[0, 2], [2, 0]],
    }

    # level_2 переопределил rows и fog_enabled, но сохранил cols и canopy из shared
    assert lvl2['rows'] == 20
    assert lvl2['cols'] == 15
    assert lvl2['fog_enabled'] is True
    assert lvl2['layers']['board']['grid'] == [[3, 3]]
    assert lvl2['layers']['canopy']['z_index'] == 3


def test_world_shared_with_implicit_default_world(bundle_env):
    mgr, _ = bundle_env

    # Без секции `worlds:` — неявный мир берет имя default_name
    flat_manifest = {
        'shared': {
            'rows': 12,
            'cols': 12,
            'layers': {
                'shared': {'default': -1},
                'ground': {'z_index': 0},
            },
        },
        'layers': {
            'ground': {'grid': [[1, 2]]},
        },
    }

    parsed = mgr.bundles.parse(flat_manifest, default_name='sandbox')
    assert 'sandbox' in parsed['worlds']

    world = parsed['worlds']['sandbox']
    assert 'shared' not in world
    assert world['rows'] == 12
    assert world['cols'] == 12
    assert world['layers']['ground'] == {'default': -1, 'z_index': 0, 'grid': [[1, 2]]}


def test_world_shared_inside_multi_map_world(bundle_env):
    mgr, _ = bundle_env

    manifest = {
        'worlds': {
            'campaign_1': {
                'shared': {
                    'rows': 10,
                    'cols': 10,
                    'layers': {
                        'shared': {'default': 0},
                        'floor': {'z_index': 0},
                    },
                },
                'maps': {
                    'stage_a': {'layers': {'floor': {'grid': [[1]]}}},
                    'stage_b': {'rows': 16, 'layers': {'floor': {'grid': [[2]]}}},
                },
            }
        }
    }

    parsed = mgr.bundles.parse(manifest)
    camp = parsed['worlds']['campaign_1']
    assert 'shared' not in camp
    assert camp['maps']['stage_a']['rows'] == 10
    assert camp['maps']['stage_a']['layers']['floor'] == {'default': 0, 'z_index': 0, 'grid': [[1]]}
    assert camp['maps']['stage_b']['rows'] == 16
    assert camp['maps']['stage_b']['cols'] == 10

# ------------------------------------------------------------------ #
#  4. AnimationSectionHandler & TilesetSectionHandler
# ------------------------------------------------------------------ #

def test_animation_and_tileset_inline_clip_extraction(bundle_env):
    mgr, _ = bundle_env

    manifest = {
        'animations': {
            'water_uv': {
                'uv_size': [0.25, 0.25],
                'uv_scroll': [0.1, 0.0],
                'fps': 10,
                'loop': True,
            },
            'idle': {
                'frames': ['hero_0', 'hero_1'],
                'fps': 4,
                'loop': False,
            },
        },
        'tileset': {
            'id': 'dungeon_ts',
            'tile_size': 32,
            'tiles': {
                '0': {'solid': False},
                '5': {
                    'solid': False,
                    'frames': ['torch_0', 'torch_1'],
                    'fps': 8,
                },
            },
        },
    }

    committed = mgr.register_asset_bundle(manifest, scope=CacheScope.LOCAL)

    # Проверяем компиляцию UV и покадровой анимаций
    water = mgr.get_animation('water_uv')
    assert water is not None
    assert water['uv_size'] == (0.25, 0.25)
    assert water['uv_scroll'] == (0.1, 0.0)
    assert water['loop_count'] == 0
    assert water['default_duration'] == pytest.approx(0.1)

    idle = mgr.get_animation('idle')
    assert idle is not None
    assert idle['loop_count'] == 1
    assert len(idle['frames']) == 2

    # Встроенная в тайл №5 анимация должна извлечься в кэш animations
    tile_anim_name = 'tile_anim:dungeon_ts:5'
    assert mgr.has_animation(tile_anim_name)
    assert committed['tilesets']['dungeon_ts']['tiles'][5]['animation'] == tile_anim_name

# ------------------------------------------------------------------ #
#  5. BundleAssetMixin: кэширование, алиасы и очистка LOCAL scope
# ------------------------------------------------------------------ #

def test_bundles_and_manager_clean_subprocess_import():
    """Импорт всех подпакетов в чистом процессе Python не вызывает ImportError."""
    import os

    repo_root = Path(__file__).resolve().parents[2]
    env = os.environ.copy()
    env['PYTHONPATH'] = os.pathsep.join([str(repo_root), *sys.path])
    env['KIVY_NO_ARGS'] = '1'
    env['KIVY_LOG_MODE'] = 'PYTHON'
    code = (
        "import traceback, sys\n"
        "try:\n"
        "    import asset_kit\n"
        "    import asset_kit.bundles\n"
        "    import asset_kit.bundles.handlers\n"
        "    import asset_kit.manager\n"
        "except BaseException:\n"
        "    traceback.print_exc()\n"
        "    sys.exit(1)\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"



def test_world_shared_loaded_from_disk_textdic_file(bundle_env):
    """Чтение .world-файла с корневым `shared:` и `layers.shared` прямо с диска через TextDicLoader."""
    mgr, assets_dir = bundle_env

    campaign_file = assets_dir / 'worlds' / 'campaign.world'
    campaign_file.write_text(
        "shared:\n"
        "  rows: 15\n"
        "  cols: 15\n"
        "  fog_enabled: false\n"
        "  layers:\n"
        "    shared:\n"
        "      default: 0\n"
        "    board:\n"
        "      z_index: 0\n"
        "    canopy:\n"
        "      z_index: 3\n"
        "worlds:\n"
        "  level_1:\n"
        "    total_enemies: 10\n"
        "    layers:\n"
        "      board:\n"
        "        default: 1\n"
        "  level_2:\n"
        "    rows: 20\n"
        "    total_enemies: 12\n",
        encoding='utf-8',
    )

    parsed = mgr.load_bundle('campaign', scope=CacheScope.LOCAL)
    worlds = parsed['worlds']

    assert set(worlds.keys()) == {'level_1', 'level_2'}

    lvl1 = worlds['level_1']
    assert lvl1['id'] == 'level_1'
    assert lvl1['rows'] == 15
    assert lvl1['cols'] == 15
    assert lvl1['fog_enabled'] is False
    assert lvl1['total_enemies'] == 10
    assert lvl1['layers']['board'] == {'default': 1, 'z_index': 0}
    assert lvl1['layers']['canopy'] == {'default': 0, 'z_index': 3}

    lvl2 = worlds['level_2']
    assert lvl2['rows'] == 20
    assert lvl2['cols'] == 15
    assert lvl2['layers']['board'] == {'default': 0, 'z_index': 0}

    # Проверяем, что оба мира легли в кэш под своими ключами
    assert mgr.cache.get('worlds', 'level_1').value is lvl1
    assert mgr.cache.get('worlds', 'level_2').value is lvl2



def test_world_object_types_and_spawn_expansion(bundle_env):
    """Проверка наследования `object_types` из `shared` и разворачивания `spawn` по картам."""
    mgr, _ = bundle_env

    manifest = {
        'shared': {
            'rows': 20,
            'cols': 20,
            'object_types': {
                'hero_knight': {
                    'kind': 'hero',
                    'team': 'player',
                    'scale': 0.9,
                    'vision_radius': 5,
                    'assets': {'default': 'knight_idle'},
                },
                'skeleton_guard': {
                    'kind': 'monster',
                    'team': 'enemy',
                    'blocks_cell': True,
                    'scale': 1.0,
                    'assets': {'default': 'skeleton_idle'},
                },
            },
        },
        'maps': {
            'surface': {
                'layers': {'ground': {'default': 0}},
                'spawn': [
                    {'id': 'main_hero', 'type': 'hero_knight', 'row': 12, 'col': 4},
                    {'type': 'skeleton_guard', 'row': 15, 'col': 10},
                ],
            },
            'dungeon': {
                'layers': {'ground': {'default': 1}},
                'spawn': [
                    {'id': 'boss_skel', 'type': 'skeleton_guard', 'row': 3, 'col': 7, 'scale': 1.35},
                ],
            },
        },
    }

    parsed = mgr.bundles.parse(manifest, default_name='chapter_1')
    world = parsed['worlds']['chapter_1']

    surface_objs = world['maps']['surface']['objects']
    assert 'spawn' not in world['maps']['surface']
    assert len(surface_objs) == 2

    hero = surface_objs[0]
    assert hero['id'] == 'main_hero'
    assert hero['kind'] == 'hero'
    assert hero['team'] == 'player'
    assert hero['row'] == 12
    assert hero['col'] == 4
    assert hero['scale'] == 0.9
    assert hero['vision_radius'] == 5
    assert hero['assets'] == {'default': 'knight_idle'}
    assert hero['map'] == 'surface'
    assert 'type' not in hero

    guard = surface_objs[1]
    assert guard['kind'] == 'monster'
    assert guard['blocks_cell'] is True
    assert guard['row'] == 15
    assert guard['col'] == 10
    assert guard['map'] == 'surface'

    dungeon_objs = world['maps']['dungeon']['objects']
    assert len(dungeon_objs) == 1
    boss = dungeon_objs[0]
    assert boss['id'] == 'boss_skel'
    assert boss['kind'] == 'monster'
    assert boss['scale'] == 1.35  # переопределили шаблонное значение 1.0
    assert boss['row'] == 3
    assert boss['col'] == 7
    assert boss['map'] == 'dungeon'