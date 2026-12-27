"""Offline checks for the link-only Global snapshot."""
from dataclasses import replace
import json
from pathlib import Path
import unittest

from licorice.core import AppError
from licorice.firmware import extract_xota
from licorice.global_history import load_global_history, parse_reference
from test_workflow import sample

CATALOG = Path(__file__).resolve().parent.parent / "web" / "global-history.json"


class GlobalHistoryTests(unittest.TestCase):
    def test_all_entries_are_valid_unique_and_scoped(self):
        data = json.loads(CATALOG.read_text(encoding="utf-8"))
        releases = load_global_history()
        self.assertEqual(len(releases), len(data["entries"]))
        keys = {(r.device.id, r.channel.id, r.version) for r in releases}
        self.assertEqual(len(keys), len(releases))
        self.assertTrue(all(r.reference and r.size >= 458 and r.plain_size == r.size - 202 for r in releases))
        self.assertIn(("x4classic", "licorice", "20261124"), keys)
        self.assertIn(("x4pro", "xtos", "V7.6.8"), keys)

    def test_rejects_mismatched_target_and_untrusted_links(self):
        entry = json.loads(CATALOG.read_text(encoding="utf-8"))["entries"][0]
        for change in ({"device_id": "x4classic"}, {"channel_id": "xtos"},
                       {"version": "wrong"}, {"sha256": "0"},
                       {"url": "https://evil.example/firmware/test.xota"},
                       {"url": entry["url"] + "?redirect=evil"}):
            self.assertIsNone(parse_reference({**entry, **change}))

    def test_reference_still_checks_hash_and_target(self):
        _, release, image, package = sample()
        reference = replace(release, size=0, plain_size=0, reference=True)
        self.assertEqual(extract_xota(package, reference)[0], image)
        with self.assertRaises(AppError):
            extract_xota(package, replace(reference, sha256="0" * 64))
        with self.assertRaises(AppError):
            extract_xota(package[:-1], reference)
