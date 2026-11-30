# Igrodelika

[Русская версия (README.md)](README.md)

A personal sandbox project for exploring game mechanics, building game prototypes, and developing related tools.

## Key Features & Components

* **Custom UI Engine** — a flexible user interface system with theme support.
* **Asset Manager** — a custom system for managing and loading game resources.
* **Virtual File System (VFS)** — a draft file abstraction layer (currently integrated into the UI engine).
* **Tile Map** — a system for working with tile-based levels *(currently in active development)*.

## Tech Stack

* **Python**
* **Kivy**
* **NumPy**

## Building Projects

The root directory contains the `build_exe.py` script, which uses **PyInstaller** to package a selected game or tool into an executable for the current OS (building on Windows produces an `.exe`, while building on Linux produces a native binary).

*Planned:* add a similar script for building Android packages using **Buildozer**.

## Documentation

Project documentation is currently a work in progress. The basic structure and notes are available in the [documentation](doc/en/index.md).

## Assets & Licenses

Prototypes and tools may use third-party graphics, audio, and other assets. All author attributions and license details are listed in [CREDITS.txt](CREDITS.txt).

## Demo Screenshots

<p>
  <a href="doc/screenshorts/minesweeper.png">
    <img src="doc/screenshorts/minesweeper.png" width="250" alt="Minesweeper Prototype">
  </a>
  <a href="doc/screenshorts/tile_map.png">
    <img src="doc/screenshorts/tile_map.png" width="250" alt="Tile Map">
  </a>
</p>

<p>
  <a href="doc/screenshorts/buttons_light.png">
    <img src="doc/screenshorts/buttons_light.png" width="250" alt="UI — Light Theme">
  </a>
  <a href="doc/screenshorts/buttons_dark.png">
    <img src="doc/screenshorts/buttons_dark.png" width="250" alt="UI — Dark Theme">
  </a>
  <a href="doc/screenshorts/file_navi_2.png">
    <img src="doc/screenshorts/file_navi_2.png" width="250" alt="File Navigator">
  </a>
  <a href="doc/screenshorts/prop_ed.png">
    <img src="doc/screenshorts/prop_ed.png" width="250" alt="Property Editor">
  </a>
</p>
