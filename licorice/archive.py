"""Read the limited official full-package history exposed by XT-Cloud.

This catalog is separate from the encrypted OTA manifest API. Its records point
to raw ESP application images and must not be passed to the XOTA decryptor.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from urllib.parse import unquote, urlsplit
import json
import re
from html import unescape
from html.parser import HTMLParser

from .core import AppError, Cancelled, Device, X4_CLASSIC, X4_PRO, validate_url
from .i18n import tr
from .network import Client
from .core import CHANNELS
from datetime import datetime, timezone
import hashlib

ARCHIVE_API_HOST = "api-prod.xteink.cc"
ARCHIVE_FILE_HOSTS = ("fw.cdn-xteink.com", "overseas-cdn-file.xteink.com")
MODEL_CODES = {X4_PRO.id: "ESP32S3_X4_TL", X4_CLASSIC.id: "ESP32S3_X4_CLA"}
FILENAME_TAGS = {X4_PRO.id: "X4PRO", X4_CLASSIC.id: "X4CLA"}
MAX_ARCHIVE_ITEMS = 50
ANNOUNCEMENT_PAGE_SIZE = 20
MAX_ANNOUNCEMENTS_BYTES = 512 * 1024
ARCHIVE_APP_OFFSET = 0x10000


@dataclass(frozen=True)
class ArchivedPackage:
    device: Device
    version: str
    firmware_type: str
    firmware_type_name: str
    url: str
    size: int
    release_channel: str
    released_at_ts: int
    checksum_sha256: str = ""
    changelog: str = ""
    checked: str = ""
    kind: str = "archive"

    @property
    def channel(self):
        licorice_name = re.match(r"^(?:XT[ _-]+)?Licorice(?:[ _-]|$)", self.filename, re.I)
        return CHANNELS["xtos" if self.firmware_type == "xtos" and not licorice_name else "licorice"]

    @property
    def plain_size(self):
        return self.size - ARCHIVE_APP_OFFSET

    @property
    def sha256(self):
        return self.checksum_sha256

    @property
    def uploaded(self):
        return datetime.fromtimestamp(self.released_at_ts, timezone.utc).isoformat() if self.released_at_ts else ""

    @property
    def stem(self):
        return f"XT_ARCHIVE_{self.version}_{self.device.filename_tag}_{self.channel.filename_suffix}"

    @property
    def filename(self) -> str:
        return unquote(urlsplit(self.url).path.rsplit("/", 1)[-1])

    @classmethod
    def parse_history(cls, payload: object, device: Device) -> list[ArchivedPackage]:
        """Validate API history records and return only known X4 S3 packages."""
        expected_model = MODEL_CODES.get(device.id)
        if not expected_model:
            return []
        try:
            data = payload["data"]
            if payload.get("success") is not True or data["model"]["model_code"] != expected_model:
                raise ValueError("model")
            records = data["items"]
            if not isinstance(records, list) or len(records) > MAX_ARCHIVE_ITEMS:
                raise ValueError("items")
            parsed = []
            seen = set()
            for record in records:
                version = record["version"]
                firmware_type = record["firmware_type"]
                label = record["firmware_type_name"]
                url = record["download_url"]
                size = record["file_size"]
                channel = record["release_channel"]
                released_at_ts = record.get("released_at_ts") or 0
                if (not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,47}", version)
                        or not isinstance(firmware_type, str) or firmware_type not in {"xtos", "xtos_licorice"}
                        or not isinstance(label, str) or not isinstance(channel, str) or channel != "public"
                        or type(size) is not int or not ARCHIVE_APP_OFFSET + 256 <= size <= device.max_image
                        or type(released_at_ts) is not int
                        or not 0 <= released_at_ts <= 4_102_444_800):
                    raise ValueError("fields")
                parts = urlsplit(url)
                if parts.hostname not in ARCHIVE_FILE_HOSTS:
                    raise ValueError("file host")
                validate_url(url, parts.hostname)
                path = unquote(parts.path)
                filename = path.rsplit("/", 1)[-1]
                if (parts.query or not path.startswith("/admin_uploads/firmware/full/")
                        or not filename.endswith(".bin")
                        or FILENAME_TAGS[device.id] not in filename.upper()
                        or "_full-" not in filename):
                    raise ValueError("file target")
                checksum = record.get("checksum_sha256") or ""
                if checksum and (not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", checksum)):
                    raise ValueError("checksum")
                key = (version, url)
                if key in seen:
                    continue
                seen.add(key)
                changelog = record.get("change_log") or ""
                if not isinstance(changelog, str) or len(changelog) > 10_000:
                    raise ValueError("changelog")
                parsed.append(cls(device, version, firmware_type, label, url, size, channel,
                                  released_at_ts, checksum.lower(),
                                  changelog,
                                  datetime.now(timezone.utc).isoformat()))
            return parsed
        except AppError:
            raise
        except (KeyError, TypeError, ValueError, AttributeError):
            raise AppError("archive", tr("公式アーカイブの配布情報を検証できません。")) from None


class _PlainText(HTMLParser):
    """Turn vendor HTML changelog blocks into safe, readable plain text."""
    _BLOCKS = {"p", "div", "li", "br", "h1", "h2", "h3", "section"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self._BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self._BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(data)


def _plain_text(value: str) -> str:
    parser = _PlainText()
    try:
        parser.feed(value)
        parser.close()
        text = unescape("".join(parser.parts))
    except (ValueError, RecursionError):
        text = re.sub(r"<[^>]*>", " ", unescape(value))
    text = text.replace("\xa0", " ")
    return re.sub(r"[ \t]+", " ", re.sub(r"\n[ \t]*\n+", "\n", text)).strip()[:10_000]


def _version_keys(value: str) -> set[str]:
    """Return only exact numeric version tokens; never infer by release date."""
    return {token for token in re.findall(r"(?<![A-Za-z0-9])\d{6,10}(?![A-Za-z0-9])", value)}


def _announcement_description(item: object) -> tuple[set[str], str] | None:
    if not isinstance(item, dict) or not isinstance(item.get("version"), str):
        return None
    keys = _version_keys(item["version"])
    blocks = item.get("blocks")
    if not isinstance(blocks, list):
        return None
    lines = []
    for block in blocks[:30]:
        if not isinstance(block, dict):
            continue
        title = block.get("title", "")
        body = block.get("body", "")
        if isinstance(title, str):
            keys.update(_version_keys(title))
        if not isinstance(body, str):
            continue
        text = _plain_text(body)
        if text:
            label = _plain_text(title) if isinstance(title, str) else ""
            if label.isdigit():
                label = ""
            lines.append(f"{label}: {text}" if label and label not in text[:len(label) + 2] else text)
    description = "\n".join(lines)[:10_000]
    return (keys, description) if description else None


def _enrich_descriptions(packages: list[ArchivedPackage], payload: object) -> list[ArchivedPackage]:
    try:
        data = payload["data"]
        model_code = MODEL_CODES.get(packages[0].device.id) if packages else None
        if payload.get("success") is not True or data["model"]["model_code"] != model_code:
            return packages
        items = data["items"]
        if not isinstance(items, list) or len(items) > ANNOUNCEMENT_PAGE_SIZE:
            return packages
        announcements = [entry for raw in items if (entry := _announcement_description(raw))]
        enriched = []
        for package in packages:
            if package.changelog:
                enriched.append(package)
                continue
            keys = _version_keys(package.version)
            description = next((note for note_keys, note in announcements if keys & note_keys), "")
            enriched.append(replace(package, changelog=description))
        return enriched
    except (KeyError, TypeError, ValueError, AttributeError):
        return packages


def get_history(client: Client, cancel, device: Device) -> list[ArchivedPackage]:
    """Fetch one model's archived full packages over validated HTTPS."""
    model = MODEL_CODES.get(device.id)
    if not model:
        return []
    from urllib.parse import urlencode
    query = urlencode({"model_code": model, "lang": "en", "limit": MAX_ARCHIVE_ITEMS})
    raw = client._read(f"https://{ARCHIVE_API_HOST}/api/v2/public/firmware/full-packages/history?{query}",
                       ARCHIVE_API_HOST, 256 * 1024, cancel)
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeError, RecursionError):
        raise AppError("archive", tr("公式アーカイブの応答をJSONとして読み取れません。")) from None
    packages = ArchivedPackage.parse_history(payload, device)
    note_query = urlencode({"model_code": model, "lang": "en", "page": "1",
                            "page_size": ANNOUNCEMENT_PAGE_SIZE})
    note_url = f"https://{ARCHIVE_API_HOST}/api/v2/public/firmware-announcements/timeline?{note_query}"
    try:
        notes_raw = client._read(note_url, ARCHIVE_API_HOST, MAX_ANNOUNCEMENTS_BYTES, cancel)
        notes_payload = json.loads(notes_raw)
    except Cancelled:
        raise
    except AppError:
        return packages
    except (ValueError, UnicodeError, RecursionError):
        return packages
    return _enrich_descriptions(packages, notes_payload)
