"""Offline regression tests. No vendor firmware is distributed as a fixture."""
from dataclasses import replace
import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import URLError

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from licorice.core import AppError, Cancelled, Release, X4_PRO, X4_CLASSIC, CHANNELS, DEFAULT_CHANNEL, validate_url
from licorice.archive import ArchivedPackage
from licorice.firmware import derive_key, extract_archived_app, extract_xota, verify_esp_image
from licorice.network import Client, ValidatedRedirect
from licorice.service import SaveOptions, acquire
from licorice.storage import Settings, atomic_write, load_release_history, save_release_history


def sample_image():
    header = bytearray(24)
    header[0:2] = b"\xe9\x01"
    header[12:14] = struct.pack("<H", 9)
    header[23] = 1
    segment = bytearray(192)
    segment[:4] = bytes.fromhex("3254cdab")
    segment[16:20] = b"test"
    segment[48:54] = b"sample"
    image = bytes(header) + struct.pack("<II", 0x3C000020, len(segment)) + segment
    xor = 0xEF
    for byte in segment:
        xor ^= byte
    image += b"\0" * ((15 - len(image) % 16) % 16) + bytes([xor])
    return image + hashlib.sha256(image).digest()


def sample_full_flash_image(app=None):
    app = app or sample_image()
    prefix = bytearray(0x10000)
    boot = sample_image()
    prefix[:len(boot)] = boot
    entry = bytearray(32)
    entry[:4] = b"\xaa\x50\x00\x10"
    struct.pack_into("<II", entry, 4, 0x10000, 0x7e0000)
    entry[12:16] = b"app0"
    prefix[0x8000:0x8020] = entry
    prefix[0x8020:0x8040] = b"\xff" * 32
    return bytes(prefix) + app


def sample():
    image = sample_image()
    digest = hashlib.sha256(image).hexdigest()
    payload = {"code": 0, "data": {
        "version": "26111201", "download_url": "https://" + X4_PRO.file_host +
        "/firmware/encrypted/ESP32S3_X4_TL_Licorice/test/ota_type_1/xteink_app_update_x4pro_26111201.xota",
        "size": len(image) + 202, "plain_size": len(image), "plain_sha256": digest,
        "checksum": {"sha256": digest}, "ota_format": "encrypted_v1", "ota_type": 1,
        "change_log": "Test", "upload_time": "2026-11-12T06:14:23"}}
    release = Release.parse(payload)
    meta = bytearray(182)
    struct.pack_into("<I", meta, 0, len(image))
    meta[4:36] = bytes.fromhex(digest)
    meta[36] = 1
    meta[38:46] = b"26111202"  # Public and internal versions legitimately differ.
    meta[70:83] = b"ESP32S3_X4_TL"
    meta[94:102] = b"Licorice"
    iv = bytes(range(16))
    enc = Cipher(algorithms.AES(derive_key(1)), modes.CTR(iv)).encryptor()
    package = b"XOTA" + iv + enc.update(bytes(meta) + image) + enc.finalize()
    return payload, release, image, package


class Response(io.BytesIO):
    status = 200

    def __init__(self, data, headers=None):
        super().__init__(data)
        self.headers = headers or {}


class FakeClient:
    def __init__(self, package):
        self.package = package

    def download(self, release, cancel, progress):
        progress(len(self.package), release.size)
        return self.package

    def download_archived(self, release, cancel, progress):
        progress(len(self.package), release.size)
        return self.package


