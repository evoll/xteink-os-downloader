# XTEINK X4 Classic firmware profile

[Compare X4 Pro](x4-pro-profile.md) | [Manual](index.html)

## Runtime profile

The following values are defined in [licorice/core.py](https://github.com/evoll/xteink-os-downloader/blob/dev/licorice/core.py) and [web/firmware.js](https://github.com/evoll/xteink-os-downloader/blob/dev/web/firmware.js). They describe the downloader's software profile, not a hardware pinout.

| Field | Value |
|---|---|
| Device ID | `x4classic` |
| Licorice EN API model | `ESP32S3_X4_CLA_Licorice` |
| XT/XTOS API model | `ESP32S3_X4_CLA_SSD1677` |
| Full-package catalog model | `ESP32S3_X4_CLA` |
| XOTA metadata device [70:94] | `ESP32S3_X4_CLA` |
| XOTA metadata variant [94:118] | `Licorice` for Licorice EN; `SSD1677` for XT/XTOS |
| OTA type | 1 (Licorice EN); 0 (XT/XTOS) |
| ESP chip ID | 9 (ESP32-S3) |
| Maximum application size | `0x7e0000` bytes |
| Output filename tag | `X4Classic` |
| Full-package filename identification | `X4CLA` |

## Application image evidence

A previously provided `X4C_20261124.bin` was examined during development. The binary is not stored in this repository. The recorded findings were:

- Size: 6,543,328 bytes.
- SHA-256: `67f84a1eeef215eca9cb766b4de0a735f800f18b27c49b850f39ad5de86086ca`.
- ESP magic `0xE9`, eight segments, chip ID 9; segment XOR and final embedded SHA-256 passed verification.
- Embedded identifiers: `X4 Classic` at `0x1012B`, `ESP32S3_X4_CLA` at `0x10136`, `ESP32S3_X4_CLA_Licorice` at `0x10145`, and `X4CLA` at `0x1015D`.
- Previously recorded OTA key-table offsets: `0x0E22ED` and `0x0E22DD`.

These are historical findings from that specific image, not claims about every Classic release. The API query model and decrypted XOTA metadata fields are distinct.

## Sources and verification

- [Official firmware catalog](https://xtcloud.xteink.com/firmware)
- [XOTA reference](https://github.com/crosspoint-reader/crosspoint-tools/tree/master/unlocker-tool)
- [Downloader verification implementation](https://github.com/evoll/xteink-os-downloader/blob/dev/licorice/firmware.py)
- [Archive tests](https://github.com/evoll/xteink-os-downloader/blob/dev/tests/test_archive.py)

Encrypted-v1 XOTA contains a four-byte magic, 16-byte IV, 182 encrypted metadata bytes and an encrypted application image. The downloader validates target, channel-specific variant, size, published SHA-256 and ESP image structure. Full images are obtained separately and verified using the full-package record; an absent source hash is reported. The historical image does not establish current link availability or successful hardware installation.
