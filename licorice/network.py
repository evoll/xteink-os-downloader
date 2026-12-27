"""Bounded HTTPS I/O with validated redirects; no account or device identifier."""
from __future__ import annotations

import json
from http.client import HTTPException
import socket
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import __version__
from .core import AppError, Cancelled, Channel, Device, Release, X4_PRO, CHANNELS, DEFAULT_CHANNEL, validate_url
from .i18n import tr

HISTORY_API_HOST = "crs-proxy.awg-home.ru"
HISTORY_PAGE_ORIGIN = "https://evoll.github.io"
HISTORY_RESPONSE_LIMIT = 2 * 1024 * 1024


def check_cancel(cancel: threading.Event) -> None:
    if cancel.is_set():
        raise Cancelled()


class ValidatedRedirect(HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = {hosts} if isinstance(hosts, str) else set(hosts)

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        host = urlsplit(newurl).hostname
        if host not in self.hosts:
            raise AppError("source", tr("対応する公式HTTPS配布先ではありません。配布情報を再確認してください。"))
        validate_url(newurl, host)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Client:
    timeout = 15
    attempts = 2

    def open(self, url, hosts):
        allowed_hosts = {hosts} if isinstance(hosts, str) else set(hosts)
        parts = urlsplit(url)
        if parts.hostname not in allowed_hosts:
            raise AppError("source", tr("対応する公式HTTPS配布先ではありません。配布情報を再確認してください。"))
        validate_url(url, parts.hostname)
        escaped = urlunsplit(parts._replace(path=quote(parts.path, safe="/%:@")))
        request = Request(escaped, headers={"User-Agent": f"LicoriceENDownloader/{__version__}",
                                            "Accept-Encoding": "identity"})
        return build_opener(ValidatedRedirect(allowed_hosts)).open(request, timeout=self.timeout)

    def _read(self, url, host, limit, cancel, progress=None, expected=None) -> bytes:
        deadline = time.monotonic() + 180
        def checkpoint():
            check_cancel(cancel)
            if time.monotonic() >= deadline:
                raise AppError("timeout", tr("転送に時間がかかりすぎています。接続を確認して再試行してください。"))
        for attempt in range(self.attempts):
            checkpoint()
            try:
                with self.open(url, host) as response:
                    checkpoint()
                    if response.status != 200:
                        raise AppError("network", tr("公式配布先が正常な応答を返しませんでした。"))
                    if expected is not None and response.headers.get("Content-Length"):
                        if int(response.headers["Content-Length"]) != expected:
                            raise AppError("size", tr("配布先が示す転送サイズと照会結果が一致しません。再確認してください。"))
                    chunks, total = [], 0
                    while True:
                        checkpoint()
                        # HTTPResponse.read(n) may keep waiting for n bytes while
                        # a slow server trickles data. read1 returns after one
                        # buffered/socket read, allowing cancel/deadline checks.
                        block = response.read1(min(65536, limit + 1 - total))
                        checkpoint()
                        if not block:
                            break
                        chunks.append(block)
                        total += len(block)
                        if total > limit:
                            raise AppError("size", tr("受信データが許容サイズを超えています。"))
                        if progress:
                            progress(total, expected or 0)
                    if expected is not None and total != expected:
                        raise AppError("size", tr("ダウンロードが途中で切れました。もう一度お試しください。"))
                    check_cancel(cancel)
                    return b"".join(chunks)
            except HTTPError as exc:
                exc.close()
                check_cancel(cancel)
                if exc.code in (408, 429, 500, 502, 503, 504) and attempt + 1 < self.attempts:
                    pass
                else:
                    raise AppError("http", tr("公式配布先への接続に失敗しました（HTTP {code}）。配布情報を再確認してください。", code=exc.code)) from None
            except (URLError, TimeoutError, socket.timeout, ConnectionError, OSError, HTTPException):
                check_cancel(cancel)
                if attempt + 1 == self.attempts:
                    raise AppError("network", tr("通信に失敗しました。インターネット接続を確認して再試行してください。")) from None
            except ValueError:
                raise AppError("network", tr("配布先の応答ヘッダーが不正です。")) from None
            if cancel.wait(1):
                raise Cancelled()
        raise AppError("network", tr("通信を完了できませんでした。"))

    def check(self, cancel, device: Device = X4_PRO,
              channel: Channel = CHANNELS[DEFAULT_CHANNEL]) -> Release | None:
        api_model = device.licorice_model if channel.id == "licorice" else device.model
        query = urlencode({"device_type": api_model, "current_version": "V0.0.0",
                           "device_id": "", "ota_type": channel.ota_type, "lng": "en"})
        data = self._read(f"https://{device.api_host}/api/v1/check-update?{query}",
                          device.api_host, 256 * 1024, cancel)
        try:
            payload = json.loads(data)
        except (ValueError, UnicodeError, RecursionError):
            raise AppError("api", tr("公式APIの応答をJSONとして読み取れません。")) from None
        return Release.parse(payload, device, channel)

    def check_collected_history(self, cancel, device: Device, channel: Channel) -> list[Release]:
        """Read metadata links from the project's shared history; never fetch firmware files here."""
        check_cancel(cancel)
        query = urlencode({"device": device.id, "channel": channel.id})
        url = f"https://{HISTORY_API_HOST}/history/releases?{query}"
        try:
            request = Request(url, headers={"User-Agent": f"LicoriceENDownloader/{__version__}",
                                            "Accept": "application/json", "Origin": HISTORY_PAGE_ORIGIN})
            with build_opener(ValidatedRedirect(HISTORY_API_HOST)).open(request, timeout=self.timeout) as response:
                check_cancel(cancel)
                final = urlsplit(response.geturl())
                if final.scheme != "https" or final.hostname != HISTORY_API_HOST or final.port not in (None, 443) or final.path != "/history/releases":
                    raise AppError("history", tr("Общий архив прошивок вернул недопустимый адрес."))
                if response.status != 200:
                    raise AppError("history", tr("Общий архив ссылок временно недоступен."))
                data = response.read(HISTORY_RESPONSE_LIMIT + 1)
                if len(data) > HISTORY_RESPONSE_LIMIT:
                    raise AppError("history", tr("Общий архив ссылок превышает допустимый размер."))
        except AppError:
            raise
        except HTTPError as exc:
            exc.close()
            check_cancel(cancel)
            raise AppError("history", tr("Общий архив ссылок временно недоступен.")) from None
        except (URLError, TimeoutError, socket.timeout, ConnectionError, OSError, HTTPException):
            check_cancel(cancel)
            raise AppError("history", tr("Не удалось получить общий архив ссылок.")) from None
        check_cancel(cancel)
        try:
            payload = json.loads(data)
        except (ValueError, UnicodeError, RecursionError):
            raise AppError("history", tr("Общий архив ссылок вернул некорректные данные.")) from None
        if not isinstance(payload, dict) or payload.get("schema") != 1 or not isinstance(payload.get("releases"), list) or len(payload["releases"]) > 50:
            raise AppError("history", tr("Общий архив ссылок вернул неподдерживаемые данные."))
        releases = []
        for item in payload["releases"]:
            if not isinstance(item, dict) or item.get("device_id") != device.id or item.get("channel_id") != channel.id:
                continue
            manifest = item.get("manifest")
            if not isinstance(manifest, dict) or manifest.get("version") != item.get("version"):
                continue
            try:
                release = Release.parse({"code": 0, "data": manifest}, device, channel)
            except AppError:
                continue
            if release:
                releases.append(release)
        return releases

    def download(self, release: Release, cancel, progress) -> bytes:
        host = urlsplit(release.url).hostname
        if host not in release.device.file_hosts:
            raise AppError("source", tr("対応する公式HTTPS配布先ではありません。配布情報を再確認してください。"))
        return self._read(release.url, release.device.file_hosts, release.size or release.device.max_image + 202, cancel, progress, expected=release.size or None)

    def download_archived(self, package, cancel, progress) -> bytes:
        """Fetch one validated raw image from XT-Cloud's full-package archive."""
        from .archive import ARCHIVE_FILE_HOSTS
        return self._read(package.url, ARCHIVE_FILE_HOSTS, package.size, cancel,
                          progress, expected=package.size)
