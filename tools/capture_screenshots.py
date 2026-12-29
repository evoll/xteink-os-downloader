"""Capture the actual Windows Tk window using bundled archive metadata.

No live network request or firmware download is performed. The visible archive
labels and descriptions come from the project's validated historical catalog.
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import sys
import tempfile
import time
import tkinter as tk

from PIL import ImageGrab

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from licorice.gui import Application


def capture(root: tk.Tk, path: Path) -> None:
    user32 = ctypes.windll.user32
    user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetAncestor.restype = wintypes.HWND
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL
    hwnd = user32.GetAncestor(root.winfo_id(), 2)
    if not hwnd:
        raise RuntimeError("Cannot locate the application window")
    # Force the native top-level window entirely onto the primary monitor:
    # Tk geometry alone can leave a hosted Windows desktop clipped at the right.
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.SetWindowPos.restype = wintypes.BOOL
    sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    if not user32.SetWindowPos(hwnd, wintypes.HWND(-1), 8, 8, min(1120, sw-16),
                               min(900, sh-48), 0x0040):
        raise RuntimeError("Cannot fit window to the primary monitor")
    root.update()
    time.sleep(0.5)
    root.update()
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        raise RuntimeError("Cannot determine the application window rectangle")
    box = (rect.left, rect.top, rect.right, rect.bottom)
    # Desktop capture avoids PrintWindow's client-area offset on hosted runners.
    def visibly_rendered(img):
        colors = img.resize((80, 60)).getdata()
        green = sum(1 for r,g,b in colors if 10 <= r <= 65 and 40 <= g <= 100 and 20 <= b <= 80 and g > r)
        pale = sum(1 for r,g,b in colors if min(r,g,b) > 180)
        edge = list(img.crop((img.width-12, 0, img.width, img.height)).getdata())
        edge += list(img.crop((0, img.height-12, img.width, img.height)).getdata())
        black = sum(1 for r,g,b in edge if max(r,g,b) < 8)
        return green > 80 and pale > 1000 and black < len(edge) * 0.1
    dwm_rect = wintypes.RECT()
    if ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(dwm_rect), ctypes.sizeof(dwm_rect)) == 0:
        box = (dwm_rect.left, dwm_rect.top, dwm_rect.right, dwm_rect.bottom)
    image = ImageGrab.grab(bbox=box).convert("RGB")
    if not visibly_rendered(image):
        image = ImageGrab.grab(window=hwnd).convert("RGB")
    if image.width < 600 or image.height < 500 or not visibly_rendered(image):
        raise RuntimeError(f"The desktop screenshot does not contain a complete rendered application window: {box}")
    image.save(path, optimize=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != "win32":
        raise SystemExit("Run this screenshot tool on a Windows desktop.")
    args.output.mkdir(parents=True, exist_ok=True)
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    for language in ("en", "ru", "ja"):
        os.environ["LICORICE_LANG"] = language
        with tempfile.TemporaryDirectory() as folder:
            root = tk.Tk()
            app = Application(root, Path(folder), auto_check=False)
            try:
                width = min(1120, root.winfo_screenwidth() - 48)
                height = min(880, root.winfo_screenheight() - 100)
                root.minsize(0, 0)
                root.geometry(f"{width}x{height}+16+16")
                app._refresh_version_choices()
                release = next(item for item in app.global_history
                               if item.device.id == "x4pro" and item.channel.id == "licorice")
                app._show_release(release)
                app._version_changed()
                root.attributes("-topmost", True)
                root.lift()
                root.update()
                time.sleep(0.6)
                root.update()
                capture(root, args.output / f"main-{language}.png")
            finally:
                app.close()


if __name__ == "__main__":
    main()
