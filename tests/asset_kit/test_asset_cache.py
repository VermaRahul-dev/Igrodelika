from __future__ import annotations

from pathlib import Path
import pytest

from asset_kit.asset_cache import AssetCache, CacheScope
from asset_kit.asset_entry import AssetEntry, AssetOrigin


def test_local_overrides_shared_and_evicts_cleanly():
    cache = AssetCache()
    shared_tex = object()
    local_tex = object()

    cache.put(
        AssetEntry(kind='textures', origin=AssetOrigin.FILE, value=shared_tex, aliases=('bg',)),
        scope=CacheScope.SHARED,
    )
    assert cache.get('textures', 'bg').value is shared_tex

    # LOCAL перекрывает SHARED
    cache.put(
        AssetEntry(kind='textures', origin=AssetOrigin.FILE, value=local_tex, aliases=('bg',)),
        scope=CacheScope.LOCAL,
    )
    assert cache.get('textures', 'bg').value is local_tex

    # После clear_local возвращается SHARED-версия
    evicted = cache.clear_local()
    assert len(evicted) == 1
    assert evicted[0].value is local_tex
    assert cache.get('textures', 'bg').value is shared_tex


def test_miss_tracking_and_auto_invalidation_on_put():
    cache = AssetCache()
    cache.mark_missed('textures', 'duck_1')
    assert cache.is_missed('textures', 'duck_1') is True
    # Промах по текстуре не влияет на анимацию с тем же именем
    assert cache.is_missed('animations', 'duck_1') is False

    entry = AssetEntry(
        kind='textures',
        origin=AssetOrigin.REGION,
        value=object(),
        aliases=('duck_sheet:duck_1', 'duck_1'),
    )
    cache.put(entry, scope=CacheScope.LOCAL)

    assert cache.is_missed('textures', 'duck_1') is False
    assert cache.get('textures', 'duck_1') is entry
    assert cache.get('textures', 'duck_sheet:duck_1') is entry


def test_ambiguous_short_alias_eviction():
    cache = AssetCache()
    e1 = AssetEntry(kind='textures', origin=AssetOrigin.REGION, value='tex1', aliases=('forest:idle', 'idle'))
    e2 = AssetEntry(kind='textures', origin=AssetOrigin.REGION, value='tex2', aliases=('desert:idle', 'idle'))
    e3 = AssetEntry(kind='textures', origin=AssetOrigin.REGION, value='tex3', aliases=('snow:idle', 'idle'))

    cache.put(e1, allow_ambiguous=False)
    assert cache.get('textures', 'idle').value == 'tex1'

    # Вторая запись с тем же коротким алиасом удаляет 'idle' и помечает его неоднозначным
    cache.put(e2, allow_ambiguous=False)
    assert cache.get('textures', 'idle') is None
    assert cache.get('textures', 'forest:idle').value == 'tex1'
    assert cache.get('textures', 'desert:idle').value == 'tex2'

    # Третья запись тоже не захватывает заблокированный короткий алиас
    cache.put(e3, allow_ambiguous=False)
    assert cache.get('textures', 'idle') is None
    assert cache.get('textures', 'snow:idle').value == 'tex3'


def test_remove_evicts_all_aliases_and_stats():
    cache = AssetCache()
    entry = AssetEntry(
        kind='textures',
        origin=AssetOrigin.FILE,
        value='hero_obj',
        aliases=('hero', 'hero.png', '/abs/hero.png'),
        source_path=Path('/abs/hero.png'),
    )
    cache.put(entry, scope=CacheScope.SHARED)
    assert cache.stats() == {
        'shared_assets': 1,
        'local_assets': 0,
        'total_aliases': 3,
        'misses': 0,
        'ambiguous': 0,
    }

    removed = cache.remove('textures', 'hero.png')
    assert removed is entry
    assert cache.get('textures', 'hero') is None
    assert cache.get('textures', '/abs/hero.png') is None
