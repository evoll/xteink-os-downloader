"""Device definitions and strict interpretation of vendor update manifests."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import re
from urllib.parse import unquote, urlsplit

from .i18n import tr


class AppError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class Cancelled(AppError):
    def __init__(self):
        super().__init__("cancelled", tr("処理を中止しました。"))


@dataclass(frozen=True)
class Channel:
    id: str
    name: str
    ota_type: int
    filename_tag: str
    filename_suffix: str


CHANNELS = {
    "licorice": Channel("licorice", "Licorice EN (Global)", 1, "Licorice", "EN"),
    "xtos": Channel("xtos", "XT/XTOS (Global)", 0, "XTOS", "Global"),
}
DEFAULT_CHANNEL = "licorice"


@dataclass(frozen=True)
class Device:
    id: str
    name: str
    # Query-string device_type required by the vendor API (includes panel).
    model: str
    # Legacy Licorice API model; the generic panel model above is used by XT/XTOS.
    licorice_model: str
    # Decrypted XOTA metadata [70:94]: bare ESP-IDF device_type.
    image_device: str
    # Decrypted XOTA metadata [94:118]: panel/controller, not Licorice.
    package_variant: str
    esp_chip: int
    max_image: int
    filename_tag: str
    distribution_tag: str
    api_host: str = "api-prod.xteink.cc"
    file_host: str = "fw.cdn-xteink.com"
    file_hosts: tuple[str, ...] = ("fw.cdn-xteink.com", "overseas-static-file.oss-ap-southeast-1.aliyuncs.com",
                                   "overseas-cdn-file.xteink.com")
    ota_type: int = 1  # Legacy default; selected Channel determines the actual OTA type.


X4_PRO = Device("x4pro", "X4 Pro", "ESP32S3_X4_TL_SSD1677",
                "ESP32S3_X4_TL_Licorice", "ESP32S3_X4_TL", "SSD1677", 9, 0x7E0000, "X4Pro", "X4PRO")
# Query-string device_type includes the controller suffix. The decrypted
# XOTA metadata stores the bare device type and panel as separate fields.
X4_CLASSIC = Device("x4classic", "X4 Classic", "ESP32S3_X4_CLA_SSD1677",
                    "ESP32S3_X4_CLA_Licorice", "ESP32S3_X4_CLA", "SSD1677", 9, 0x7E0000, "X4Classic", "X4CLA")
DEVICES = {device.id: device for device in (X4_PRO, X4_CLASSIC)}


def validate_url(url: str, host: str) -> None:
    try:
        if not isinstance(url, str) or any(ord(char) < 32 or ord(char) == 127 for char in url):
            raise ValueError("url")
        url.encode("utf-8")
        parsed = urlsplit(url)
        valid = (parsed.scheme == "https" and parsed.hostname == host
                 and parsed.port in (None, 443) and not parsed.username
                 and not parsed.password and not parsed.fragment)
    except (ValueError, TypeError):
        valid = False
    if not valid:
        raise AppError("source", tr("対応する公式HTTPS配布先ではありません。配布情報を再確認してください。"))


@dataclass(frozen=True)
class Release:
    device: Device
    version: str
    url: str
    size: int
    plain_size: int
    sha256: str
    changelog: str
    uploaded: str
    checked: str
    ota_type: int
    channel: Channel = CHANNELS[DEFAULT_CHANNEL]
    reference: bool = False

    @property
    def stem(self) -> str:
        return f"XT_{self.channel.filename_tag}_{self.version}_{self.device.filename_tag}_{self.channel.filename_suffix}"

    @classmethod
    def parse(cls, payload: object, device: Device = X4_PRO,
              channel: Channel = CHANNELS[DEFAULT_CHANNEL]) -> Release | None:
        if not isinstance(payload, dict) or type(payload.get("code")) is not int or payload["code"] != 0:
            raise AppError("api", tr("公式APIが正常な配布情報を返しませんでした。後ほど再確認してください。"))
        if "data" not in payload:
            raise AppError("api", tr("API応答に配布情報の項目がありません。"))
        data = payload["data"]
        if data is None:
            if str(payload.get("message", "")).lower().strip() in {
                "no update available", "no update available."}:
                return None
            raise AppError("api", tr("配布情報が空でした。応答の意味を確認できません。"))
        try:
            version = data["version"]
            if not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,47}", version):
                raise ValueError("version")
            url = data["download_url"]
            parsed_url = urlsplit(url)
            if parsed_url.scheme != "https" or parsed_url.hostname not in device.file_hosts:
                raise ValueError("host")
            validate_url(url, parsed_url.hostname)
            path = unquote(parsed_url.path)
            # Do not pin filename tags: stock and regional Global releases use
            # different naming conventions, while the path still identifies
            # the model and OTA channel unambiguously.
            api_model = device.licorice_model if channel.id == "licorice" else device.model
            if (f"/firmware/encrypted/{api_model}/" not in path
                    or f"/ota_type_{channel.ota_type}/" not in path
                    or not path.endswith(".xota")):
                raise ValueError("target")
            size, plain_size, ota = data["size"], data["plain_size"], data["ota_type"]
            if (type(size) is not int or type(plain_size) is not int
                    or not 256 <= plain_size <= device.max_image or size != plain_size + 202
                    or type(ota) is not int or ota != channel.ota_type
                    or data["ota_format"] != "encrypted_v1"):
                raise ValueError("format")
            digest = data["plain_sha256"]
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
                raise ValueError("sha256")
            # The current vendor API's checksum.sha256 describes the PLAINTEXT.
            # Optional fields: JSON null means "absent", not a malformed manifest.
            alternate = (data.get("checksum") or {}).get("sha256")
            if alternate and alternate.lower() != digest.lower():
                raise ValueError("checksum conflict")
            changelog = data.get("change_log")
            uploaded = data.get("upload_time")
            changelog = "" if changelog is None else changelog
            uploaded = "" if uploaded is None else uploaded
            if not isinstance(changelog, str) or not isinstance(uploaded, str):
                raise ValueError("text")
            changelog.encode("utf-8")
            uploaded.encode("utf-8")
        except AppError:
            raise
        except (KeyError, ValueError, TypeError, AttributeError):
            raise AppError("manifest", tr("選択した機種とチャンネルの配布情報を検証できません。未対応の形式または情報の不一致です。")) from None
        return cls(device, version, url, size, plain_size, digest.lower(), changelog,
                   uploaded, datetime.now(timezone.utc).isoformat(), ota, channel)