class ManifestTests(unittest.TestCase):
    def test_valid_manifest(self):
        _, release, _, _ = sample()
        self.assertEqual(release.stem, "XT_Licorice_26111201_X4Pro_EN")

    def test_x4_classic_profile_matches_firmware_identifiers(self):
        self.assertEqual(X4_CLASSIC.model, "ESP32S3_X4_CLA_SSD1677")
        self.assertEqual(X4_CLASSIC.licorice_model, "ESP32S3_X4_CLA_Licorice")
        self.assertEqual(X4_CLASSIC.image_device, "ESP32S3_X4_CLA")
        self.assertEqual(X4_CLASSIC.package_variant, "SSD1677")
        self.assertEqual(X4_CLASSIC.esp_chip, 9)
        self.assertEqual(X4_CLASSIC.ota_type, 1)
        payload, _, _, _ = sample()
        payload["data"]["download_url"] = payload["data"]["download_url"].replace(
            "ESP32S3_X4_TL_Licorice", X4_CLASSIC.licorice_model).replace("x4pro", "x4classic")
        release = Release.parse(payload, X4_CLASSIC)
        self.assertEqual(release.device, X4_CLASSIC)
        self.assertEqual(release.stem, "XT_Licorice_26111201_X4Classic_EN")

    def test_xtos_global_channel_uses_ota_type_zero_and_its_own_key(self):
        payload, _, image, _ = sample()
        data = payload["data"]
        data["download_url"] = data["download_url"].replace("ESP32S3_X4_TL_Licorice", "ESP32S3_X4_TL_SSD1677").replace("ota_type_1", "ota_type_0")
        data["ota_type"] = 0
        release = Release.parse(payload, X4_PRO, CHANNELS["xtos"])
        self.assertEqual(release.ota_type, 0)
        self.assertEqual(release.channel.id, "xtos")
        self.assertEqual(release.stem, "XT_XTOS_26111201_X4Pro_Global")
        meta = bytearray(182)
        struct.pack_into("<I", meta, 0, len(image))
        meta[4:36] = bytes.fromhex(release.sha256)
        meta[36] = 0
        meta[38:46] = b"26111202"
        meta[70:83] = b"ESP32S3_X4_TL"
        meta[94:101] = b"SSD1677"
        iv = bytes(range(16))
        enc = Cipher(algorithms.AES(derive_key(0)), modes.CTR(iv)).encryptor()
        package = b"XOTA" + iv + enc.update(bytes(meta) + image) + enc.finalize()
        extracted, info = extract_xota(package, release)
        self.assertEqual(extracted, image)
        self.assertEqual(info["plain_sha256"], release.sha256)

    def test_channel_defaults_to_licorice_and_rejects_cross_channel_manifest(self):
        self.assertEqual(DEFAULT_CHANNEL, "licorice")
        payload, _, _, _ = sample()
        with self.assertRaises(AppError):
            Release.parse(payload, X4_PRO, CHANNELS["xtos"])
        payload["data"]["download_url"] = payload["data"]["download_url"].replace("ESP32S3_X4_TL_Licorice", "ESP32S3_X4_TL_SSD1677").replace("ota_type_1", "ota_type_0")
        payload["data"]["ota_type"] = 0
        release = Release.parse(payload, X4_PRO, CHANNELS["xtos"])
        self.assertEqual(release.channel, CHANNELS["xtos"])

    def test_rejects_wrong_distribution_and_model(self):
        for original, replacement in [("ota_type_1", "ota_type_0"),
                                      ("ESP32S3_X4_TL_Licorice", "ESP32S3_X4_CLA_Licorice")]:
            with self.subTest(original=original):
                payload, _, _, _ = sample()
                payload["data"]["download_url"] = payload["data"]["download_url"].replace(original, replacement)
                with self.assertRaises(AppError):
                    Release.parse(payload)

    def test_rejects_inconsistent_manifest(self):
        for field, value in [("size", 1), ("plain_size", True), ("ota_type", 0),
                             ("ota_format", "new_format"), ("plain_sha256", "bad"),
                             ("version", "../../other"), ("version", "..")]:
            payload, _, _, _ = sample()
            payload["data"][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(AppError):
                Release.parse(payload)

    def test_checksum_conflict(self):
        payload, _, _, _ = sample()
        payload["data"]["checksum"]["sha256"] = "0" * 64
        with self.assertRaises(AppError):
            Release.parse(payload)

    def test_null_or_missing_optional_fields_are_accepted(self):
        for field in ("checksum", "change_log", "upload_time"):
            for missing in (True, False):
                payload, _, _, _ = sample()
                if missing:
                    del payload["data"][field]
                else:
                    payload["data"][field] = None
                with self.subTest(field=field, missing=missing):
                    release = Release.parse(payload)
                    self.assertEqual((release.changelog, release.uploaded),
                                     ("" if field == "change_log" else "Test",
                                      "" if field == "upload_time" else "2026-11-12T06:14:23"))
        for field, value in [("change_log", 1), ("upload_time", []), ("checksum", "x")]:
            payload, _, _, _ = sample()
            payload["data"][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(AppError):
                Release.parse(payload)

    def test_no_update_distinguished_from_malformed(self):
        self.assertIsNone(Release.parse({"code": 0, "data": None, "message": "No update available"}))
        for payload in [{"code": 0}, {"code": 0, "data": None, "message": "Error"},
                        {"code": 9, "data": None}, [], {"code": False, "data": None}]:
            with self.subTest(payload=payload), self.assertRaises(AppError):
                Release.parse(payload)

    def test_manifest_accepts_official_cdn_hosts(self):
        payload, _, _, _ = sample()
        for host in X4_PRO.file_hosts:
            with self.subTest(host=host):
                candidate = json.loads(json.dumps(payload))
                candidate["data"]["download_url"] = candidate["data"]["download_url"].replace(X4_PRO.file_host, host)
                self.assertEqual(Release.parse(candidate).url, candidate["data"]["download_url"])

    def test_trusted_url_only(self):
        for host in X4_PRO.file_hosts:
            validate_url("https://" + host + "/firmware/test.xota", host)
        for url in ["http://" + X4_PRO.file_host, "https://" + X4_PRO.file_host + ".evil.test/fw",
                    "https://user:secret@" + X4_PRO.file_host, "https://" + X4_PRO.file_host + ":444/fw"]:
            with self.subTest(url=url), self.assertRaises(AppError):
                validate_url(url, X4_PRO.file_host)

    def test_redirect_cannot_escape_host(self):
        with self.assertRaises(AppError):
            ValidatedRedirect(X4_PRO.file_host).redirect_request(None, None, 302, "", {}, "https://other.test/fw")


class FirmwareTests(unittest.TestCase):
    def test_extracts_unmodified_image_and_keeps_internal_version(self):
        _, release, image, package = sample()
        extracted, info = extract_xota(package, release)
        self.assertEqual(image, extracted)
        self.assertEqual(info["metadata_version"], "26111202")
        self.assertEqual(info["project"], "sample")

    def test_truncation_and_payload_corruption(self):
        _, release, _, package = sample()
        broken = bytearray(package)
        broken[-10] ^= 1
        for content in (package[:-1], bytes(broken), b"NOPE" + package[4:]):
            with self.assertRaises(AppError):
                extract_xota(content, release)

    def test_rejects_wrong_device_even_if_hash_matches(self):
        _, release, _, package = sample()
        device = replace(release.device, image_device="ESP32S3_X4_CLA")
        with self.assertRaises(AppError) as caught:
            extract_xota(package, replace(release, device=device))
        self.assertEqual(caught.exception.code, "device")

    def test_rejects_wrong_channel_variant(self):
        _, release, _, package = sample()
        broken = bytearray(package)
        old = b"Licorice"
        new = b"SSD1677\x00"
        for i, (a, b) in enumerate(zip(old, new)):
            broken[20 + 94 + i] ^= a ^ b
        with self.assertRaises(AppError) as caught:
            extract_xota(bytes(broken), release)
        self.assertEqual(caught.exception.code, "device")

    def test_checks_esp_integrity_independently_of_manifest_hash(self):
        image = bytearray(sample_image())
        image[-1] ^= 1
        with self.assertRaises(AppError):
            verify_esp_image(bytes(image), 9)

    def test_extracts_app0_from_validated_full_flash_package(self):
        app = sample_image()
        extracted, details = extract_archived_app(sample_full_flash_image(app), 9, 0x7e0000)
        self.assertEqual(extracted, app)
        self.assertEqual(details["archive_format"], "full-flash")
        self.assertEqual(details["app_offset"], 0x10000)

    def test_rejects_full_flash_with_wrong_app0_partition(self):
        image = bytearray(sample_full_flash_image())
        struct.pack_into("<I", image, 0x8000 + 4, 0x20000)
        with self.assertRaises(AppError):
            extract_archived_app(bytes(image), 9, 0x7e0000)

    def test_rejects_wrong_chip_missing_descriptor_and_extra_padding(self):
        image = sample_image()
        for content, chip in [(image, 5), (image + b"\xff" * 16, 9),
                              (image[:32] + b"BAD!" + image[36:], 9)]:
            with self.assertRaises(AppError):
                verify_esp_image(content, chip)


class StorageAndWorkflowTests(unittest.TestCase):
    def test_xota_only_saves_exact_original_and_no_bin_or_metadata(self):
        _, release, _, package = sample()
        with tempfile.TemporaryDirectory() as folder:
            result = acquire(release, Path(folder), SaveOptions(xota=True, metadata=True, raw_xota=True),
                             threading.Event(), client=FakeClient(package))
            self.assertEqual(result.path.name, release.stem + ".xota")
            self.assertEqual(result.path.read_bytes(), package)
            self.assertEqual(list(Path(folder).iterdir()), [result.path])
            self.assertTrue(result.verification["saved_raw_xota"])
            self.assertEqual(result.verification["xota_sha256"], hashlib.sha256(package).hexdigest())
            with self.assertRaises(AppError):
                acquire(release, Path(folder), SaveOptions(raw_xota=True),
                        threading.Event(), client=FakeClient(package))

    def test_xota_only_rejects_corrupted_container(self):
        _, release, _, package = sample()
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(AppError):
                acquire(release, Path(folder), SaveOptions(raw_xota=True),
                        threading.Event(), client=FakeClient(package[:-1]))
            self.assertFalse(list(Path(folder).iterdir()))

    def test_extracts_app_image_from_official_full_flash_archive_without_xota_output(self):
        image = sample_image()
        full_image = sample_full_flash_image(image)
        archive = ArchivedPackage(
            X4_PRO, "26102901", "xtos_licorice", "XT Licorice",
            "https://overseas-cdn-file.xteink.com/admin_uploads/firmware/full/202611/05/release/X4PRO_full-ABC.bin",
            len(full_image), "public", 1_790_165_567)
        with tempfile.TemporaryDirectory() as folder:
            result = acquire(archive, Path(folder), SaveOptions(xota=True, metadata=True),
                             threading.Event(), client=FakeClient(full_image))
            self.assertEqual(result.path.read_bytes(), image)
            self.assertTrue(result.verification["plain_sha256"])
            self.assertFalse(result.verification["source_checksum_published"])
            self.assertFalse(list(Path(folder).glob("*.xota")))
            self.assertTrue(list(Path(folder).glob("*.json")))

    def test_saves_verified_full_flash_image_when_requested(self):
        image = sample_image()
        full_image = sample_full_flash_image(image)
        archive = ArchivedPackage(
            X4_PRO, "26102901", "xtos_licorice", "XT Licorice",
            "https://overseas-cdn-file.xteink.com/admin_uploads/firmware/full/202611/05/release/X4PRO_full-ABC.bin",
            len(full_image), "public", 1_790_165_567)
        with tempfile.TemporaryDirectory() as folder:
            result = acquire(archive, Path(folder), SaveOptions(full_image=True),
                             threading.Event(), client=FakeClient(full_image))
            self.assertEqual(result.path.name, archive.stem + "_FULL.bin")
            self.assertEqual(result.path.read_bytes(), full_image)
            self.assertTrue(result.verification["saved_full_image"])
            self.assertEqual(result.verification["full_image_sha256"], hashlib.sha256(full_image).hexdigest())
            self.assertEqual(result.verification["plain_sha256"], hashlib.sha256(image).hexdigest())

    def test_archive_vendor_checksum_mismatch_prevents_saving(self):
        image = sample_full_flash_image()
        archive = ArchivedPackage(
            X4_PRO, "26102901", "xtos_licorice", "XT Licorice",
            "https://overseas-cdn-file.xteink.com/admin_uploads/firmware/full/202611/05/release/X4PRO_full-ABC.bin",
            len(image), "public", 1_790_165_567, "0" * 64)
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(AppError):
                acquire(archive, Path(folder), SaveOptions(), threading.Event(), client=FakeClient(image))
            self.assertFalse(list(Path(folder).glob("*.bin")))

    def test_release_history_round_trip_and_rejects_malformed_file(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            entry = {"device_id": "x4pro", "channel_id": "licorice", "manifest": {"version": "26121707"}}
            save_release_history(base, [entry])
            self.assertEqual(load_release_history(base), [entry])
            (base / "release-history.json").write_text("{", encoding="utf-8")
            self.assertEqual(load_release_history(base), [])

    def test_no_overwrite_without_permission(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "既存.bin"
            path.write_bytes(b"original")
            with self.assertRaises(AppError):
                atomic_write(path, b"replacement")
            self.assertEqual(path.read_bytes(), b"original")
            self.assertEqual(list(Path(folder).glob("*.tmp")), [])
            atomic_write(path, b"replacement", True)
            self.assertEqual(path.read_bytes(), b"replacement")

    def test_replace_failure_preserves_previous_and_removes_temporary(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "image.bin"
            path.write_bytes(b"original")
            with patch("licorice.storage.os.replace", side_effect=PermissionError), self.assertRaises(AppError):
                atomic_write(path, b"replacement", True)
            self.assertEqual(path.read_bytes(), b"original")
            self.assertEqual(list(Path(folder).glob("*.tmp")), [])

    def test_portable_settings_and_external_paths(self):
        with tempfile.TemporaryDirectory(prefix="日本語 path ") as folder:
            base = Path(folder)
            settings = Settings()
            settings.set_destination(base / "downloads" / "FW", base)
            settings.save(base)
            loaded, warning = Settings.load(base)
            self.assertFalse(warning)
            self.assertFalse(Path(loaded.destination).is_absolute())
            moved = base / "移動後"
            self.assertEqual(loaded.destination_path(moved), moved / "downloads" / "FW")
            settings.set_destination(base.parent / "external", base)
            self.assertTrue(Path(settings.destination).is_absolute())

    def test_selected_device_is_persisted(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            settings = Settings(device_id="x4classic")
            settings.save(base)
            loaded, warning = Settings.load(base)
            self.assertFalse(warning)
            self.assertEqual(loaded.device_id, "x4classic")

    def test_broken_settings_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base / "settings.json").write_bytes(b"{broken")
            settings, warning = Settings.load(base)
            self.assertTrue(warning)
            backups = list(base.glob("settings.broken-*.json"))
            self.assertEqual(len(backups), 1)
            settings.save(base)
            self.assertEqual(backups[0].read_bytes(), b"{broken")

    def test_settings_with_utf8_bom_are_read(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            text = json.dumps({"schema_version": 1, "destination": "FW", "save_xota": True,
                               "save_metadata": False, "language": "en"})
            (base / "settings.json").write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
            settings, warning = Settings.load(base)
            self.assertFalse(warning)
            self.assertEqual((settings.destination, settings.save_xota, settings.language), ("FW", True, "en"))
            self.assertEqual(list(base.glob("settings.broken-*.json")), [])

    def test_future_settings_not_destroyed(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base / "settings.json").write_text('{"schema_version": 999}', encoding="utf-8")
            settings, _ = Settings.load(base)
            with self.assertRaises(AppError):
                settings.save(base)
            self.assertEqual(json.loads((base / "settings.json").read_text())["schema_version"], 999)

    def test_workflow_writes_verified_image_and_optional_files(self):
        _, release, image, package = sample()
        with tempfile.TemporaryDirectory(prefix="FW 保存 ") as folder:
            result = acquire(release, Path(folder), SaveOptions(True, True), threading.Event(), client=FakeClient(package))
            self.assertEqual(result.path.read_bytes(), image)
            self.assertEqual(result.path.with_suffix(".xota").read_bytes(), package)
            info = json.loads(result.path.with_suffix(".json").read_text(encoding="utf-8"))
            self.assertEqual(info["version"], release.version)
            self.assertEqual(result.warnings, [])

    def test_failed_validation_preserves_existing_file(self):
        _, release, _, package = sample()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / (release.stem + ".bin")
            path.write_bytes(b"old")
            with self.assertRaises(AppError):
                acquire(release, Path(folder), SaveOptions(overwrite=True), threading.Event(), client=FakeClient(package[:-1]))
            self.assertEqual(path.read_bytes(), b"old")

    def test_cancellation_before_commit_preserves_existing(self):
        _, release, _, package = sample()
        with tempfile.TemporaryDirectory() as folder:
            cancel = threading.Event()
            path = Path(folder) / (release.stem + ".bin")
            path.write_bytes(b"old")
            def emit(kind, value):
                if kind == "progress":
                    cancel.set()
            with self.assertRaises(Cancelled):
                acquire(release, Path(folder), SaveOptions(overwrite=True), cancel, emit, FakeClient(package))
            self.assertEqual(path.read_bytes(), b"old")

    def test_optional_save_failure_is_partial_success(self):
        _, release, image, package = sample()
        with tempfile.TemporaryDirectory() as folder:
            real_write = atomic_write
            def save(path, content, overwrite=False, **kwargs):
                if path.suffix == ".xota":
                    raise AppError("save", "failed")
                real_write(path, content, overwrite, **kwargs)
            with patch("licorice.service.atomic_write", side_effect=save):
                result = acquire(release, Path(folder), SaveOptions(xota=True), threading.Event(), client=FakeClient(package))
            self.assertEqual(result.path.read_bytes(), image)
            self.assertEqual(len(result.warnings), 1)


class NetworkTests(unittest.TestCase):
    def test_reads_shared_history_json_and_revalidates_its_official_firmware_link(self):
        from licorice import network
        manifest, release, _, _ = sample()
        payload = {"schema": 1, "updated_at": "2026-12-18T00:00:00Z", "releases": [
            {"device_id": "x4pro", "channel_id": "licorice", "version": release.version, "manifest": manifest["data"]},
            {"device_id": "x4pro", "channel_id": "licorice", "version": "bad", "manifest": {**manifest["data"], "download_url": "https://attacker.example/file.xota"}}
        ]}
        requested = {}
        class HistoryResponse(Response):
            def geturl(self):
                return f"https://{network.HISTORY_API_HOST}/history/releases?device=x4pro&channel=licorice"
        class Opener:
            def open(self, request, timeout):
                requested["request"] = request
                requested["timeout"] = timeout
                return HistoryResponse(json.dumps(payload).encode("utf-8"))
        with patch("licorice.network.build_opener", return_value=Opener()):
            records = Client().check_collected_history(threading.Event(), X4_PRO, CHANNELS["licorice"])
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].version, release.version)
        self.assertEqual(records[0].url, release.url)
        self.assertEqual(requested["request"].get_header("Origin"), network.HISTORY_PAGE_ORIGIN)
        self.assertIn("/history/releases?device=x4pro&channel=licorice", requested["request"].full_url)

    def test_download_rejects_host_outside_device_allowlist_before_io(self):
        _, release, _, _ = sample()
        forged = replace(release, url="https://attacker.example/firmware/fake.xota")
        with self.assertRaises(AppError):
            Client().download(forged, threading.Event(), lambda *_: None)

    def test_x4_classic_licorice_query_uses_legacy_licorice_model(self):
        payload, _, _, _ = sample()
        payload["data"]["download_url"] = payload["data"]["download_url"].replace(
            "ESP32S3_X4_TL_Licorice", X4_CLASSIC.licorice_model).replace("x4pro", "x4classic")
        client = Client()
        with patch.object(client, "open", return_value=Response(json.dumps(payload).encode())) as opened:
            client.check(threading.Event(), X4_CLASSIC)
        self.assertIn("device_type=ESP32S3_X4_CLA_Licorice", opened.call_args.args[0])

    def test_xota_metadata_checks_bare_device_type_and_panel(self):
        _, release, _, package = sample()
        extracted, info = extract_xota(package, release)
        self.assertEqual(info["device_type"], "ESP32S3_X4_TL")
        self.assertEqual(info["package_variant"], "Licorice")
        self.assertTrue(extracted)

    def test_x4_classic_xota_metadata_matches_selected_device(self):
        _, release, image, _ = sample()
        payload = {"code": 0, "data": {
            "version": release.version,
            "download_url": "https://" + X4_CLASSIC.file_host +
                "/firmware/encrypted/ESP32S3_X4_CLA_Licorice/test/ota_type_1/classic.xota",
            "size": len(image) + 202, "plain_size": len(image),
            "plain_sha256": hashlib.sha256(image).hexdigest(),
            "ota_type": 1, "ota_format": "encrypted_v1"}}
        classic_release = Release.parse(payload, X4_CLASSIC)
        meta = bytearray(182)
        struct.pack_into("<I", meta, 0, len(image))
        meta[4:36] = hashlib.sha256(image).digest()
        meta[36] = 1
        meta[38:46] = b"26111202"
        meta[70:84] = b"ESP32S3_X4_CLA"
        meta[94:102] = b"Licorice"
        iv = bytes(range(16))
        enc = Cipher(algorithms.AES(derive_key(1)), modes.CTR(iv)).encryptor()
        package = b"XOTA" + iv + enc.update(bytes(meta) + image) + enc.finalize()
        extracted, info = extract_xota(package, classic_release)
        self.assertEqual(extracted, image)
        self.assertEqual(info["device_type"], "ESP32S3_X4_CLA")
        self.assertEqual(info["package_variant"], "Licorice")

    def test_query_contains_empty_id_and_no_real_device_identity(self):
        payload, release, _, _ = sample()
        client = Client()
        with patch.object(client, "open", return_value=Response(json.dumps(payload).encode())) as opened:
            result = client.check(threading.Event())
        query_url = opened.call_args.args[0]
        self.assertIn("device_id=&", query_url)
        self.assertIn("current_version=V0.0.0", query_url)
        self.assertIn("device_type=ESP32S3_X4_TL_Licorice", query_url)
        self.assertEqual(result.version, release.version)

    def test_xtos_channel_requests_ota_type_zero(self):
        payload, _, _, _ = sample()
        payload["data"]["download_url"] = payload["data"]["download_url"].replace("ESP32S3_X4_TL_Licorice", "ESP32S3_X4_TL_SSD1677").replace("ota_type_1", "ota_type_0")
        payload["data"]["ota_type"] = 0
        client = Client()
        with patch.object(client, "open", return_value=Response(json.dumps(payload).encode())) as opened:
            release = client.check(threading.Event(), X4_PRO, CHANNELS["xtos"])
        self.assertIn("ota_type=0", opened.call_args.args[0])
        self.assertIn("device_type=ESP32S3_X4_TL_SSD1677", opened.call_args.args[0])
        self.assertEqual(release.channel.id, "xtos")

    def test_receive_limit_and_short_read(self):
        client = Client()
        for data, expected in [(b"12345", 4), (b"12", 4)]:
            with patch.object(client, "open", return_value=Response(data)), self.assertRaises(AppError):
                client._read("https://test", "test", 4, threading.Event(), expected=expected)

    def test_declared_size_mismatch(self):
        client = Client()
        with patch.object(client, "open", return_value=Response(b"1234", {"Content-Length": "5"})), self.assertRaises(AppError):
            client._read("https://test", "test", 4, threading.Event(), expected=4)

    def test_retry_is_bounded(self):
        client = Client()
        with patch.object(client, "open", side_effect=URLError("offline")) as opened, \
                patch.object(threading.Event, "wait", return_value=False), self.assertRaises(AppError):
            client.check(threading.Event())
        self.assertEqual(opened.call_count, 2)

    def test_already_cancelled_performs_no_network_io(self):
        cancel = threading.Event()
        cancel.set()
        client = Client()
        with patch.object(client, "open") as opened, self.assertRaises(Cancelled):
            client.check(cancel)
        opened.assert_not_called()


if __name__ == "__main__":
    unittest.main()
