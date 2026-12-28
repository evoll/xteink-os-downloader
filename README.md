# Xteink OS Downloader

[日本語](README.ja.md) | English | [Русский](docs/ru/index.html)

An unofficial Windows tool that fetches firmware for the XTEINK X4 Pro and X4 Classic e-readers from the official Global update API and saves it as an app BIN for installation with Rescue OS. A separate Full Images tab can save complete flash images when XT-Cloud publishes them. Choose either Licorice EN (Global, default) or XT/XTOS (Global). The source code is released under the MIT License.

**Development build v0.3.3-dev.** It adds a VPS collector for current OTA manifests: up to 50 entries per device/channel with official download URLs and matching release notes. The collector stores metadata and links only; it does not download or retain firmware files. It begins collecting after its timer is enabled and cannot restore versions missed before then. Installing the produced BIN on a real device, booting it and choosing a language have not been tested yet.

## Web Edition

- [Browser firmware downloader](https://evoll.github.io/xteink-os-downloader/)
- [Russian manual](https://evoll.github.io/xteink-os-downloader/manual/ru/)

## Download

- Development builds are published as prereleases from the dev branch. Stable releases remain separate.
- [Releases](https://github.com/evoll/xteink-os-downloader/releases)
- [Manual (English)](https://evoll.github.io/xteink-os-downloader/manual/en/)

GitHub source archives do not include the compiled Windows application. The Windows ZIP is a separate release asset. The shared project icon lives in `web/assets/icon.png`; the build creates a multi-resolution Windows ICO from that artwork and includes the icon used by the desktop window and header.

## Usage

Extract the Windows ZIP and run `XteinkOSDownloader.exe`, or use the web edition on GitHub Pages. To build from source, follow the Development and Building instructions below.
See the [manual](https://evoll.github.io/xteink-os-downloader/manual/en/) for installation notes and what to check.

![Main window with English UI](docs/images/main-en.jpg)

Where to get Rescue OS: [Rescue OS for X4 Pro, release article by its author “E” (in Japanese)](https://note.com/ample_zephyr2723/n/necd67d1bccb3). See the download section of the article. Chapter 5 of the manual covers preparation separately.

The portable app UI is available in Japanese, English and Russian, following the Windows display language by default (change under **Settings**). The vendor's changelog is shown as published. You don't need to connect the device, sign in, or enter a device ID. The app does not patch the firmware or write to the device.

## Features

- Selects XTEINK X4 Pro or X4 Classic and one of two Global firmware channels: Licorice EN (default) or XT/XTOS.
- Decrypts and extracts the XOTA, and verifies size, SHA-256, target identifiers and the ESP image.
- Saves the app BIN only after verification succeeds; a separate full-image mode saves the verified archive file intact. The app asks before overwriting files with the same name and supports cancelling.
- Optionally also saves the original XOTA and an info JSON. The arrow beside Download BIN saves only the original XOTA after validating its contents, without creating a BIN or JSON.
- Remembers up to 24 manifests locally and can show up to 50 versions per device/channel captured by the project's VPS collector. The collector starts with versions available after it is enabled; it stores only metadata and official URLs, never firmware files. Unseen releases from before its first poll cannot be restored from this archive.
- Stores settings next to the EXE. A destination inside the app folder is stored as a relative path.
- Shows and copies details for bug reports.
- Japanese, English and Russian UI (Auto, 日本語, English, Русский).

## Development

Uses Python 3.10+, Tkinter and cryptography. Developed and tested on Windows x64 / Python 3.10.11 / Tcl/Tk 8.6.12. The officially supported range of Windows versions is still being checked.

```powershell
git clone https://github.com/evoll/xteink-os-downloader.git
cd xteink-os-downloader
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe main.py
```

### Language

The UI follows the Windows display language: Japanese on Japanese Windows, English otherwise. Change it under **Settings → 表示言語 / Language** (stored in `settings.json`, applied after restart). For the CLI or for testing, the `LICORICE_LANG` environment variable (`ja` or `en`) overrides detection.

UI text lives in [`licorice/i18n.py`](licorice/i18n.py). The Japanese strings in the code are the keys and `EN` holds the English text. `tests/test_i18n.py` checks that every string has an English entry with matching placeholders.

### Tests

```powershell
python -m unittest discover -s tests -v
```

Python regression tests and Node tests for browser firmware history. They make no network connections and don't bundle official firmware as fixtures. GUI tests need a Windows desktop session and run in both Japanese and English; GitHub Actions provides that Windows environment.

### Development CLI

```powershell
python -m licorice.cli
python -m licorice.cli --download .dev-validation/live --extras
```

By default it only checks the release info. With `--download`, it fetches, verifies and saves the official release. Existing files are overwritten only with `--overwrite`.

### Building the Windows portable version

```powershell
python tools/build.py
```

Runs the tests, builds the EXE with PyInstaller, and creates a ZIP in `dist` with the manual, MIT License, third-party licenses and bug-fix record, plus its SHA-256. Settings, logs and downloaded firmware are never included. Run it with Windows x64 Python. The build environment needs the Tcl/Tk license files. The Tcl 8.6.12 license included in the repo comes from the official source of the same version.

- [X4 Classic firmware profile evidence (Russian)](docs/x4-classic-profile.md)
- [Russian user manual](docs/ru/index.html)
- [Web Edition and CORS bridge (Russian)](web/README.md)

## Documents

Detailed design documents are in Japanese.

- [Specification (Japanese)](SPECIFICATION.md)
- [Manual (English)](docs/en/index.html) / [Manual (Japanese)](docs/index.html)
- [Implementation and verification status (Japanese)](IMPLEMENTATION.md)
- [Bug audit and fixes (Japanese)](BUG_AUDIT.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)
- [MIT License](LICENSE)
- [Bugs, features and device requests](https://github.com/evoll/xteink-os-downloader/issues)

When reporting a bug, please use **Details & report info** in the app. Don't post device backups or credentials. The MIT License of this app does not apply to XTEINK's firmware.


## Browser firmware downloader (GitHub Pages)

A browser edition is available from the GitHub Pages site after the Pages workflow is enabled:

- **Web firmware downloader:** https://evoll.github.io/xteink-os-downloader/
- The arrow beside Download BIN opens the original XOTA URL on the official CDN, independent of the CORS bridge. Full images have no XOTA option.
- The browser requests the official Global update API, downloads the XOTA directly, decrypts it locally, verifies the selected X4 Pro or X4 Classic image for the chosen Global channel and offers the verified BIN as a browser download.
- Web Edition lists the current release, up to 24 browser-cached manifests and up to 50 server-collected OTA releases per device/channel. The Full Images tab lists official packages for the selected device and channel and refreshes automatically when either changes. The server collector records metadata and official URLs only; it does not download firmware files.
- Full-image descriptions come only from the full-package record. The separate firmware-announcements timeline may provide notes for OTA releases, but is never used to describe full images.
- No firmware is stored in this repository or uploaded to GitHub Pages.
- This is a downloader, not a device flasher: it does not connect to USB/serial and does not write to device flash.
- The published Web Edition routes the approved API and firmware requests through the project's restricted CORS bridge; the endpoint is configured in `web/index.html`. For an archived BIN, the bridge also permits only the official full-package-history API and narrow official CDN BIN paths. The bridge is operated separately from GitHub Pages and must never be exposed as a general public proxy. See [proxy/README.md](proxy/README.md).
- X4 Classic uses the panel-qualified API model `ESP32S3_X4_CLA_SSD1677`; decrypted XOTA metadata uses bare device type `ESP32S3_X4_CLA` and panel `SSD1677`. See the Russian [profile notes](docs/x4-classic-profile.md).

The Web Edition uses the Web Crypto API (HTTPS/secure context) and a modern browser. See `web/README.md` for implementation details.

### Development workflow

Develop and test on `dev`. Each push to `dev` runs the Windows development
workflow and publishes an isolated prerelease with a unique tag. GitHub Pages
continues to deploy only from `main`. Merge into `main` after testing.

The application combines locally cached and server-collected OTA manifests
with `web/global-history.json`, a link-only snapshot of Global entries from
[the unofficial XTEINK Firmware Archive](https://xtos-archive.notion.site/XTEINK-Firmware-Archive-43462351328781ddaf08e12e766f2def).
Entries are scoped by device and channel. Current API and collected manifests
take precedence over bundled entries with the same version. The snapshot
contains URLs, published SHA-256 values and captured notes, never firmware
files. Package sizes in the snapshot come from CDN HTTP HEAD responses. BIN sizes
are inferred by subtracting the XOTA overhead and verified on download.
The XOTA header, device, channel and published SHA-256 are
checked before saving. Link availability has not been verified by downloading
firmware. Ambiguous entries and non-Global entries are excluded.
