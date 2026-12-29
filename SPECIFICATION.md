# Xteink OS Downloader — specification

## Purpose and scope

Download official Global firmware for supported XTEINK readers, verify it locally and save it for the user's existing installation workflow. The application is unofficial and has no USB/serial flashing, region-changing, unlocking, or firmware-patching feature.

## Profiles

| Device | Licorice EN API model | XT/XTOS API model | Full catalog model |
|---|---|---|---|
| X4 Pro | ESP32S3_X4_TL_Licorice | ESP32S3_X4_TL_SSD1677 | ESP32S3_X4_TL |
| X4 Classic | ESP32S3_X4_CLA_Licorice | ESP32S3_X4_CLA_SSD1677 | ESP32S3_X4_CLA |

Licorice EN (Global) uses OTA type 1 and is the default channel. XT/XTOS (Global) uses OTA type 0. Both targets use ESP32-S3 chip ID 9 and a maximum application size of `0x7e0000` bytes. See the [X4 Pro profile](docs/x4-pro-profile.md) and [X4 Classic profile](docs/x4-classic-profile.md).

## User interface

- Separate tabs for application BIN and full flash images.
- Select device, channel and version. Device, channel and mode changes automatically request their own metadata.
- Present version, publication date, package size and original release description where available. Clearly identify the current API release, server history and imported historical links.
- Keep the order of the version list stable during selection.
- Download verified BIN or full image, with cancellation and progress. In application mode only, provide a direct original-XOTA option.
- Windows provides destination, overwrite confirmation, optional original XOTA and JSON, settings, manual and report. Web uses browser download controls and provides a fallback for CDN CORS failures.
- English, Russian and Japanese interfaces share a consistent brand.

## API and history

Use HTTPS and allowlisted official API/CDN addresses. Validate the selected model, OTA type and file extension; never treat an arbitrary URL as a firmware source. The current manifest must supply size, plaintext size, format, OTA type and plaintext SHA-256. Missing optional changelog, upload date or alternate checksum are allowed.

Store up to 24 previously obtained OTA manifests per model/channel locally. The VPS collector keeps up to 50 official release records per model/channel, with URLs and metadata only. An imported Global snapshot provides additional validated links. It may contain historical packages whose availability cannot be guaranteed. Never mix full-package records into application OTA history. Do not invent missing descriptions or sizes.

## Verification and output

An encrypted-v1 XOTA consists of the four-byte magic, 16-byte IV, 182 encrypted metadata bytes and encrypted application image. Decrypt the metadata and image as one AES-128-CTR stream. Check the target identifier, channel-specific metadata variant, size, published SHA-256 and ESP image (chip, segments, checksum and embedded SHA-256). A failure must prevent saving a verified BIN.

Full images use the official full-package endpoint. Validate the model and channel, complete size, published checksum when available, bootloader/partition layout and application image. When no source SHA-256 is available, expose that limitation. Save the complete file unchanged.

The Windows XOTA-only action validates the package then saves original bytes without generating a BIN or JSON. The browser's direct original-download action opens the official CDN URL and does not perform verification itself.

## Storage and privacy

Portable Windows settings reside next to the executable; relative destinations can travel with the app directory. Writes are atomic and overwrite only confirmed paths. The browser stores bounded manifest history locally and offers verified Blobs. The server stores neither firmware binaries nor users' device credentials. The CORS bridge is restricted to allowed HTTPS origins, official routes and bounded requests; it is not a general proxy.

## Distribution and acceptance

Windows x64 ZIP includes the app, localized manuals, project documentation and relevant licenses. GitHub Pages serves the browser edition. The development branch runs Python, JavaScript and bridge tests and publishes isolated prereleases; stable release and Pages publication follow tested merges. Acceptance requires profile isolation, correct verification failures, stable selection, correct download modes and successful packaging. Actual installation, boot and device recovery require separate hardware testing.
