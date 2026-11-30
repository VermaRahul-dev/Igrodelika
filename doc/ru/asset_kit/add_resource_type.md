# Руководство по добавлению новых манифестов в `asset_kit`

Архитектура `asset_kit` позволяет добавлять новые типы манифестов (тайловые карты, тайлсеты, диалоги, таблицы лута и т. д.) без изменения ядра `AssetIO` и парсера `TextDicLoader`. Любой новый формат автоматически получает поддержку `.json`, отступного `TextDic`, локализации (`lang`), пользовательских модов и кэширования по `CacheScope`.

---

## Выбор сценария интеграции

Перед добавлением определите, к какому типу относится новый манифест:

| Сценарий | Описание | Примеры | Что требуется реализовать |
| :--- | :--- | :--- | :--- |
| **А. Простой манифест** | Самостоятельная структура данных без подгрузки внешних текстур или звуков. | `LootTable`, `DialogTree`, `Theme`, `Style` | Шаги **1 → 2 → 3** |
| **Б. Составной манифест** | Ссылается на другие ресурсы (атласы, текстуры, звуки) и должен выгружаться вместе с уровнем. | `TileMap`, `LevelBundle`, `Cutscene` | Шаги **1 → 2 → 3 → 4** |

---

## Шаг 1. Регистрация категории (`kind`) в `AssetPathResolver`

Добавьте новую категорию и список поддерживаемых расширений (в порядке приоритета) в словарь `EXTS_BY_KIND` внутри `AssetPathResolver`:

    EXTS_BY_KIND: dict[str, tuple[str, ...]] = {
        ...,
        'tilemaps': ('.tmap', '.tmj', '.json', '.txt'),
        'tilesets': ('.tset', '.tsj', '.json', '.txt'),
    }

* Если манифест зависит от разрешения или плотности пикселей экрана, добавьте его также в `SCREEN_QUALIFIED_KINDS`.
* После этого резолвер начнёт автоматически искать файлы в `assets/<kind>/` (включая подпапки локализации вроде `assets/tilemaps/ru/`) и в пользовательских директориях рядом с `.exe`.

---

## Шаг 2. Создание доменной модели (`from_dict` / `to_dict`)

Создайте dataclass-модель в слое моделей (`asset_kit/models/`), реализующую сериализацию из обычного `dict` и обратно:

    from dataclasses import dataclass, field
    from typing import Any

    @dataclass
    class TileLayer:
        name: str
        width: int
        height: int
        data: list[int]
        visible: bool = True

    @dataclass
    class TileMap:
        name: str
        tile_width: int
        tile_height: int
        tileset: str
        layers: list[TileLayer] = field(default_factory=list)

        @classmethod
        def from_dict(cls, data: dict[str, Any]) -> 'TileMap':
            layers = [
                TileLayer(
                    name=layer['name'],
                    width=int(layer['width']),
                    height=int(layer['height']),
                    data=[int(x) for x in layer['data']],
                    visible=bool(layer.get('visible', True)),
                )
                for layer in data.get('layers', [])
            ]
            return cls(
                name=data['name'],
                tile_width=int(data['tile_width']),
                tile_height=int(data['tile_height']),
                tileset=data['tileset'],
                layers=layers,
            )

        def to_dict(self) -> dict[str, Any]:
            return {
                'name': self.name,
                'tile_width': self.tile_width,
                'tile_height': self.tile_height,
                'tileset': self.tileset,
                'layers': [vars(layer) for layer in self.layers],
            }

---

## Шаг 3. Регистрация кодека в `AssetIO` (Сценарий А)

В точке сборки приложения (Composition Root) свяжите `kind` с методами модели через `register_codec`:

    io.register_codec('tilemaps', TileMap.from_dict, TileMap.to_dict)

После регистрации `AssetIO` умеет прозрачно читать и сохранять этот манифест как в `.json`, так и в компактном отступном `TextDic` (например, `assets/tilemaps/forest_01.tmap`):

    name: forest_01
    tile_width: 32
    tile_height: 32
    tileset: forest_tiles
    layers:
        - name: ground
          width: 4
          height: 2
          data: 1, 1, 2, 1, 1, 3, 2, 1

### Использование через `AssetIO`

    # Загрузка по логическому имени (с учётом языка и пользовательских модов)
    tilemap, resolved_path = assets.io.load_object('forest_01', kind='tilemaps')

    # Сохранение в пользовательскую директорию рядом с .exe
    assets.io.save_object(tilemap, 'custom_map', kind='tilemaps', fmt='tmap')

---

## Шаг 4. Оркестрация и кэширование в `AssetManager` (Сценарий Б)

Если манифест тянет за собой текстуры, атласы или звуки и должен очищаться при смене уровня (`assets.unload_level()`), добавьте метод-оркестратор в `AssetManager`:

    def load_tilemap(
        self,
        target: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> TileMap:
        cache_key = f"tilemap:{target}"
        if not force:
            cached = self.cache.get(cache_key)
            if cached is not None:
                return cached

        # 1. Читаем модель манифеста через AssetIO (поддерживает и str, и Path)
        tilemap, _ = self.io.load_object(target, kind='tilemaps')

        # 2. Подгружаем связанные ресурсы (например, атлас тайлсета) с тем же scope
        if tilemap.tileset:
            self.load_bundle(tilemap.tileset, scope=scope, force=force)

        # 3. Сохраняем манифест в AssetCache
        self.cache.put(cache_key, tilemap, scope=scope)
        return tilemap

---

## Важные нюансы

1. **Единые правила `TextDicLoader`:** для всех не-`.json` расширений (`.tmap`, `.tset`, `.lvl`, `.menu`) автоматически работают отступная вложенность, списки через запятую и кортежи метрик (`16dp`, `50%`).
2. **Поддержка сторонних редакторов (Tiled):** если карта экспортируется из Tiled в формате `.tmj` (JSON), достаточно поддержать структуру полей Tiled внутри `TileMap.from_dict` (или завести отдельный метод `from_tiled_dict`), не меняя остальной пайплайн `asset_kit`.
3. **Пользовательские уровни и туториалы:** любой манифест, зарегистрированный по этой схеме, автоматически подхватывается из папки `assets/<kind>/` рядом с `.exe` в собранном билде.
