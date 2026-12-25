"""Package the same static files deployed by the GitHub Pages workflow."""
import hashlib
from pathlib import Path
import sys
import zipfile

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from licorice import __version__


def main():
    dist = BASE / "dist"
    dist.mkdir(exist_ok=True)
    target = dist / f"XteinkOSDownloader-v{__version__}-web.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for directory, prefix in ((BASE / "web", Path()), (BASE / "docs", Path("manual"))):
            for source in sorted(directory.rglob("*")):
                if source.is_file():
                    archive.write(source, prefix / source.relative_to(directory))
        archive.writestr(".nojekyll", "")
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_suffix(".zip.sha256").write_text(f"{digest}  {target.name}\n", encoding="ascii")
    print(target)


if __name__ == "__main__":
    main()
