import unittest
import json
from urllib.parse import urlsplit, parse_qs

from licorice.archive import ArchivedPackage, MODEL_CODES, _enrich_descriptions, get_history
from licorice.core import AppError, X4_CLASSIC, X4_PRO


def archive_payload(device=X4_PRO, **overrides):
    code = MODEL_CODES[device.id]
    tag = "X4PRO" if device.id == "x4pro" else "X4CLA"
    item = {
        "id": "test-id", "firmware_type": "xtos_licorice", "firmware_type_name": "XT Licorice",
        "version": "26102901", "release_channel": "public", "file_size": 6_512_448,
        "download_url": f"https://fw.cdn-xteink.com/admin_uploads/firmware/full/202611/05/id/XT-Licorice-{tag}_full-ABC123.bin",
        "released_at_ts": 1_790_165_567, "checksum_sha256": None, "change_log": None,
    }
    item.update(overrides)
    return {"success": True, "data": {"model": {"model_code": code}, "items": [item], "total": 1}}


class ArchiveTests(unittest.TestCase):
    def test_history_request_is_model_scoped_and_bounded(self):
        class FakeClient:
            def __init__(self):
                self.requests = []

            def _read(self, url, host, limit, cancel):
                self.requests.append((url, host, limit, cancel))
                if "firmware-announcements" in url:
                    return json.dumps({"success": True, "data": {"model": {"model_code": "ESP32S3_X4_TL"}, "items": []}}).encode("utf-8")
                return json.dumps(archive_payload()).encode("utf-8")

        client = FakeClient()
        marker = object()
        items = get_history(client, marker, X4_PRO)
        self.assertEqual(len(items), 1)
        self.assertEqual(len(client.requests), 2)
        history_url, history_host, history_limit, history_cancel = client.requests[0]
        history_parsed = urlsplit(history_url)
        self.assertEqual(history_parsed.path, "/api/v2/public/firmware/full-packages/history")
        self.assertEqual(parse_qs(history_parsed.query), {
            "model_code": ["ESP32S3_X4_TL"], "lang": ["en"], "limit": ["50"]
        })
        self.assertEqual(history_host, "api-prod.xteink.cc")
        self.assertEqual(history_limit, 256 * 1024)
        self.assertIs(history_cancel, marker)
        url, host, limit, cancel = client.requests[1]
        parsed = urlsplit(url)
        self.assertEqual(host, "api-prod.xteink.cc")
        self.assertEqual(parsed.path, "/api/v2/public/firmware-announcements/timeline")
        self.assertEqual(parse_qs(parsed.query), {
            "model_code": ["ESP32S3_X4_TL"], "lang": ["en"], "page": ["1"], "page_size": ["20"]
        })
        self.assertEqual(limit, 512 * 1024)
        self.assertIs(cancel, marker)

    def test_announcement_notes_match_archive_version_and_strip_html(self):
        package, = ArchivedPackage.parse_history(
            archive_payload(X4_CLASSIC, version="Licorice 20261124", firmware_type="xtos",
                            firmware_type_name="XT", file_size=6_608_864,
                            download_url="https://overseas-cdn-file.xteink.com/admin_uploads/firmware/full/202611/24/id/Licorice-X4CLA_full-ABC123.bin"),
            X4_CLASSIC)
        notes = {"success": True, "data": {"model": {"model_code": "ESP32S3_X4_CLA"}, "items": [{
            "version": "20261124", "blocks": [{"title": "Display", "body": "<div>Refresh&nbsp;mode<br>reduced flicker &amp; ghosting</div>"}]
        }]}}
        enriched, = _enrich_descriptions([package], notes)
        self.assertIn("Display:", enriched.changelog)
        self.assertIn("Refresh mode", enriched.changelog)
        self.assertNotIn("<div>", enriched.changelog)

    def test_announcement_model_mismatch_does_not_add_description(self):
        package, = ArchivedPackage.parse_history(archive_payload(), X4_PRO)
        notes = {"success": True, "data": {"model": {"model_code": "ESP32S3_X4_CLA"}, "items": []}}
        self.assertEqual(_enrich_descriptions([package], notes)[0].changelog, "")

    def test_unsupported_device_has_no_archive_request(self):
        class FakeClient:
            def _read(self, *args):
                raise AssertionError("must not request an unsupported model")

        from dataclasses import replace
        other = replace(X4_PRO, id="unsupported")
        self.assertEqual(get_history(FakeClient(), None, other), [])

    def test_parses_public_raw_package_without_claiming_vendor_checksum(self):
        package, = ArchivedPackage.parse_history(archive_payload(), X4_PRO)
        self.assertEqual((package.version, package.firmware_type, package.size),
                         ("26102901", "xtos_licorice", 6_512_448))
        self.assertEqual(package.checksum_sha256, "")
        self.assertEqual(package.plain_size, package.size - 0x10000)
        self.assertTrue(package.filename.endswith(".bin"))

    def test_accepts_classic_archive_identity(self):
        package, = ArchivedPackage.parse_history(
            archive_payload(X4_CLASSIC, version="Licorice 20261124", firmware_type="xtos",
                            firmware_type_name="XT", file_size=6_608_864,
                            download_url="https://overseas-cdn-file.xteink.com/admin_uploads/firmware/full/202611/24/id/Licorice-X4CLA_full-ABC123.bin"),
            X4_CLASSIC)
        self.assertEqual(package.device, X4_CLASSIC)
        self.assertEqual(package.channel.id, "licorice")

    def test_rejects_mismatched_model(self):
        with self.assertRaises(AppError):
            ArchivedPackage.parse_history(archive_payload(), X4_CLASSIC)

    def test_rejects_untrusted_host_and_wrong_device_filename(self):
        for changes in (
            {"download_url": "https://attacker.example/file.bin"},
            {"download_url": "https://overseas-cdn-file.xteink.com/admin_uploads/firmware/full/id/X4CLA-full-ABC123.bin"},
        ):
            with self.subTest(changes=changes), self.assertRaises(AppError):
                ArchivedPackage.parse_history(archive_payload(**changes), X4_PRO)

    def test_rejects_oversized_history_and_invalid_size(self):
        payload = archive_payload()
        payload["data"]["items"] *= 51
        with self.assertRaises(AppError):
            ArchivedPackage.parse_history(payload, X4_PRO)
        with self.assertRaises(AppError):
            ArchivedPackage.parse_history(archive_payload(file_size=True), X4_PRO)


if __name__ == "__main__":
    unittest.main()
