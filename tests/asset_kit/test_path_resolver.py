from __future__ import annotations

from pathlib import Path
import pytest

from asset_kit.path_resolver import AssetPathResolver


@pytest.fixture
def project_tree(tmp_path: Path) -> Path:
    """Создаёт временную файловую структуру проекта с папками assets и resources."""
    (tmp_path / 'assets' / 'textures').mkdir(parents=True)
    (tmp_path / 'resources' / 'textures').mkdir(parents=True)
    (tmp_path / 'assets' / 'sfx').mkdir(parents=True)
    (tmp_path / 'assets' / 'music').mkdir(parents=True)
    (tmp_path / 'assets' / 'lang').mkdir(parents=True)
    return tmp_path


def test_resolve_direct_file_path(tmp_path: Path):
    direct = tmp_path / 'custom_sprite.png'
    direct.write_bytes(b'png')

    resolver = AssetPathResolver(project_root=tmp_path)
    assert resolver.resolve('textures', direct) == direct


def test_resolve_by_stem_and_extension_priority(project_tree: Path):
    tex_file = project_tree / 'assets' / 'textures' / 'hero.png'
    tex_file.write_bytes(b'png')

    sfx_file = project_tree / 'assets' / 'sfx' / 'boom.wav'
    sfx_file.write_bytes(b'wav')

    music_file = project_tree / 'assets' / 'music' / 'theme.ogg'
    music_file.write_bytes(b'ogg')

    resolver = AssetPathResolver(project_root=project_tree)
    assert resolver.resolve('textures', 'hero') == tex_file
    assert resolver.resolve('textures', 'hero.png') == tex_file
    assert resolver.resolve('sfx', 'boom') == sfx_file
    assert resolver.resolve('music', 'theme') == music_file


def test_assets_takes_priority_over_resources(project_tree: Path):
    res_file = project_tree / 'resources' / 'textures' / 'tile.png'
    res_file.write_bytes(b'from_resources')

    asset_file = project_tree / 'assets' / 'textures' / 'tile.png'
    asset_file.write_bytes(b'from_assets')

    resolver = AssetPathResolver(project_root=project_tree)
    assert resolver.resolve('textures', 'tile') == asset_file


def test_cwd_and_prepend_paths_override_project_root(project_tree: Path, monkeypatch):
    global_tex = project_tree / 'assets' / 'textures' / 'bg.png'
    global_tex.write_bytes(b'global')

    demo_dir = project_tree / 'demos' / 'minesweeper'
    local_tex = demo_dir / 'assets' / 'textures' / 'bg.png'
    local_tex.parent.mkdir(parents=True)
    local_tex.write_bytes(b'local')

    # 1. Проверка приоритета CWD (если запустили из папки демки)
    monkeypatch.chdir(demo_dir)
    resolver = AssetPathResolver(project_root=project_tree)
    assert resolver.resolve('textures', 'bg') == local_tex

    # 2. Проверка prepend_paths (если запустили из корня проекта)
    monkeypatch.chdir(project_tree)
    resolver2 = AssetPathResolver(project_root=project_tree)
    assert resolver2.resolve('textures', 'bg') == global_tex

    resolver2.prepend_paths(demo_dir)
    assert resolver2.resolve('textures', 'bg') == local_tex

def test_screen_and_density_qualifiers_cascade(project_tree: Path):
    base_dir = project_tree / 'assets' / 'textures'
    for sub in ('', 'hdpi', 'large', 'large-hdpi'):
        target_dir = base_dir / sub if sub else base_dir
        target_dir.mkdir(parents=True, exist_ok=True)
        (target_dir / 'button.png').write_bytes(sub.encode() or b'default')

    resolver = AssetPathResolver(project_root=project_tree, screen='large', density='hdpi')
    assert resolver.resolve('textures', 'button') == base_dir / 'large-hdpi' / 'button.png'

    # Удаляем large-hdpi -> должен сработать фолбэк на 'large'
    (base_dir / 'large-hdpi' / 'button.png').unlink()
    resolver.invalidate_cache()
    assert resolver.resolve('textures', 'button') == base_dir / 'large' / 'button.png'

    # Удаляем large -> фолбэк на 'hdpi'
    (base_dir / 'large' / 'button.png').unlink()
    resolver.invalidate_cache()
    assert resolver.resolve('textures', 'button') == base_dir / 'hdpi' / 'button.png'

    # Удаляем hdpi -> фолбэк на базовую папку
    (base_dir / 'hdpi' / 'button.png').unlink()
    resolver.invalidate_cache()
    assert resolver.resolve('textures', 'button') == base_dir / 'button.png'


