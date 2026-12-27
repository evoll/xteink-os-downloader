"""Read-only XOTA extraction and ESP32-S3 image verification.

Format/key derivation based on crosspoint-reader/crosspoint-tools xota.rs (MIT).
See THIRD_PARTY_NOTICES.md. No packaging, encryption or flashing is provided.
"""
from __future__ import annotations

import hashlib
import struct
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .core import AppError, Release
from .i18n import tr

KEY_TABLES = (
    bytes.fromhex("2a28d5e48a2ba85804a5bf786c8c6391"),
    bytes.fromhex("ea915660e42d5176c2333dea482a53fa"),
)


def derive_key(channel: int) -> bytes:
    if type(channel) is not int or not 0 <= channel < len(KEY_TABLES):
        raise AppError("format", tr("このOTA種別には対応していません。"))
    return bytes(value ^ ((17 * i - 0x5B) & 255)
                 for i, value in enumerate(KEY_TABLES[channel]))


def _cstring(data: bytes) -> str:
    value, separator, _ = data.partition(b"\0")
    if not separator:
        raise AppError("metadata", tr("XOTAの機種情報を読み取れません。"))
    try:
        return value.decode("ascii")
    except UnicodeError:
        raise AppError("metadata", tr("XOTAの機種情報が不正です。")) from None


