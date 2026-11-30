# Igrodelika     

[English version (README.en.md)](README.en.md)

Личный проект-песочница для исследования игровых механик, создания игровых прототипов и разработки сопутствующих инструментов.



## Основные возможности и компоненты

* **Собственный UI-движок** — гибкая система интерфейса с поддержкой тем оформления.
* **Ассет-менеджер** — кастомная система управления и загрузки игровых ресурсов.
* **Виртуальная файловая система (VFS)** — набросок абстракции для работы с файлами (в данный момент интегрирован в UI-движок).
* **Тайловая карта** — система работы с тайловыми уровнями *(в стадии активной доработки)*.

## Стек технологий

* **Python**
* **Kivy**
* **NumPy**

## Сборка проектов

В корне репозитория находится скрипт `build_exe.py`, который использует **PyInstaller** для сборки выбранной игры или инструмента в исполняемый файл под текущую ОС (сборка под Windows создаст `.exe`, под Linux — нативный бинарный файл).

*В планах:* добавить аналогичный скрипт для сборки проектов под Android с использованием **Buildozer**.

## Документация

Документация проекта находится в процессе написания. Базовая структура и заметки доступны в [документации](doc/ru/index.md).

## Ресурсы и лицензии

В прототипах и инструментах могут использоваться сторонние графические, звуковые и иные ресурсы. Все ссылки на авторов и информация о лицензиях указаны в файле [CREDITS.txt](CREDITS.txt).

## Скриншоты из демок
<p>
  <a href="doc/screenshorts/minesweeper.png">
    <img src="doc/screenshorts/minesweeper.png" width="250" alt="Прототип Сапёра">
  </a>
    <a href="doc/screenshorts/tile_map.png">
    <img src="doc/screenshorts/tile_map.png" width="250" alt="тайловая карта">
  </a>
</p>

<p>
<a href="doc/screenshorts/buttons_light.png">
    <img src="doc/screenshorts/buttons_light.png" width="250" alt="UI — светлая тема">
  </a>
  <a href="doc/screenshorts/buttons_dark.png">
    <img src="doc/screenshorts/buttons_dark.png" width="250" alt="UI — тёмная тема">
  </a>
  <a href="doc/screenshorts/file_navi_2.png">
    <img src="doc/screenshorts/file_navi_2.png" width="250" alt="UI — тёмная тема">
  </a>
  <a href="doc/screenshorts/prop_ed.png">
    <img src="doc/screenshorts/prop_ed.png" width="250" alt="UI — тёмная тема">
  </a>  
</p>