def test_screen_qualifiers_ignored_for_non_visual_kinds(project_tree: Path):
    sfx_dir = project_tree / 'assets' / 'sfx'
    (sfx_dir / 'large-hdpi').mkdir(parents=True)
    (sfx_dir / 'large-hdpi' / 'click.wav').write_bytes(b'wrong')
    default_sfx = sfx_dir / 'click.wav'
    default_sfx.write_bytes(b'right')

    resolver = AssetPathResolver(project_root=project_tree, screen='large', density='hdpi')
    assert resolver.resolve('sfx', 'click') == default_sfx


def test_localization_cascade_and_fallback(project_tree: Path):
    lang_dir = project_tree / 'assets' / 'lang'
    (lang_dir / 'ru').mkdir(parents=True)
    (lang_dir / 'ru_RU').mkdir(parents=True)

    f_default = lang_dir / 'ui.json'
    f_ru = lang_dir / 'ru' / 'ui.json'
    f_ru_full = lang_dir / 'ru_RU' / 'ui.json'

    f_default.write_text('{"ok": "OK"}', encoding='utf-8')
    f_ru.write_text('{"ok": "ОК"}', encoding='utf-8')
    f_ru_full.write_text('{"ok": "Готово"}', encoding='utf-8')

    resolver = AssetPathResolver(project_root=project_tree, lang='ru_RU')
    assert resolver.resolve('lang', 'ui') == f_ru_full

    # Убираем ru_RU -> фолбэк на короткий код 'ru'
    f_ru_full.unlink()
    resolver.invalidate_cache()
    assert resolver.resolve('lang', 'ui') == f_ru

    # Убираем ru -> фолбэк на базовый файл
    f_ru.unlink()
    resolver.invalidate_cache()
    assert resolver.resolve('lang', 'ui') == f_default


def test_localized_audio_and_textures(project_tree: Path):
    ru_sfx = project_tree / 'assets' / 'sfx' / 'ru' / 'voice.wav'
    ru_sfx.parent.mkdir(parents=True)
    ru_sfx.write_bytes(b'ru_voice')

    en_sfx = project_tree / 'assets' / 'sfx' / 'voice.wav'
    en_sfx.write_bytes(b'default_voice')

    resolver = AssetPathResolver(project_root=project_tree, lang='ru')
    assert resolver.resolve('sfx', 'voice') == ru_sfx

    resolver.lang = None
    assert resolver.resolve('sfx', 'voice') == en_sfx


def test_find_and_missing_asset_error(project_tree: Path):
    resolver = AssetPathResolver(project_root=project_tree)

    assert resolver.find('textures', 'non_existent') is None
    with pytest.raises(FileNotFoundError, match='non_existent'):
        resolver.resolve('textures', 'non_existent')


def test_list_assets_collects_unique_stems(project_tree: Path):
    (project_tree / 'assets' / 'textures' / 'a.png').write_bytes(b'1')
    (project_tree / 'resources' / 'textures' / 'a.png').write_bytes(b'2')
    (project_tree / 'resources' / 'textures' / 'b.jpg').write_bytes(b'3')
    (project_tree / 'assets' / 'textures' / 'ru').mkdir(parents=True)
    (project_tree / 'assets' / 'textures' / 'ru' / 'c.png').write_bytes(b'4')
    (project_tree / 'assets' / 'textures' / 'ignore.txt').write_text('skip')

    resolver = AssetPathResolver(project_root=project_tree, lang='ru')
    assert resolver.list_assets('textures') == ['a', 'b', 'c']


def test_set_paths_and_resolve_save_path(project_tree: Path):
    custom_dir = project_tree / 'custom_levels'
    custom_dir.mkdir()

    resolver = AssetPathResolver(project_root=project_tree)
    resolver.set_paths('levels', [custom_dir])
    assert resolver.get_paths('levels') == [custom_dir]
    assert resolver.resolve_save_path('levels', 'level_01', 'json') == custom_dir / 'level_01.json'

    # Явный путь или расширение возвращаются без изменений
    explicit = custom_dir / 'boss.lvl'
    assert resolver.resolve_save_path('levels', explicit, 'json') == explicit

    # Пустой список путей -> ValueError
    resolver.set_paths('levels', [])
    with pytest.raises(ValueError):
        resolver.resolve_save_path('levels', 'level_02', 'json')
