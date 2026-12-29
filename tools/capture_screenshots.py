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
import subprocess
import shutil

from PIL import ImageGrab

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from licorice import APP_NAME, __version__


def capture(hwnd, path: Path) -> None:
    user32 = ctypes.windll.user32
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL
    # Force the native top-level window entirely onto the primary monitor:
    # Tk geometry alone can leave a hosted Windows desktop clipped at the right.
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.SetWindowPos.restype = wintypes.BOOL
    sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    if not user32.SetWindowPos(hwnd, wintypes.HWND(-1), 8, 8, min(1120, sw-16),
                               min(900, sh-48), 0x0040):
        raise RuntimeError("Cannot fit window to the primary monitor")
    time.sleep(1.0)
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


def find_window(process):
    user32 = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    for _ in range(120):
        handles = []
        @callback_type
        def visit(hwnd, _):
            title = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, title, len(title))
            if user32.IsWindowVisible(hwnd) and title.value == f"{APP_NAME}  v{__version__}":
                handles.append(hwnd)
            return True
        user32.EnumWindows(visit, 0)
        if len(handles) == 1:
            time.sleep(0.8)
            return handles[0]
        if process.poll() is not None:
            raise RuntimeError(f"Portable executable exited: {process.returncode}")
        time.sleep(0.5)
    raise RuntimeError("Cannot locate the portable executable window")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--exe", type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != "win32":
        raise SystemExit("Run this screenshot tool on a Windows desktop.")
    args.output.mkdir(parents=True, exist_ok=True)
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    for language in ("en", "ru", "ja"):
        with tempfile.TemporaryDirectory() as folder:
            executable = Path(folder) / "XteinkOSDownloader.exe"
            shutil.copy2(args.exe, executable)
            process = subprocess.Popen([str(executable), "--documentation-preview"],
                                       cwd=folder, env={**os.environ, "LICORICE_LANG": language})
            hwnd = None
            try:
                hwnd = find_window(process)
                capture(hwnd, args.output / f"main-{language}.png")
            finally:
                if hwnd:
                    ctypes.windll.user32.PostMessageW(wintypes.HWND(hwnd), 0x0010, 0, 0)
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == "__main__":
    main()
