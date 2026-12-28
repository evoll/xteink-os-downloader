"""Check the shared project artwork and packaging input."""
import json
from pathlib import Path
import struct
import tempfile
import unittest

from tools.build import make_windows_icon

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


class BrandingTests(unittest.TestCase):
    def test_png_assets_and_manifest(self):
        expected = {"assets/icon.png": 512, "assets/icon-192.png": 192,
                    "assets/icon-48.png": 48, "favicon.png": 32}
        for path, size in expected.items():
            with self.subTest(path=path):
                data = (WEB / path).read_bytes()
                self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", data[16:24]), (size, size))
        manifest = json.loads((WEB / "manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual({item["src"]: item["sizes"] for item in manifest["icons"]},
                         {"./assets/icon-192.png": "192x192", "./assets/icon.png": "512x512"})
        html = (WEB / "index.html").read_text(encoding="utf-8")
        for path in ("assets/icon-48.png", "assets/icon-192.png", "favicon.png"):
            self.assertIn(path, html)

    def test_windows_ico_contains_all_sizes(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is only required for Windows packaging")
        with tempfile.TemporaryDirectory() as folder:
            ico_path = Path(folder) / "app.ico"
            make_windows_icon(WEB / "assets" / "icon.png", ico_path)
            with Image.open(ico_path) as ico:
                self.assertEqual(ico.ico.sizes(), {(s,s) for s in (16,24,32,48,64,128,256)})
                for size in ico.ico.sizes():
                    rgba = ico.ico.getimage(size).convert("RGBA")
                    self.assertLessEqual(rgba.getpixel((0,0))[3], 3)
                    self.assertGreaterEqual(rgba.getpixel((size[0]//2,size[1]//2))[3], 245)
