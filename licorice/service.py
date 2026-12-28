"""GUI-independent download, verification and saving workflow."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import hashlib
from pathlib import Path
import tempfile
import threading
from urllib.parse import urlsplit, urlunsplit

from . import APP_NAME, __version__
from .core import AppError, Release
from .archive import ArchivedPackage
from .firmware import extract_archived_app, extract_xota
from .network import Client, check_cancel
from .storage import atomic_write
from .i18n import tr


@dataclass(frozen=True)
class SaveOptions:
    xota: bool = False
    metadata: bool = False
    overwrite: bool = False
    approved_overwrites: frozenset[str] | None = None
    full_image: bool = False
    raw_xota: bool = False

    def may_overwrite(self, path: Path) -> bool:
        return self.overwrite and (self.approved_overwrites is None or path.name in self.approved_overwrites)


@dataclass
class DownloadResult:
    path: Path
    verification: dict
    warnings: list[str]


def output_paths(release: Release, directory: Path, options: SaveOptions) -> list[Path]:
    stem = release.stem + ("_FULL" if options.full_image and isinstance(release, ArchivedPackage) else "")
    if options.raw_xota:
        return [directory / (stem + ".xota")]
    extensions = [".bin"]
    if options.xota and not isinstance(release, ArchivedPackage):
        extensions.append(".xota")
    if options.metadata:
        extensions.append(".json")
    return [directory / (stem + ext) for ext in extensions]


def acquire(release: Release, directory: Path, options: SaveOptions,
            cancel: threading.Event, emit=lambda kind, data: None,
            client: Client | None = None) -> DownloadResult:
    check_cancel(cancel)
    if options.raw_xota and (options.full_image or isinstance(release, ArchivedPackage)):
        raise AppError("source", tr("XOTAの配布情報がありません。"))
    if options.full_image and not isinstance(release, ArchivedPackage):
        raise AppError("full-image", tr("Для этой версии не опубликован полный flash-образ."))
    targets = output_paths(release, directory, options)
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=directory):
            pass
    except OSError:
        raise AppError("save", tr("保存先に書き込めません。別のフォルダを選んでください。")) from None
    if any(path.exists() and not options.may_overwrite(path) for path in targets):
        raise AppError("exists", tr("同名ファイルがあります。保存先と上書きの指定を確認してください。"))
    emit("stage", tr("公式配布先からダウンロードしています…"))
    client = client or Client()
    package = (client.download_archived(release, cancel,
                   lambda current, total: emit("progress", (current, total)))
               if isinstance(release, ArchivedPackage) else
               client.download(release, cancel,
                   lambda current, total: emit("progress", (current, total))))
    check_cancel(cancel)
    if isinstance(release, ArchivedPackage):
        emit("stage", tr("公式アーカイブの全体イメージを検証しています…"))
        source_digest = hashlib.sha256(package).hexdigest()
        if release.checksum_sha256 and source_digest != release.checksum_sha256:
            raise AppError("hash", tr("公式アーカイブのSHA-256とダウンロード内容が一致しません。"))
        app_image, verification = extract_archived_app(package, release.device.esp_chip,
                                                       release.device.max_image)
        digest = hashlib.sha256(app_image).hexdigest()
        image = package if options.full_image else app_image
        verification.update({"plain_sha256": digest, "source_sha256": release.checksum_sha256,
                             "source_checksum_published": bool(release.checksum_sha256),
                             "archive_sha256": source_digest,
                             "full_image_sha256": source_digest,
                             "saved_full_image": options.full_image,
                             "verification_scope": tr("全体イメージの構成、ブートローダー、app0パーティション、チップID、XOR、アプリ末尾SHA-256")})
    else:
        emit("stage", tr("XOTAを復号・抽出し、BINを検証しています…"))
        image, verification = extract_xota(package, release)
    check_cancel(cancel)
    if options.raw_xota:
        atomic_write(targets[0], package, options.may_overwrite(targets[0]), cancel=cancel)
        verification.update({"saved_raw_xota": True, "xota_sha256": hashlib.sha256(package).hexdigest()})
        return DownloadResult(targets[0], verification, [])
    emit("stage", tr("検証済みBINを保存しています…"))
    # Cancellation before commit leaves the previous BIN intact. Once committed,
    # finish the optional writes and report success rather than 'cancelled'.
    atomic_write(targets[0], image, options.may_overwrite(targets[0]), cancel=cancel)
    warnings = []
    if options.xota and not isinstance(release, ArchivedPackage):
        try:
            path = directory / (release.stem + ".xota")
            atomic_write(path, package, options.may_overwrite(path))
        except AppError:
            warnings.append(tr("元のXOTAを追加保存できませんでした。BINは保存済みです。"))
    if options.metadata:
        parsed = urlsplit(release.url)
        payload = {"schema_version": 1, "app": APP_NAME, "app_version": __version__,
                   "device": release.device.id, "distribution": release.channel.id, "channel": release.channel.name, "version": release.version,
                   "source": urlunsplit(parsed._replace(query="", fragment="")),
                   "checked_at": release.checked, "upload_time_original": release.uploaded,
                   "saved_at": datetime.now(timezone.utc).isoformat(),
                   "xota_size": release.size if not isinstance(release, ArchivedPackage) else None,
                   "plain_size": release.plain_size or len(image),
                   "verification": verification, "change_log": release.changelog}
        try:
            path = directory / (release.stem + ("_FULL" if options.full_image and isinstance(release, ArchivedPackage) else "") + ".json")
            atomic_write(path, json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"), options.may_overwrite(path))
        except AppError:
            warnings.append(tr("取得情報JSONを追加保存できませんでした。BINは保存済みです。"))
    return DownloadResult(targets[0], verification, warnings)
