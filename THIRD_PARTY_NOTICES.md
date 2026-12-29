# Third-party notices

## Original project

Xteink OS Downloader is a fork of [miya-bee/licorice-en-downloader](https://github.com/miya-bee/licorice-en-downloader), Copyright (c) 2026 miya-bee, MIT License. Evoll maintains this fork and its subsequent modifications. The fork's copyright is in LICENSE. The original copyright and complete MIT permission notice are preserved in `licenses/miya-bee-MIT.txt`, included in both source and Windows distributions.

## XOTA format reference

The Python implementation of XOTA format parsing, OTA-specific key tables/derivation and AES-128-CTR uses the MIT-licensed reference implementation from [crosspoint-reader/crosspoint-tools](https://github.com/crosspoint-reader/crosspoint-tools/blob/master/unlocker-tool/crates/unlocker-core/src/xota.rs), Copyright (c) 2025 SoFriendly. See [upstream license](https://github.com/crosspoint-reader/crosspoint-tools/blob/master/LICENSE) and the bundled `licenses/crosspoint-tools-MIT.txt`. This utility does not include device unlocking or flashing.

## cryptography

The Python cryptography library provides AES-128-CTR. It is dual-licensed under Apache License 2.0 or BSD. See https://cryptography.io/. The Windows package includes the installed dependency's license files in `licenses/cryptography/`.

## Python, Tcl/Tk, PyInstaller and Pillow

The application uses Python and Tkinter (Tcl/Tk). PyInstaller packages the portable executable. Their licenses and the PyInstaller exception are provided in the Windows ZIP's `licenses/` directory. When the matching Tcl 8.6.12 license is absent from the build environment, the bundled copy from https://github.com/tcltk/tcl/blob/core-8-6-12/license.terms is used. BUILD_INFO.json records build versions. Pillow is used to generate the executable's ICO during packaging.

## Historical CORS bridge dependency

Earlier versions used the MIT-licensed [kurrx/cors-proxy](https://github.com/kurrx/cors-proxy), derived from CORS Anywhere, Copyright (C) 2013–2021 Rob Wu and Copyright (C) 2024 Kurbanali Ruslan. The current bridge uses built-in Node.js HTTP/HTTPS modules and no longer depends on that package.

## Firmware and archive sources

XTEINK firmware remains the property of its respective rights holders and is obtained from the manufacturer's official distribution endpoints. The repository and Windows ZIP do not contain firmware. XTEINK and Licorice identify the devices and distributions; this project is not affiliated with XTEINK.

The bundled Global link catalog credits the [unofficial XTEINK Firmware Archive](https://xtos-archive.notion.site/XTEINK-Firmware-Archive-43462351328781ddaf08e12e766f2def) for its historical links and release descriptions. The project retains links and metadata only.
