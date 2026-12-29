# Xteink OS Downloader

English | [Русский](README.RU.md) | [日本語](README.JA.md)

![Xteink OS Downloader](docs/images/app-icon.png)

An unofficial firmware downloader for XTEINK X4 Pro and X4 Classic. It retrieves official Global firmware, verifies it locally and saves an application BIN or a complete flash image. Maintained by Evoll, based on [miya-bee/licorice-en-downloader](https://github.com/miya-bee/licorice-en-downloader). MIT licensed.

## Download and Web Edition

- [Windows x64 releases](https://github.com/evoll/xteink-os-downloader/releases) — extract the portable ZIP and run `XteinkOSDownloader.exe`. Source archives do not include the EXE.
- [Web Edition](https://evoll.github.io/xteink-os-downloader/) — runs in a modern browser over HTTPS.
- [English manual](https://evoll.github.io/xteink-os-downloader/manual/) · [Russian manual](https://evoll.github.io/xteink-os-downloader/manual/ru/) · [Japanese manual](https://evoll.github.io/xteink-os-downloader/manual/ja/)

Stable release: 0.3.2. Development: 0.3.3-dev. The development branch publishes Windows prereleases; the public Web Edition follows main.

## Supported profiles

| Device | Channels |
|---|---|
| XTEINK X4 Pro | Licorice EN (Global), XT/XTOS (Global) |
| XTEINK X4 Classic | Licorice EN (Global), XT/XTOS (Global) |

Licorice EN is the default. The separate Full Images tab shows complete images only when the official catalog publishes them for the selected device/channel.

## Features

- Select the device, Global channel and firmware version. Metadata refreshes when the target changes.
- Current official API release, up to 24 locally cached manifests per device/channel, up to 50 server-collected versions per device/channel, and validated links from the unofficial Global archive.
- Firmware descriptions, publication dates and package sizes where available. Imported BIN sizes are inferred from XOTA overhead and verified on download.
- Verified application BIN from XOTA, direct original XOTA via the arrow beside Download BIN, and verified complete flash images in a separate tab.
- Target, size, SHA-256 and ESP image verification; full-image checks include bootloader and app0 layout. A missing published full-image hash is indicated.
- Stable version ordering, progress, cancellation, English/Russian/Japanese interface and unified icon.
- Windows: portable settings, destination selection, atomic writes, overwrite confirmation, optional original XOTA and JSON metadata, diagnostic reports.
- Web: local Web Crypto verification, browser-managed downloads, official direct-XOTA link and local-file fallback if CDN CORS fails.

![Windows application with a selected archived firmware version](docs/images/main-en.png)

*Windows interface, example using the bundled historical Global catalog.*

## Usage

1. Open the Windows application or Web Edition.
2. Select Application BIN or Full Images, then device and channel.
3. Choose an available release. Check its target, version and description.
4. Download the verified file. Use the arrow next to Download BIN to save the original XOTA (application mode only).
5. Windows saves to your chosen directory; the browser provides a link to save the verified output. Use the correct installation procedure for your device.

No device connection or sign-in is required. The downloader does not patch, flash or change the reader's region. Installation and boot on every device/firmware combination have not been independently verified. Refer to the [Rescue OS author's X4 Pro instructions](https://note.com/ample_zephyr2723/n/necd67d1bccb3) and confirm model compatibility before installation.

## History and CORS bridge

The VPS collector retains links, sizes, hashes and release descriptions only, never firmware binaries. It begins collecting after its timer is enabled and cannot restore versions it never observed. The bundled Global snapshot credits the [unofficial XTEINK Firmware Archive](https://xtos-archive.notion.site/XTEINK-Firmware-Archive-43462351328781ddaf08e12e766f2def); historical URLs may expire or be removed.

The static website uses a restricted CORS bridge for approved official API/CDN requests. It must not be used as a general proxy. Desktop and web both validate the selected device and channel. Full-image descriptions come from the full-package catalog alone. See [bridge deployment](https://github.com/evoll/xteink-os-downloader/tree/dev/proxy) and [Web Edition](https://github.com/evoll/xteink-os-downloader/tree/dev/web).

## Development and build

Python 3.10+, Tkinter and cryptography are required for Windows. Build dependencies include PyInstaller and Pillow; Node.js is used for web and bridge tests.

```powershell
git clone https://github.com/evoll/xteink-os-downloader.git
cd xteink-os-downloader
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe main.py
```

The desktop uses the system display language or the selected language in Settings (restart required). The development environment supports `LICORICE_LANG=ja|en|ru`.

```
python -m unittest discover -s tests -v
node --test tests/*.test.mjs
npm test --prefix proxy
```

GUI tests require a display. Windows CI runs the widget tests and portable build. Tests use synthetic firmware fixtures, not manufacturer binaries.

```powershell
python tools/build.py
```

Run on Windows x64. The resulting ZIP and SHA-256 are in `dist`. The shared icon source is `web/assets/icon.png`. Packages omit firmware, local settings, logs and personal data.

Development CLI (default device/channel):

```powershell
python -m licorice.cli
python -m licorice.cli --download .dev-validation/live --extras
```

The first command only checks metadata. The second downloads and verifies; overwriting requires `--overwrite`.

## Documentation

- Manuals: [English](docs/index.html), [Русский](docs/ru/index.html), [日本語](docs/ja/index.html)
- Device profiles: [X4 Pro](docs/x4-pro-profile.md), [X4 Classic](docs/x4-classic-profile.md)
- [Specification](SPECIFICATION.md) · [Implementation](IMPLEMENTATION.md) · [Bug audit](BUG_AUDIT.md) · [Release notes](RELEASE_NOTES.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md) · [MIT License](LICENSE)
- [Issue tracker](https://github.com/evoll/xteink-os-downloader/issues)

Develop in dev and merge into main after testing. When reporting bugs, review the diagnostic report and avoid sharing personal paths, credentials, device backups or signed URLs.
