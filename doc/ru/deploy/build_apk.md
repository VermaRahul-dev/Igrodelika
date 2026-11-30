# Сборка игр под Android (`build_apk.py`)

Скрипт `build_apk.py` автоматизирует упаковку любой игры из директории `app_games/` в установочный пакет `.apk` для Android с помощью `Buildozer`. Скрипт работает в двух режимах (CLI с аргументами и интерактивное меню) и берет на себя подготовку изолированного окружения сборки.

---

## Зачем нужен этот скрипт

1. **Изолированная песочница сборки (`build/android_<game>/`):** Buildozer требует, чтобы все модули движка лежали внутри одной папки и точка входа называлась строго `main.py`. Скрипт автоматически собирает временный проект, копирует туда пакеты движка (`asset_kit`, `backend`) и переименовывает входной скрипт игры (например, `minesweeper_app.py` -> `main.py`), не меняя структуру исходников в репозитории.
2. **Слияние общих и игровых ассетов:** объединяет общие ресурсы (`assets/`) и локальные ресурсы игры (`app_games/<game>/assets/`), отдавая приоритет файлам конкретной игры.
3. **Автогенерация `buildozer.spec`:** формирует конфиг сборки и автоматически включает в него все кастомные расширения манифестов (`theme`, `style`, `menu`, `anim`, `tmap`, `tset`, `atlas` и др.), чтобы упаковщик не вырезал их при сборке.
4. **Вывод в `dist/`:** копирует готовый `.apk` в корневую папку `dist/<game_name>_debug.apk` (или `_release.apk`).

---

## Требования и подготовка среды (WSL2 для Windows)

`Buildozer` работает только в среде **Linux** или через **WSL2 (Ubuntu)** на Windows (SDK от Windows-версии Android Studio не используется — Buildozer самостоятельно скачает нужные Linux-версии SDK и NDK при первом запуске).

### 1. Установка зависимостей внутри Ubuntu / WSL2

    sudo apt update
    sudo apt install -y git zip unzip openjdk-17-jdk python3-pip autoconf libtool pkg-config zlib1g-dev libncurses5-dev libncursesw5-dev libtinfo5 cmake libffi-dev libssl-dev
    pip install --upgrade buildozer cython

### 2. Переход в папку проекта из WSL2
Диск `C:\` в WSL2 смонтирован по пути `/mnt/c/`:

    cd /mnt/c/Users/<Имя>/workspace/python/IgrodelikaTools

---

## Как пользоваться

### Режим 1. Интерактивное меню (без аргументов)
Выведет список всех доступных игр из `app_games/`, предложит выбрать игру, ориентацию экрана и тип сборки (`debug` / `release`):

    python3 build_apk.py

### Режим 2. Прямой запуск через CLI

Собрать тестовый `debug`-пакет (по умолчанию портретная ориентация):

    python3 build_apk.py minesweeper

Собрать игру в альбомной ориентации (`--landscape`):

    python3 build_apk.py minesweeper --landscape

Собрать релизную версию (`--release`):

    python3 build_apk.py minesweeper --release

---

## Важные нюансы

* **Время первой сборки:** при самом первом запуске Buildozer скачает Android SDK, NDK и скомпилирует Kivy под ARM (~10–15 минут). Все последующие сборки займут 1–2 минуты.
* **Системные модули в `ENGINE_PACKAGES`:** если вы добавите в корень репозитория новый пакет движка (помимо `asset_kit` и `backend`), впишите его имя в кортеж `ENGINE_PACKAGES` в начале `build_apk.py`.
* **Сторонние Python-библиотеки:** если игра использует дополнительные пакеты (например, `pillow` или `requests`), добавьте их через запятую в строку `requirements = python3,kivy,...` внутри функции `write_buildozer_spec()`.
