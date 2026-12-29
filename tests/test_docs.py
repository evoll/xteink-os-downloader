"""Documentation, packaging and profile regression checks."""
from html.parser import HTMLParser
from pathlib import Path
import re
import unittest
from urllib.parse import urlsplit, unquote

from licorice.core import DEVICES
from tools.build import DOCUMENTATION_FILES, package_tag
from licorice import __version__

ROOT = Path(__file__).resolve().parents[1]


class ManualParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.language = None
        self.links = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "html":
            self.language = values.get("lang")
        self.links.extend(values[key] for key in ("href", "src") if key in values)


class DocumentationTests(unittest.TestCase):
    def test_manual_languages_and_local_assets(self):
        for relative, language in (("index.html", "en"), ("en/index.html", "en"),
                                   ("ru/index.html", "ru"), ("ja/index.html", "ja")):
            path = ROOT / "docs" / relative
            parser = ManualParser()
            parser.feed(path.read_text(encoding="utf-8"))
            self.assertEqual(parser.language, language)
            for link in parser.links:
                parsed = urlsplit(link)
                if not parsed.scheme and not parsed.netloc and parsed.path:
                    self.assertTrue((path.parent / unquote(parsed.path)).is_file(), (relative, link))
        self.assertEqual((ROOT / "docs/images/app-icon.png").read_bytes(),
                         (ROOT / "web/assets/icon-192.png").read_bytes())

    def test_readmes_and_portable_documentation(self):
        self.assertEqual(set(DOCUMENTATION_FILES), {"README.txt", "LICENSE", "THIRD_PARTY_NOTICES.md", "BUG_AUDIT.md"})
        for name in DOCUMENTATION_FILES:
            self.assertTrue((ROOT / name).is_file(), name)
        self.assertNotIn("README.ja.md", {path.name for path in ROOT.iterdir()})
        for name in ("README.md", "README.RU.md", "README.JA.md"):
            contents = (ROOT / name).read_text(encoding="utf-8")
            self.assertGreater(len(contents), 3000)
            for relative in re.findall(r"\]\(([^)]+)\)", contents):
                if not urlsplit(relative).scheme:
                    self.assertTrue((ROOT / relative).is_file(), (name, relative))

    def test_device_profile_values_match_runtime(self):
        for device_id, filename in (("x4pro", "x4-pro-profile.md"),
                                    ("x4classic", "x4-classic-profile.md")):
            device = DEVICES[device_id]
            text = (ROOT / "docs" / filename).read_text(encoding="utf-8")
            for value in (device.id, device.model, device.licorice_model, device.image_device,
                          device.package_variant, device.filename_tag, device.distribution_tag,
                          hex(device.max_image)):
                self.assertIn(value, text)
            self.assertIn("Licorice", text)

    def test_license_retains_original_and_fork_notices(self):
        license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("Copyright (c) 2026 evoll", license_text)
        self.assertNotIn("miya-bee", license_text)
        upstream = (ROOT / "licenses/miya-bee-MIT.txt").read_text(encoding="utf-8")
        self.assertIn("Copyright (c) 2026 miya-bee", upstream)
        self.assertIn("Permission is hereby granted", upstream)

    def test_package_tag(self):
        self.assertEqual(package_tag(), f"v{__version__}")
        tag = f"v{__version__.removesuffix('-dev')}-dev.11.1"
        self.assertEqual(package_tag(tag), tag)
        with self.assertRaises(ValueError):
            package_tag("../bad")
