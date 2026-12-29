"""Reproducible Windows portable packaging; publication is handled by CI."""
from __future__ import annotations

import argparse
import re
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import zipfile

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from licorice import __version__


DOCUMENTATION_FILES = ("README.txt", "LICENSE", "THIRD_PARTY_NOTICES.md", "BUG_AUDIT.md")


def package_tag(tag: str | None = None) -> str:
    """Preserve the unique CI prerelease tag in the artifact name."""
    default = f"v{__version__}"
    if tag is None:
        return default
    if tag == default or re.fullmatch(re.escape(default.removesuffix("-dev")) + r"-dev\.\d+\.\d+", tag):
        return tag
    raise ValueError(f"Invalid package tag: {tag}")


def copy_package_licenses(package, destination):
    dist = importlib.metadata.distribution(package)
    count = 0
    for entry in dist.files or []:
        if "license" in str(entry).lower() and dist.locate_file(entry).is_file():
            source = dist.locate_file(entry)
            # Preserve license path structure; avoid flattening same-name files.
            relative = Path(*entry.parts[1:]) if ".dist-info" in entry.parts[0] else Path(*entry.parts)
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            count += 1
    if count == 0:
        raise RuntimeError(f"{package}: license files not found")


def make_windows_icon(source: Path, destination: Path) -> None:
    """Build the Windows icon from the shared web artwork."""
    from PIL import Image
    sizes = [(256,256),(128,128),(64,64),(48,48),(32,32),(24,24),(16,16)]
    with Image.open(source) as icon:
        icon.convert("RGBA").save(destination, format="ICO", sizes=sizes)
    with Image.open(destination) as icon:
        if icon.ico.sizes() != set(sizes):
            raise RuntimeError("The Windows icon is missing required sizes")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--release-tag")
    parser.add_argument("--capture-docs", action="store_true")
    args = parser.parse_args()
    tag = package_tag(args.release_tag)
    if sys.platform != "win32":
        raise SystemExit("Run this build on Windows.")
    if sysconfig.get_platform().lower() != "win-amd64":
        raise SystemExit("Use Windows x64 Python.")
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], cwd=BASE, check=True)
    dist, build = BASE / "dist", BASE / "build"
    build.mkdir(exist_ok=True)
    dist.mkdir(exist_ok=True)
    # The same source artwork is used by Windows and the Web Edition.
    icon_path = build / "xteink-os-downloader.ico"
    make_windows_icon(BASE / "web" / "assets" / "icon.png", icon_path)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed",
                    "--add-data", str(BASE / "web" / "global-history.json") + ";.",
                    "--add-data", str(BASE / "web" / "assets" / "icon-48.png") + ";branding",
                    "--add-data", str(BASE / "web" / "favicon.png") + ";branding",
                    "--icon", str(icon_path), "--name", "XteinkOSDownloader", "--distpath", str(dist / "exe"),
                    "--workpath", str(build / "pyinstaller"), "--specpath", str(build), str(BASE / "main.py")],
                   cwd=BASE, check=True)
    if args.capture_docs:
        subprocess.run([sys.executable, str(BASE / "tools/capture_screenshots.py"), "--exe",
                        str(dist / "exe/XteinkOSDownloader.exe"), "--output", str(BASE / "docs/images")], check=True)
    # A fresh staging directory prevents settings/logs/FW from leaking into ZIPs.
    with tempfile.TemporaryDirectory(prefix="package-", dir=build) as temporary:
        stage = Path(temporary) / "XteinkOSDownloader"
        stage.mkdir()
        shutil.copy2(dist / "exe" / "XteinkOSDownloader.exe", stage)
        for name in DOCUMENTATION_FILES:
            shutil.copy2(BASE / name, stage)
        shutil.copytree(BASE / "docs", stage / "docs")
        shutil.copytree(BASE / "licenses", stage / "licenses")
        copy_package_licenses("cryptography", stage / "licenses" / "cryptography")
        copy_package_licenses("pyinstaller", stage / "licenses" / "pyinstaller")
        python_license = Path(sys.base_prefix) / "LICENSE.txt"
        if not python_license.is_file():
            raise RuntimeError("Python LICENSE.txt not found")
        shutil.copy2(python_license, stage / "licenses" / "Python-LICENSE.txt")
        for name in ("tcl8.6", "tk8.6"):
            candidates = [Path(sys.base_prefix) / "tcl" / name / "license.terms",
                          Path(sys.base_prefix) / "tcl" / name / "license.txt"]
            if name == "tcl8.6":
                import tkinter
                interpreter = tkinter.Tcl()
                if interpreter.call("info", "patchlevel") == "8.6.12":
                    candidates.append(BASE / "licenses" / "tcl8.6.12-license.terms")
            source = next((p for p in candidates if p.is_file()), None)
            if source is None:
                raise RuntimeError(f"{name} license not found")
            shutil.copy2(source, stage / "licenses" / f"{name}-license.terms")
        info = {"app_version": __version__, "python": sys.version, "platform": platform.platform(),
                "cryptography": importlib.metadata.version("cryptography"),
                "pyinstaller": importlib.metadata.version("pyinstaller"), "release_tag": tag, "development_build": "-dev" in tag}
        (stage / "BUILD_INFO.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        zip_path = dist / f"XteinkOSDownloader-{tag}-windows-x64.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for source in sorted(stage.rglob("*")):
                if source.is_file():
                    archive.write(source, source.relative_to(stage.parent))
        digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
        zip_path.with_suffix(".zip.sha256").write_text(f"{digest}  {zip_path.name}\n", encoding="ascii")
        print(zip_path)
        print(digest)


if __name__ == "__main__":
    main()
