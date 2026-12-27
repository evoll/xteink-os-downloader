"""Read the bundled, link-only Global archive. All entries remain untrusted."""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

from .core import AppError, CHANNELS, DEVICES, Release, validate_url


def parse_reference(entry: object) -> Release | None:
    try:
        if not isinstance(entry, dict):
            return None
        device = DEVICES[entry["device_id"]]
        channel = CHANNELS[entry["channel_id"]]
        version, url, sha = entry["version"], entry["url"], entry["sha256"]
        if not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,47}", version):
            return None
        if not isinstance(sha, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", sha):
            return None
        parsed = urlsplit(url)
        if parsed.hostname not in device.file_hosts or parsed.query:
            return None
        validate_url(url, parsed.hostname)
        path = unquote(parsed.path)
        model = device.licorice_model if channel.id == "licorice" else device.model
        if not re.fullmatch(r"/firmware/encrypted/" + re.escape(model) +
                            r"/[0-9a-fA-F-]{36}/ota_type_" + str(channel.ota_type) +
                            r"/[^/]+\.xota", path):
            return None
        if version.lower().removeprefix("v") not in path.rsplit("/", 1)[-1].lower():
            return None
        note, uploaded = entry.get("changelog", ""), entry.get("uploaded", "")
        if not isinstance(note, str) or not isinstance(uploaded, str):
            return None
        # The archive has no size manifest. The XOTA header supplies the size
        # after decryption, and the published plaintext SHA-256 is mandatory.
        return Release(device, version, url, 0, 0, sha.lower(), note[:10000],
                       uploaded[:128], "", channel.ota_type, channel, True)
    except (KeyError, TypeError, ValueError, AppError):
        return None


def load_global_history() -> list[Release]:
    path = (Path(sys._MEIPASS) / "global-history.json" if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parent.parent / "web" / "global-history.json")
    try:
        if path.stat().st_size > 1_000_000:
            return []
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("schema") != 1 or not isinstance(payload.get("entries"), list):
            return []
        seen, result = set(), []
        for entry in payload["entries"][:200]:
            release = parse_reference(entry)
            if release:
                key = (release.device.id, release.channel.id, release.version)
                if key not in seen:
                    seen.add(key)
                    result.append(release)
        return result
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        return []
