# Xteink OS Downloader — implementation

## Current scope

The Evoll fork provides a portable Windows x64 application and a static browser edition for XTEINK X4 Pro and X4 Classic. Release 0.3.3 adds an imported Global link catalog, original XOTA downloads, metadata sizes, selector fixes and shared branding.

## Components

| Component | Responsibility |
|---|---|
| `licorice/core.py` | Device and channel profiles, release schema, validated vendor URLs |
| `licorice/network.py` | Official API and CDN client, bounded transfers, cancellation and redirects |
| `licorice/firmware.py` | AES-128-CTR XOTA decoding, target metadata and ESP image validation |
| `licorice/archive.py` | Full-package catalog, model and channel identification |
| `licorice/global_history.py` | Validation of bundled Global historical links |
| `licorice/service.py` | Verify and save BIN, full image or original XOTA; optional extras |
| `licorice/storage.py` | Portable settings, manifest cache, atomic writes |
| `licorice/gui.py`, `licorice/i18n.py` | Tk interface, background work, EN/RU/JA localization |
| `licorice/cli.py` | Development CLI for the default device/channel |
| `web/app.js`, `web/firmware.js` | Browser UI, equivalent firmware filters and cryptographic verification |
| `web/request-control.js` | Deadlines and cancellation of obsolete metadata checks |
| `web/global-history.json` | Validated historical links, size, hash and captured descriptions |
| `proxy/server.js` | Restricted CORS bridge |
| `proxy/collect-history.js`, `proxy/history.js` | Metadata-only collection, bounded retention and history endpoint |
| `tools/build.py` | Windows tests, shared icon conversion, PyInstaller and ZIP packaging |

## Data flow

1. Select model and channel. Query the official Global update API for the current manifest.
2. Combine validated current, collected, cached and bundled OTA entries; identify the current API version separately. The local cache retains up to 24 manifests per device/channel and the server maintains up to 50.
3. Full-image mode queries the separate official catalog and filters by the selected model and channel. Its release notes come exclusively from the full-package record.
4. Fetch XOTA from the approved official CDN, decrypt locally, compare size, metadata and published plaintext SHA-256, then check ESP32-S3 image structure, XOR and embedded SHA-256. Only verified BIN is saved.
5. For a full image, check its size, optional published source hash, bootloader and app0 layout, then save the complete image. For original XOTA, the desktop verifies and writes only the source container; the browser provides an official direct link.
6. Windows writes atomically and supports additional JSON/XOTA output. Web prepares a verified Blob for the browser to save. No firmware is stored in the repository or collector.

## Deployment and configuration

Windows uses Python 3.10+, Tkinter and cryptography, packaged with PyInstaller. The app is portable. The static web edition uses Web Crypto in a secure context. The separate Node.js bridge accepts only allowlisted vendor endpoints and allowed origins. See [bridge deployment](https://github.com/evoll/xteink-os-downloader/tree/dev/proxy).

The shared artwork in `web/assets/icon.png` is used for the Windows executable, title bar and header, and the website's favicon and app manifest. Root documentation is English with localized READMEs and manuals.

## Documentation screenshots

The three localized manual screenshots are actual packaged Windows executable window captures using the bundled historical Global catalog. To regenerate them on a Windows desktop without live network requests, run `python tools/capture_screenshots.py --exe dist/exe/XteinkOSDownloader.exe --output docs/images`.

## Development and verification

Run the Python, web and proxy tests documented in [README.md](README.md). Develop on `dev`; its workflow builds uniquely tagged Windows prereleases. The stable website is deployed from `main`. See [BUG_AUDIT.md](BUG_AUDIT.md) and [RELEASE_NOTES.md](RELEASE_NOTES.md) for fixes and release milestones. Real-device installation remains outside automated verification.
