# Xteink OS Downloader — release notes

## 0.3.3

- Bundled validated Global OTA links and captured release notes from the unofficial XTEINK Firmware Archive. Package sizes are recorded where available.
- Current API releases, server history and imported versions are displayed separately within the correct model/channel.
- Fixed wheel navigation, stable version ordering, readonly selectors and current-version labeling.
- Added original-XOTA download alongside verified BIN; the option is hidden in full-image mode.
- Added metadata request deadlines and cancellation on web tab switches; removed stale prepared download links.
- Unified Windows executable/window icons and web branding.
- Reorganized project documentation into English by default, Russian and Japanese READMEs and manuals, and both device profiles.
- Compact portable ZIP with English quick-start, audit, license notices and localized manuals; repository-only documents stay in source. Development ZIP names include their unique prerelease tags. The stable website is deployed from main.
- Existing 0.3.2 CORS bridge and history collector are compatible; no VPS update is required.

Historical links are not guarantees of availability. The project never mirrors firmware binaries.

## 0.3.2

- Separated application OTA history from official complete flash images.
- Fixed full-image device/channel selection and automatic refresh.
- Kept the archive record's own release notes separate from OTA descriptions.
- Windows portable ZIP and SHA-256 published; web edition deployed through GitHub Pages.

## 0.3.1

- Added metadata-only VPS history collection, retaining up to 50 releases per device/channel.
- Added separate official full-image catalog and download support.
- Updated official CDN allowlists and bridge deployment documentation.

## 0.3.0

- First fork-specific portable release supporting X4 Classic and selectable Licorice EN / XT/XTOS Global channels.
- Browser edition and Russian localization.

## Upstream

The project evolved from [miya-bee/licorice-en-downloader](https://github.com/miya-bee/licorice-en-downloader). Upstream versions through 0.2.1 and earlier documentation remain in repository history. The upstream attribution and MIT license are retained.