def verify_esp_image(image: bytes, chip: int, require_app_descriptor: bool = True) -> dict:
    def fail(message: str):
        raise AppError("image", message)

    if len(image) < 24 or image[0] != 0xE9 or not 1 <= image[1] <= 16:
        fail(tr("対応するESPアプリイメージではありません。"))
    if struct.unpack_from("<H", image, 12)[0] != chip or image[23] != 1:
        fail(tr("ESPチップ情報またはイメージのSHA-256設定が対応していません。"))
    offset, checksum = 24, 0xEF
    descriptor = None
    for index in range(image[1]):
        if offset + 8 > len(image):
            fail(tr("ESPセグメントヘッダーが途中で切れています。"))
        _, length = struct.unpack_from("<II", image, offset)
        offset += 8
        if length > len(image) - offset:
            fail(tr("ESPセグメントのサイズが不正です。"))
        segment = image[offset:offset + length]
        if index == 0:
            if len(segment) >= 80 and segment[:4] == b"\x32\x54\xcd\xab":
                descriptor = segment
            elif require_app_descriptor:
                fail(tr("ESPアプリ記述情報を確認できません。"))
        for byte in segment:
            checksum ^= byte
        offset += length
    checksum_at = ((offset + 16) // 16) * 16 - 1
    if checksum_at + 33 != len(image):
        fail(tr("ESPイメージの末尾サイズが不正です。"))
    if any(image[offset:checksum_at]) or image[checksum_at] != checksum:
        fail(tr("ESPイメージのXORチェックサムが一致しません。"))
    if hashlib.sha256(image[:checksum_at + 1]).digest() != image[checksum_at + 1:]:
        fail(tr("ESPイメージ末尾のSHA-256が一致しません。"))
    return {"chip_id": chip, "segments": image[1],
            "app_version": descriptor[16:48].split(b"\0", 1)[0].decode("utf-8", "replace") if descriptor else "",
            "project": descriptor[48:80].split(b"\0", 1)[0].decode("utf-8", "replace") if descriptor else ""}


def extract_archived_app(full_image: bytes, chip: int, max_image: int) -> tuple[bytes, dict]:
    """Validate XT-Cloud's full flash image and return its app0 ESP image."""
    app_offset = 0x10000
    table_offset = 0x8000
    if len(full_image) <= app_offset + 24 or len(full_image) > max_image + app_offset:
        raise AppError("image", tr("アーカイブ全体のサイズが対応範囲外です。"))

    # Validate the bootloader image at flash offset 0, including its XOR and
    # embedded SHA-256 trailer, without requiring an application descriptor.
    if full_image[:1] != b"\xe9" or not 1 <= full_image[1] <= 16:
        raise AppError("image", tr("アーカイブの全体イメージにESPブートローダーがありません。"))
    offset = 24
    for _ in range(full_image[1]):
        if offset + 8 > app_offset:
            raise AppError("image", tr("ブートローダーのセグメントが許容範囲を超えています。"))
        length = struct.unpack_from("<I", full_image, offset + 4)[0]
        offset += 8
        if length > app_offset - offset:
            raise AppError("image", tr("ブートローダーのセグメントサイズが不正です。"))
        offset += length
    checksum_at = ((offset + 16) // 16) * 16 - 1
    boot_end = checksum_at + 33
    if boot_end > app_offset:
        raise AppError("image", tr("ブートローダーのサイズが許容範囲外です。"))
    verify_esp_image(full_image[:boot_end], chip, require_app_descriptor=False)

    # Parse the ESP partition table and require app0 to begin at the expected
    # 64 KiB boundary. Do not treat the leading bootloader/table as the BIN.
    if len(full_image) < table_offset + 32:
        raise AppError("image", tr("ESPパーティションテーブルがありません。"))
    app_partition = None
    for position in range(table_offset, min(table_offset + 0xC00, len(full_image) - 31), 32):
        entry = full_image[position:position + 32]
        if entry[:2] == b"\xeb\xeb" or entry[:2] == b"\xff\xff":
            break
        if entry[:2] != b"\xaa\x50":
            raise AppError("image", tr("ESPパーティションテーブルが破損しています。"))
        kind, subtype = entry[2], entry[3]
        address, size = struct.unpack_from("<II", entry, 4)
        label = entry[12:28].split(b"\0", 1)[0]
        if kind == 0 and subtype == 0x10 and label == b"app0":
            app_partition = (address, size)
    if app_partition != (app_offset, max_image):
        raise AppError("image", tr("app0パーティションが対応するX4レイアウトと一致しません。"))

    app = full_image[app_offset:]
    info = verify_esp_image(app, chip)
    info.update({"archive_format": "full-flash", "app_offset": app_offset,
                 "full_image_size": len(full_image), "partition_size": max_image})
    return app, info


def extract_xota(package: bytes, release: Release) -> tuple[bytes, dict]:
    if (release.size and len(package) != release.size) or not 458 <= len(package) <= release.device.max_image + 202 or package[:4] != b"XOTA":
        raise AppError("package", tr("XOTAのサイズまたは先頭の形式が一致しません。"))
    decryptor = Cipher(algorithms.AES(derive_key(release.ota_type)),
                       modes.CTR(package[4:20])).decryptor()
    decoded = decryptor.update(package[20:]) + decryptor.finalize()
    meta, image = decoded[:182], decoded[182:]
    plain_size = release.plain_size or len(image)
    if (struct.unpack_from("<I", meta)[0] != plain_size
            or meta[36:38] != bytes((release.ota_type, 0))
            or meta[4:36].hex() != release.sha256):
        raise AppError("metadata", tr("XOTA内部情報と配布情報が一致しません。"))
    device, variant = _cstring(meta[70:94]), _cstring(meta[94:118])
    expected_variant = "Licorice" if release.channel.id == "licorice" else release.device.package_variant
    if device != release.device.image_device or variant != expected_variant:
        raise AppError("device", tr("XOTA内部の対象機種が一致しません。"))
    if len(image) != plain_size or hashlib.sha256(image).hexdigest() != release.sha256:
        raise AppError("hash", tr("抽出したBINのサイズまたはSHA-256が一致しません。保存を中止しました。"))
    info = verify_esp_image(image, release.device.esp_chip)
    info.update({"metadata_version": _cstring(meta[38:70]), "device_type": device,
                 "package_variant": variant, "plain_sha256": release.sha256,
                 "xota_sha256": hashlib.sha256(package).hexdigest()})
    return image, info
