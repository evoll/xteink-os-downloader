"""Check portable ZIP layout, version metadata and the SHA-256 sidecar."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

def verify(path: Path):
    checksum = path.with_suffix(".zip.sha256").read_text(encoding="ascii").strip()
    assert checksum == f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}"
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        prefix = "XteinkOSDownloader/"
        assert all(n.startswith(prefix) for n in archive.namelist())
        paths = {n[len(prefix):] for n in archive.namelist()}
        root = {n for n in paths if "/" not in n}
        assert root == {"XteinkOSDownloader.exe", "BUILD_INFO.json", "README.txt",
                        "BUG_AUDIT.md", "LICENSE", "THIRD_PARTY_NOTICES.md"}, root
        assert {n.split("/")[0] for n in paths if "/" in n} == {"docs", "licenses"}
        required = {"docs/index.html", "docs/ru/index.html", "docs/ja/index.html",
                    "docs/en/index.html", "docs/x4-pro-profile.md", "docs/x4-classic-profile.md",
                    "docs/manual.css", "docs/images/app-icon.png", "docs/images/main-en.png",
                    "docs/images/main-ru.png", "docs/images/main-ja.png", "licenses/miya-bee-MIT.txt"}
        assert required <= paths, required - paths
        info = json.loads(archive.read(prefix + "BUILD_INFO.json"))
        assert path.name == f"XteinkOSDownloader-{info['release_tag']}-windows-x64.zip"
        assert info["development_build"] == ("-dev" in info["release_tag"])
        assert "miya-bee" not in archive.read(prefix + "LICENSE").decode()
        assert "Copyright (c) 2026 miya-bee" in archive.read(prefix + "licenses/miya-bee-MIT.txt").decode()
        print(info)
        print("Portable package layout and checksum verified:", path.name)

if __name__ == "__main__":
    verify(Path(sys.argv[1]))
