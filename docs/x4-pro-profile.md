# XTEINK X4 Pro firmware profile

[Compare X4 Classic](x4-classic-profile.md) | [Manual](index.html)

## Runtime profile

The following values are defined in [licorice/core.py](https://github.com/evoll/xteink-os-downloader/blob/dev/licorice/core.py) and [web/firmware.js](https://github.com/evoll/xteink-os-downloader/blob/dev/web/firmware.js). They describe the downloader's software profile, not a hardware pinout.

| Field | Value |
|---|---|
| Device ID | `x4pro` |
| Licorice EN API model | `ESP32S3_X4_TL_Licorice` |
| XT/XTOS API model | `ESP32S3_X4_TL_SSD1677` |
| Full-package catalog model | `ESP32S3_X4_TL` |
| XOTA metadata device [70:94] | `ESP32S3_X4_TL` |
| XOTA metadata variant [94:118] | `Licorice` for Licorice EN; `SSD1677` for XT/XTOS |
| OTA type | 1 (Licorice EN); 0 (XT/XTOS) |
| ESP chip ID | 9 (ESP32-S3) |
| Maximum application size | `0x7e0000` bytes |
| Output filename tag | `X4Pro` |
| Full-package filename identification | `X4PRO` |

## Application image and catalog evidence

X4 Pro is the original device supported by the upstream downloader. The current fork validates both Global channels using the model identifiers above. The project includes synthetic ESP32-S3 and XOTA fixtures for the Pro profile in [test_workflow.py](https://github.com/evoll/xteink-os-downloader/blob/dev/tests/test_workflow.py). The fixtures are not manufacturer firmware.

A full-package catalog record observed during development identified version `26102901`, with filename `XT Licorice 26102901-X4PRO-EN-PROD-1029_124718_full-2A1886ED.bin` and reported size 6,512,448 bytes. This is historical catalog metadata, not a fresh download or verified firmware hash. No inspected Pro application BIN with independently recorded offsets/hash equivalent to the Classic evidence is available in this repository, so those values are not asserted here.

## Sources and verification

- [Official firmware catalog](https://xtcloud.xteink.com/firmware)
- [XOTA reference](https://github.com/crosspoint-reader/crosspoint-tools/tree/master/unlocker-tool)
- [Downloader verification implementation](https://github.com/evoll/xteink-os-downloader/blob/dev/licorice/firmware.py)
- [Archive tests](https://github.com/evoll/xteink-os-downloader/blob/dev/tests/test_archive.py)

Encrypted-v1 XOTA contains a four-byte magic, 16-byte IV, 182 encrypted metadata bytes and an encrypted application image. The downloader validates target, channel-specific variant, size, published SHA-256 and ESP image structure. Full images are obtained separately and verified using the full-package record; an absent source hash is reported. Catalog entries and synthetic tests do not establish current link availability or successful hardware installation.
