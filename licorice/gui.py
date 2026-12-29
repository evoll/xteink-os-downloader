"""Japanese / English desktop UI. Only the main thread touches Tk widgets."""
from __future__ import annotations

from datetime import datetime
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import platform
import queue
import re
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk
import webbrowser

from . import APP_NAME, __version__
from . import i18n
from .core import AppError, Cancelled, DEVICES, CHANNELS, DEFAULT_CHANNEL, Release
from .archive import ArchivedPackage, get_history
from .global_history import load_global_history
from .i18n import tr
from .network import Client
from .service import SaveOptions, acquire, output_paths
from .storage import Settings, app_directory, load_release_history, save_release_history


class Application:
    def __init__(self, root: tk.Tk, base: Path | None = None, auto_check: bool = True):
        self.root, self.base = root, base or app_directory()
        # Load-time warnings use the auto language: a settings file that
        # cannot be read also falls back to language "auto".
        i18n.set_language("auto")
        self.settings, warning = Settings.load(self.base)
        i18n.set_language(self.settings.language)
        self.font = i18n.font_family()
        self.release = None
        self.latest_version = None
        self.release_history = {}
        self.global_history = load_global_history()
        self.shared_history = {}
        self.archive_history = {}
        self.full_history = {}
        self.shared_release_keys = set()
        self.release_options = {}
        self.download_mode = "app"
        self.saved_path = None
        self.busy = False
        self.closing = False
        self.report = tr("まだ処理を実行していません。")
        self.events = queue.Queue()
        self.cancel = threading.Event()
        self.worker = None
        self.startup_timers = []
        self._wheel_delta = 0
        self._load_release_history()
        self.logger = logging.getLogger(f"licorice.{id(self)}")
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False
        self.logger.addHandler(logging.NullHandler())
        try:
            (self.base / "logs").mkdir(exist_ok=True)
            handler = RotatingFileHandler(self.base / "logs" / "app.log", maxBytes=262144,
                                          backupCount=2, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
            self.logger.addHandler(handler)
        except OSError:
            warning = (warning + "\n" if warning else "") + tr("ログを保存できません。アプリフォルダの書き込み権限を確認してください。")
        self._build()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.poll_timer = self.root.after(80, self._poll)
        if warning:
            self.startup_timers.append(self.root.after(200, lambda: messagebox.showwarning(tr("設定・保存の確認"), warning, parent=root)))
        if auto_check:
            self.startup_timers.append(self.root.after(350, self.check))

    def _build(self):
        root = self.root
        root.title(f"{APP_NAME}  v{__version__}")
        self.brand_icon = None
        self.window_icons = ()
        try:
            if getattr(sys, "frozen", False):
                brand_dir = Path(sys._MEIPASS) / "branding"
                header_path, favicon_path = brand_dir / "icon-48.png", brand_dir / "favicon.png"
            else:
                web_dir = Path(__file__).resolve().parent.parent / "web"
                header_path, favicon_path = web_dir / "assets" / "icon-48.png", web_dir / "favicon.png"
            self.brand_icon = tk.PhotoImage(master=root, file=str(header_path))
            small_icon = tk.PhotoImage(master=root, file=str(favicon_path))
            self.window_icons = (self.brand_icon, small_icon, small_icon.subsample(2))
            root.iconphoto(True, *self.window_icons)
        except (tk.TclError, OSError):
            # Missing optional artwork must never stop the application.
            self.brand_icon = None
            self.window_icons = ()
            self.logger.warning("Application icon could not be loaded")
        root.configure(background="#f2f5f1")
        # Tk scales point-sized fonts with Windows DPI, but geometry is pixels.
        # Scale the initial geometry too, so action buttons remain visible.
        scale = max(1.0, float(root.tk.call("tk", "scaling")) / (96 / 72))
        max_width, max_height = root.winfo_screenwidth() - 80, root.winfo_screenheight() - 100
        root.minsize(min(max_width, round(790 * scale)), min(max_height, round(730 * scale)))
        try:
            geometry = self.settings.geometry
            if geometry == "920x830":
                geometry = f"{min(max_width, round(920 * scale))}x{min(max_height, round(830 * scale))}"
            else:
                dimensions = re.match(r"(\d+)x(\d+)(.*)", geometry)
                if dimensions:
                    geometry = f"{min(max_width, int(dimensions[1]))}x{min(max_height, int(dimensions[2]))}{dimensions[3]}"
            root.geometry(geometry)
            root.update_idletasks()
            if (root.winfo_x() < -20 or root.winfo_y() < -20
                    or root.winfo_x() > root.winfo_screenwidth() - 120
                    or root.winfo_y() > root.winfo_screenheight() - 120):
                root.geometry("920x830+60+40")
        except tk.TclError:
            root.geometry("920x830")
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", font=(self.font, 10), background="#f2f5f1", foreground="#20372b")
        style.configure("Card.TFrame", background="#ffffff")
        style.configure("Card.TLabel", background="#ffffff")
        style.configure("Muted.TLabel", foreground="#5a6b61", background="#ffffff")
        style.configure("Heading.TLabel", font=(self.font, 12, "bold"), background="#ffffff")
        style.configure("Version.TLabel", font=(self.font, 24, "bold"), background="#ffffff")
        style.configure("TButton", padding=(12, 7))
        style.configure("Accent.TButton", background="#286148", foreground="#ffffff", padding=(16, 9))
        style.map("Accent.TButton", background=[("disabled", "#b9c5bd"), ("active", "#1b4c36")])
        # ttk's clam theme defaults readonly combobox fields to grey.
        # Keep enabled selectors white while preserving the readonly state.
        style.configure("TCombobox", fieldbackground="#ffffff", background="#ffffff",
                        foreground="#20372b", arrowcolor="#20372b")
        style.map("TCombobox",
                  fieldbackground=[("disabled", "#e4e9e5"), ("readonly", "#ffffff")],
                  background=[("disabled", "#e4e9e5"), ("active", "#eaf2ec"), ("readonly", "#ffffff")],
                  foreground=[("disabled", "#86938a"), ("readonly", "#20372b")],
                  selectbackground=[("readonly", "#ffffff")],
                  selectforeground=[("readonly", "#20372b")])
        root.option_add("*TCombobox*Listbox.background", "#ffffff")
        root.option_add("*TCombobox*Listbox.foreground", "#20372b")
        root.option_add("*TCombobox*Listbox.selectBackground", "#dcece0")
        root.option_add("*TCombobox*Listbox.selectForeground", "#20372b")
        style.configure("TProgressbar", background="#377e5b", troughcolor="#e6ece6", borderwidth=0)
        header = tk.Frame(root, bg="#193c2c", padx=28, pady=18)
        header.pack(fill="x")
        brand = tk.Frame(header, bg="#193c2c")
        brand.pack(fill="x")
        if self.brand_icon is not None:
            tk.Label(brand, image=self.brand_icon, bg="#193c2c").pack(side="left", padx=(0, 10))
        tk.Label(brand, text=APP_NAME, bg="#193c2c", fg="#ffffff",
                 font=(self.font, 21, "bold")).pack(side="left")
        self.subtitle = tk.Label(header, text=tr("Licorice EN版を取得して、検証済みBINとして保存  /  アプリ v{version}", version=__version__),
                 bg="#193c2c", fg="#c7ded0", font=(self.font, 10), anchor="w", justify="left")
        self.subtitle.pack(anchor="w", pady=(5, 0))
        # Primary actions stay outside the scrolling content. Small displays
        # and high DPI must never hide Download / Cancel / Settings / Manual.
        actions = ttk.Frame(root, padding=(24, 10, 24, 16))
        actions.pack(side="bottom", fill="x")
        viewport = ttk.Frame(root)
        viewport.pack(fill="both", expand=True)
        self.content_canvas = tk.Canvas(viewport, background="#f2f5f1", highlightthickness=0, borderwidth=0)
        scrollbar = ttk.Scrollbar(viewport, orient="vertical", command=self.content_canvas.yview)
        scrollbar.pack(side="right", fill="y")
        self.content_canvas.pack(side="left", fill="both", expand=True)
        self.content_canvas.configure(yscrollcommand=scrollbar.set)
        self.content_body = body = ttk.Frame(self.content_canvas, padding=(24, 16))
        self.content_window = self.content_canvas.create_window((0, 0), window=body, anchor="nw")
        body.bind("<Configure>", self._fit_body)
        self.content_canvas.bind("<Configure>", self._fit_body)
        root.bind("<MouseWheel>", self._scroll_body, add="+")

        tabs = ttk.Frame(body)
        tabs.pack(fill="x", pady=(0, 10))
        self.app_tab_button = ttk.Button(tabs, text=tr("アプリBIN"), command=lambda: self._set_download_mode("app"))
        self.app_tab_button.pack(side="left")
        self.full_tab_button = ttk.Button(tabs, text=tr("フルflashイメージ"), command=lambda: self._set_download_mode("full"))
        self.full_tab_button.pack(side="left", padx=(8, 0))
        self.app_tab_button.configure(style="Accent.TButton")

        card = ttk.Frame(body, style="Card.TFrame", padding=18)
        card.pack(fill="x")
        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill="x")
        self.source_heading = ttk.Label(row, text=tr("公式APIが案内する配布FW"), style="Heading.TLabel")
        self.source_heading.pack(side="left")
        self.check_button = ttk.Button(row, text=tr("再確認"), command=self.check)
        self.check_button.pack(side="right")
        self.device_labels = {key: tr(device.name) for key, device in DEVICES.items()}
        device_row = ttk.Frame(card, style="Card.TFrame")
        device_row.pack(fill="x", pady=(8, 2))
        ttk.Label(device_row, text=tr("デバイス"), style="Muted.TLabel").pack(side="left")
        self.device_var = tk.StringVar(value=self.device_labels.get(self.settings.device_id, self.device_labels["x4pro"]))
        self.device_box = ttk.Combobox(device_row, textvariable=self.device_var,
            values=list(self.device_labels.values()), state="readonly", width=24)
        self.device_box.pack(side="left", padx=(10, 0))
        self.device_box.bind("<<ComboboxSelected>>", self._device_changed)
        self.channel_labels = {key: tr(channel.name) for key, channel in CHANNELS.items()}
        channel_row = ttk.Frame(card, style="Card.TFrame")
        channel_row.pack(fill="x", pady=(6, 2))
        ttk.Label(channel_row, text=tr("ファームウェアチャンネル"), style="Muted.TLabel").pack(side="left")
        self.channel_var = tk.StringVar(value=self.channel_labels.get(self.settings.channel_id, self.channel_labels[DEFAULT_CHANNEL]))
        self.channel_box = ttk.Combobox(channel_row, textvariable=self.channel_var,
            values=list(self.channel_labels.values()), state="readonly", width=24)
        self.channel_box.pack(side="left", padx=(10, 0))
        self.channel_box.bind("<<ComboboxSelected>>", self._channel_changed)
        version_row = ttk.Frame(card, style="Card.TFrame")
        version_row.pack(fill="x", pady=(6, 2))
        ttk.Label(version_row, text=tr("ファームウェアバージョン"), style="Muted.TLabel").pack(side="left")
        self.version_var = tk.StringVar(value=tr("配布情報を未確認"))
        self.version_box = ttk.Combobox(version_row, textvariable=self.version_var,
            values=(), state="readonly", width=32)
        self.version_box.pack(side="left", padx=(10, 0))
        self.version_box.bind("<<ComboboxSelected>>", self._version_changed)
        self._refresh_version_choices()
        self.release_var = tk.StringVar(value=self._target_label())
        ttk.Label(card, textvariable=self.release_var, style="Muted.TLabel").pack(anchor="w")
        self.time_var = tk.StringVar(value=tr("確認日時：—"))
        ttk.Label(card, textvariable=self.time_var, style="Muted.TLabel").pack(anchor="w", pady=(3, 0))

        changelog_card = ttk.Frame(body, style="Card.TFrame", padding=(18, 12))
        changelog_card.pack(fill="both", expand=True, pady=(12, 0))
        ttk.Label(changelog_card, text=tr("配布元の更新内容（原文）"), style="Heading.TLabel").pack(anchor="w")
        self.changelog = scrolledtext.ScrolledText(changelog_card, height=3, wrap="word", relief="flat",
                                                  font=(self.font, 10), background="#ffffff",
                                                  foreground="#34493c", borderwidth=0, padx=2, pady=6)
        self.changelog.pack(fill="both", expand=True)
        self._set_changelog(tr("配布情報の取得後に表示します。"))

        saving = ttk.Frame(body, style="Card.TFrame", padding=(18, 12))
        saving.pack(fill="x", pady=(12, 0))
        ttk.Label(saving, text=tr("保存先"), style="Heading.TLabel").pack(anchor="w")
        row = ttk.Frame(saving, style="Card.TFrame")
        row.pack(fill="x", pady=(5, 0))
        self.destination_var = tk.StringVar(value=self._destination_display())
        self.destination_entry = ttk.Entry(row, textvariable=self.destination_var, state="readonly")
        self.destination_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.choose_button = ttk.Button(row, text=tr("変更…"), command=self.choose_destination)
        self.choose_button.pack(side="right")
        self.filename_var = tk.StringVar(value=tr("保存するファイル：配布情報の取得後に表示"))
        ttk.Label(saving, textvariable=self.filename_var, style="Muted.TLabel").pack(anchor="w", pady=(5, 0))

        self.status_var = tk.StringVar(value=tr("配布情報を確認してください。"))
        self.status_label = ttk.Label(actions, textvariable=self.status_var, wraplength=820)
        self.status_label.pack(anchor="w", pady=(0, 7))
        self.progress = ttk.Progressbar(actions, mode="determinate", maximum=100)
        self.progress.pack(fill="x")
        controls = ttk.Frame(actions)
        controls.pack(fill="x", pady=(12, 0))
        self.download_button = ttk.Button(controls, text=tr("BINをダウンロード"), style="Accent.TButton", command=self.download, state="disabled")
        self.download_button.pack(side="left")
        # A regular compact button avoids the native menubutton's extra
        # indicator space and draws the chevron centered in the accent color.
        style.configure("DownloadArrow.TButton", background="#286148", foreground="#ffffff",
                        padding=(5, 9), anchor="center")
        style.map("DownloadArrow.TButton", foreground=[("disabled", "#ffffff")],
                  background=[("disabled", "#b9c5bd"), ("active", "#1b4c36")])
        self.download_arrow = ttk.Button(controls, text="▾", style="DownloadArrow.TButton",
                                         command=self._open_download_menu, state="disabled", width=1)
        self.download_menu = tk.Menu(self.download_arrow, tearoff=False)
        self.download_menu.add_command(label=tr("XOTAをダウンロード"), command=lambda: self.download(raw_xota=True))
        self.download_arrow.pack(side="left", padx=(0, 0))
        self.cancel_button = ttk.Button(controls, text=tr("キャンセル"), command=self.request_cancel, state="disabled")
        self.cancel_button.pack(side="left", padx=8)
        self.open_button = ttk.Button(controls, text=tr("保存先を開く"), command=self.open_destination, state="disabled")
        self.open_button.pack(side="left")
        self.settings_button = ttk.Button(controls, text=tr("設定"), command=self.show_settings)
        self.settings_button.pack(side="right")
        footer = ttk.Frame(actions)
        footer.pack(fill="x", pady=(10, 0))
        ttk.Button(footer, text=tr("マニュアル・導入手順"), command=self.open_manual).pack(side="left")
        ttk.Button(footer, text=tr("詳細・報告用情報"), command=self.show_report).pack(side="left", padx=8)
        ttk.Button(footer, text=tr("このアプリについて"), command=self.about).pack(side="right")
        self.notice_label = ttk.Label(actions, text=tr("非公式ツールです。公式配布物からアプリBINを抽出します。端末への書き込みはRescue OSから行ってください。"),
                  wraplength=830, foreground="#617165")
        self.notice_label.pack(anchor="w", pady=(10, 0))

    def _fit_body(self, event=None):
        width = max(1, self.content_canvas.winfo_width())
        height = max(self.content_body.winfo_reqheight(), self.content_canvas.winfo_height())
        self.content_canvas.itemconfigure(self.content_window, width=width, height=height)
        self.content_canvas.configure(scrollregion=(0, 0, width, height))
        wrap = max(160, self.root.winfo_width() - 64)
        self.subtitle.configure(wraplength=wrap)
        self.status_label.configure(wraplength=wrap)
        self.notice_label.configure(wraplength=wrap)

    def _scroll_body(self, event):
        if event.widget is self.changelog or isinstance(event.widget, ttk.Combobox):
            return
        if self.content_canvas.yview() == (0.0, 1.0) or not event.delta:
            return
        # Precision touchpads send deltas smaller than one wheel notch (120);
        # accumulate them so slow two-finger scrolling still moves the page.
        self._wheel_delta += event.delta
        steps = int(self._wheel_delta / 120)
        if steps:
            self._wheel_delta -= steps * 120
            self.content_canvas.yview_scroll(-steps, "units")

    def _set_changelog(self, text):
        self.changelog.configure(state="normal")
        self.changelog.delete("1.0", "end")
        self.changelog.insert("1.0", text)
        self.changelog.configure(state="disabled")

    def _persist(self):
        try:
            self.settings.geometry = self.root.geometry()
            self.settings.save(self.base)
            return True
        except AppError:
            messagebox.showwarning(tr("設定を保存できません"), tr("設定を保存できませんでした。この操作で選んだ内容は今回の起動中は有効です。\nアプリフォルダの書き込み権限を確認してください。"), parent=self.root)
            return False

    def _start(self, operation, task):
        if self.busy or self.closing:
            return
        self.busy = True
        self.cancel.clear()
        self.progress.configure(value=0)
        for button in (self.check_button, self.download_button, self.download_arrow, self.choose_button, self.settings_button, self.device_box, self.channel_box, self.version_box, self.app_tab_button, self.full_tab_button):
            button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        def run():
            try:
                result = task()
                self.events.put(("success", (operation, result)))
            except AppError as exc:
                self.events.put(("error", (exc.code, str(exc))))
            except Exception as exc:
                # Report only the exception type; raw messages may contain paths/URLs.
                self.events.put(("error", ("unexpected", tr("予期しないエラーが発生しました（{name}）。報告用情報を確認してください。", name=type(exc).__name__))))
            finally:
                self.events.put(("idle", None))
        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()

    def _target_label(self):
        device = DEVICES.get(self.settings.device_id, DEVICES["x4pro"])
        channel = CHANNELS.get(self.settings.channel_id, CHANNELS[DEFAULT_CHANNEL])
        return tr("対象：{device} ／ {channel}", device=device.name, channel=tr(channel.name))

    def _set_download_mode(self, mode):
        if self.busy or mode not in ("app", "full") or mode == self.download_mode:
            return
        self.download_mode = mode
        self.source_heading.configure(text=tr("公式カタログのフルflashイメージ") if mode == "full" else tr("公式APIが案内する配布FW"))
        self.app_tab_button.configure(style="Accent.TButton" if mode == "app" else "TButton")
        self.full_tab_button.configure(style="Accent.TButton" if mode == "full" else "TButton")
        self.download_button.configure(text=tr("フルイメージをダウンロード") if mode == "full" else tr("BINをダウンロード"))
        self.release = None
        self.latest_version = None
        self._refresh_version_choices()
        self.release_var.set(self._target_label())
        self.time_var.set(tr("確認日時：—"))
        self.filename_var.set(tr("保存するファイル：配布情報の取得後に表示"))
        self._set_changelog(tr("配布情報の取得後に表示します。"))
        self._update_download_controls()
        self.open_button.configure(state="disabled")
        self.status_var.set(tr("対象モードを変更しました。公式配布情報を再確認してください。"))
        self.check()

    def _load_release_history(self):
        for entry in load_release_history(self.base):
            device = DEVICES.get(entry.get("device_id"))
            channel = CHANNELS.get(entry.get("channel_id"))
            manifest = entry.get("manifest")
            if not device or not channel or not isinstance(manifest, dict):
                continue
            try:
                release = Release.parse({"code": 0, "data": manifest}, device, channel)
            except AppError:
                continue
            key = (device.id, channel.id)
            bucket = self.release_history.setdefault(key, [])
            if all(item.version != release.version for item in bucket):
                bucket.append(release)

    def _current_history(self):
        key = (self.settings.device_id, self.settings.channel_id)
        archived = self.archive_history.get(key, [])
        if self.download_mode == "full":
            return [item for item in self.full_history.get(self.settings.device_id, []) if item.channel.id == key[1]]
        return (self.release_history.get(key, []) + self.shared_history.get(key, [])
                + [item for item in self.global_history if (item.device.id, item.channel.id) == key])

    def _refresh_version_choices(self, selected_version=None):
        choices = []
        seen = set()
        for item in self._current_history():
            identity = (item.version, item.url) if self.download_mode == "full" else item.version
            if identity not in seen:
                seen.add(identity)
                choices.append(item)
        # Selection is independent of ordering. Only the API's current version
        # may be promoted, never the user's selected archive.
        if self.download_mode != "full":
            if (self.release and self.release.device.id == self.settings.device_id
                    and self.release.channel.id == self.settings.channel_id
                    and self.release.version not in seen):
                choices.append(self.release)
            choices.sort(key=lambda item: item.version != self.latest_version)
        self.release_options = {}
        labels = []
        for release in choices:
            if isinstance(release, ArchivedPackage):
                suffix = tr("公式アーカイブ · {type}", type=release.firmware_type_name)
                if self.download_mode == "full":
                    suffix += " · " + release.filename
            elif release.version == self.latest_version:
                suffix = tr("現在APIが案内する版")
            elif release.reference:
                suffix = tr("外部アーカイブのリンク")
            elif (release.device.id, release.channel.id, release.version) in self.shared_release_keys:
                suffix = tr("サーバー履歴")
            else:
                suffix = tr("以前取得した版")
            label = f"{release.version} — {suffix}"
            self.release_options[label] = release
            labels.append(label)
        self.version_box.configure(values=labels)
        match = next((label for label, item in self.release_options.items()
                      if item.url == selected_version or item.version == selected_version), None)
        placeholder = tr("取得済みの版を選択") if labels else tr("先に更新を確認してください")
        self.version_var.set(match or placeholder)

    def _remember_release(self, release):
        if isinstance(release, ArchivedPackage):
            return
        key = (release.device.id, release.channel.id)
        bucket = [item for item in self.release_history.get(key, []) if item.version != release.version]
        bucket.insert(0, release)
        self.release_history[key] = bucket[:24]
        entries = []
        for (device_id, channel_id), releases in self.release_history.items():
            for item in releases:
                entries.append({"device_id": device_id, "channel_id": channel_id, "manifest": {
                    "version": item.version, "download_url": item.url, "size": item.size,
                    "plain_size": item.plain_size, "ota_type": item.ota_type,
                    "ota_format": "encrypted_v1", "plain_sha256": item.sha256,
                    "checksum": {"sha256": item.sha256}, "change_log": item.changelog,
                    "upload_time": item.uploaded
                }})
        try:
            save_release_history(self.base, entries)
        except AppError:
            self.logger.info("could not persist release history")

    def _show_release(self, release):
        self.release = release
        # Do not rebuild a populated combobox on a selection event. This
        # also preserves the scroll index and duplicate full-image versions.
        label = next((label for label, item in self.release_options.items()
                      if item.url == release.url and item.version == release.version), None)
        if label is None:
            self._refresh_version_choices(release.url)
        else:
            self.version_var.set(label)
        self.release_var.set(tr("外部アーカイブのリンク") if getattr(release, "reference", False) and not release.size else tr("{device} ／ {channel}　転送サイズ：{size:,} バイト", device=release.device.name,
                                channel=release.channel.name, size=release.size))
        self.time_var.set(tr("確認：{checked}　配布日時（配布元表記）：{uploaded}",
                             checked=self._local_time(release.checked) if release.checked else tr("不明"), uploaded=release.uploaded or tr("不明")))
        suffix = "_FULL.bin" if self.download_mode == "full" and isinstance(release, ArchivedPackage) else ".bin"
        self.filename_var.set(tr("保存するファイル：{name}", name=release.stem + suffix))
        self._set_changelog(release.changelog or tr("更新内容の記載はありません。"))
        self._update_download_controls()

    def _version_changed(self, event=None):
        if self.busy:
            return
        release = self.release_options.get(self.version_var.get())
        if not release:
            return
        self._show_release(release)
        if isinstance(release, ArchivedPackage):
            self.status_var.set(tr("公式アーカイブの過去版を選択しました。BINはESPイメージ構造を検証して保存します。") if self.download_mode == "app" else tr("公式カタログのフルflashイメージを選択しました。検証後、全体を保存します。"))
        elif release.version == self.latest_version:
            self.status_var.set(tr("配布情報を確認しました。保存先を確認し、ダウンロードしてください。"))
        else:
            self.status_var.set(tr("以前取得したバージョン {version} を選択しました。", version=release.version))

    def _device_changed(self, event=None):
        if self.busy:
            return
        selected = self.device_var.get()
        self.settings.device_id = next((key for key, label in self.device_labels.items() if label == selected), "x4pro")
        self.release = None
        self.latest_version = None
        self._refresh_version_choices()
        self.release_var.set(self._target_label())
        self.time_var.set(tr("確認日時：—"))
        self.filename_var.set(tr("保存するファイル：配布情報の取得後に表示"))
        self._set_changelog(tr("配布情報の取得後に表示します。"))
        self._update_download_controls()
        self.open_button.configure(state="disabled")
        self.status_var.set(tr("デバイスを変更しました。ファームウェアを再確認してください。"))
        self._persist()
        self.check()

    def _channel_changed(self, event=None):
        if self.busy:
            return
        selected = self.channel_var.get()
        self.settings.channel_id = next((key for key, label in self.channel_labels.items() if label == selected), DEFAULT_CHANNEL)
        self.release = None
        self.latest_version = None
        self._refresh_version_choices()
        self.release_var.set(self._target_label())
        self.time_var.set(tr("確認日時：—"))
        self.filename_var.set(tr("保存するファイル：配布情報の取得後に表示"))
        self._set_changelog(tr("配布情報の取得後に表示します。"))
        self._update_download_controls()
        self.open_button.configure(state="disabled")
        self.status_var.set(tr("配布チャンネルを変更しました。ファームウェアを再確認してください。"))
        self._persist()
        self.check()

    def check(self):
        if self.busy or self.closing:
            return
        if self.release:
            self.time_var.set(tr("前回確認時の情報です。再確認中…"))
        self.status_var.set(tr("公式APIで配布情報を確認しています…"))
        def check_sources():
            client = Client()
            device = DEVICES[self.settings.device_id]
            channel = CHANNELS[self.settings.channel_id]
            if self.download_mode == "full":
                return None, get_history(client, self.cancel, device), [], False, False, False
            try:
                release = client.check(self.cancel, device, channel)
                current_error = None
            except AppError as exc:
                if isinstance(exc, Cancelled):
                    raise
                release = None
                current_error = exc
            archived = []
            archive_error = False
            try:
                collected = client.check_collected_history(self.cancel, device, channel)
                history_error = False
            except AppError as exc:
                if isinstance(exc, Cancelled):
                    raise
                collected = []
                history_error = True
            if current_error and archive_error and history_error:
                raise current_error
            return release, archived, collected, current_error, archive_error, history_error
        self._start("check", check_sources)

    def choose_destination(self):
        if self.busy:
            return
        selected = filedialog.askdirectory(parent=self.root, title=tr("FWの保存先を選択"), mustexist=True)
        if selected:
            try:
                self.settings.set_destination(Path(selected), self.base)
            except OSError:
                messagebox.showerror(tr("保存先を選べません"), tr("フォルダが存在し、利用できるか確認してください。"), parent=self.root)
                return
            self.destination_var.set(self._destination_display())
            self._persist()

    def _destination_display(self):
        path = Path(self.settings.destination)
        return str(path) if path.is_absolute() else tr("アプリのフォルダ / {path}", path=path.as_posix())

    def _open_download_menu(self):
        if self.download_arrow.instate(["disabled"]) or self.download_mode != "app":
            return
        try:
            self.download_menu.tk_popup(self.download_arrow.winfo_rootx(),
                                        self.download_arrow.winfo_rooty() + self.download_arrow.winfo_height())
        finally:
            self.download_menu.grab_release()

    def _update_download_controls(self):
        enabled = not self.busy and self.release is not None
        self.download_button.configure(state="normal" if enabled else "disabled")
        app_mode = self.download_mode == "app"
        self.download_arrow.configure(state="normal" if enabled and app_mode
                                      and isinstance(self.release, Release) else "disabled")
        if app_mode:
            if not self.download_arrow.winfo_manager():
                self.download_arrow.pack(side="left", before=self.cancel_button)
        else:
            self.download_menu.unpost()
            self.download_arrow.pack_forget()

    def download(self, raw_xota=False):
        if self.busy or self.closing or not self.release:
            return
        if raw_xota and (self.download_mode != "app" or not isinstance(self.release, Release)):
            return
        directory = self.settings.destination_path(self.base)
        options = SaveOptions(self.settings.save_xota, self.settings.save_metadata,
                              full_image=self.download_mode == "full", raw_xota=raw_xota)
        try:
            conflicts = [p.name for p in output_paths(self.release, directory, options) if p.exists()]
        except OSError:
            messagebox.showerror(tr("保存先を確認できません"), tr("保存先の権限と接続状態を確認してください。"), parent=self.root)
            return
        if conflicts:
            if not messagebox.askyesno(tr("同名ファイルの確認"), tr("以下のファイルを、検証成功後に上書きしますか？\n\n") + "\n".join(conflicts), parent=self.root):
                return
            options = SaveOptions(options.xota, options.metadata, True, frozenset(conflicts), options.full_image, options.raw_xota)
        release = self.release
        self._start("download", lambda: acquire(release, directory, options, self.cancel,
                    lambda kind, value: self.events.put((kind, value))))

    def request_cancel(self):
        self.cancel.set()
        self.cancel_button.configure(state="disabled")
        self.status_var.set(tr("中止を要求しました。通信や保存の終了を待っています…"))

    def _poll(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "progress":
                    current, total = value
                    self.progress.configure(value=100 * current / total if total else 0)
                    self.status_var.set(tr("ダウンロード中：{current:.2f} / {total:.2f} MiB", current=current / 1048576, total=total / 1048576))
                elif kind == "stage":
                    self.status_var.set(value)
                    self.logger.info("stage %s", value)
                elif kind == "error":
                    code, message = value
                    self.status_var.set(message)
                    self.progress.configure(value=0)
                    if self.release:
                        self.time_var.set(tr("前回確認時の情報：{time}", time=self._local_time(self.release.checked)))
                    self.report = self._report_header() + tr("\nエラー分類：{code}\n内容：{message}", code=code, message=message)
                    self.logger.info("error %s", code)
                elif kind == "success":
                    operation, result = value
                    if operation == "check":
                        current, archived, collected, current_error, archive_error, history_error = result
                        key = (self.settings.device_id, self.settings.channel_id)
                        if self.download_mode == "full":
                            self.full_history[key[0]] = archived
                        self.archive_history[key] = [item for item in archived if item.channel.id == key[1]]
                        archived = self.archive_history[key]
                        if self.download_mode == "app":
                            self.shared_history[key] = collected
                        self.shared_release_keys = {(item.device.id, item.channel.id, item.version)
                                                    for releases in self.shared_history.values() for item in releases}
                        if self.download_mode == "full":
                            self.latest_version = None
                            self._refresh_version_choices()
                            if archived:
                                self._show_release(archived[0])
                                self.status_var.set(tr("Полный официальный flash-образ доступен. После проверки будет сохранён весь файл."))
                                self.report = self._report_header() + tr("\nПолные образы в официальном каталоге: {count}", count=len(archived))
                            else:
                                self.release = None
                                self.version_var.set(tr("Полных образов для выбранной модели нет"))
                                self.release_var.set(self._target_label())
                                self.time_var.set(tr("Полный образ не опубликован"))
                                self.filename_var.set(tr("Сохраняемый файл: —"))
                                self._set_changelog(tr("В официальном каталоге нет полного образа для выбранной модели."))
                                self.status_var.set(tr("В официальном каталоге нет полного образа для выбранной модели."))
                        elif current:
                            self.latest_version = current.version
                            self._remember_release(current)
                            self.release = current
                            self._refresh_version_choices(current.url)
                            self._show_release(current)
                            self.status_var.set(tr("配布情報を確認しました。保存先を確認し、ダウンロードしてください。") if not current_error else tr("現行版のAPI照会に失敗しました。取得済みの情報から版を選択してください。"))
                            self.report = self._report_header() + tr("\n配布情報の取得：成功")
                        elif self.download_mode == "app" and self._current_history() and not collected:
                            self.release = None
                            self.latest_version = None
                            available = self._current_history()
                            self._refresh_version_choices(available[0].url)
                            self._show_release(available[0])
                            self.status_var.set(tr("外部アーカイブのリンク"))
                            self.report = self._report_header()
                        elif collected:
                            self.release = None
                            self.latest_version = None
                            self._refresh_version_choices(collected[0].version)
                            self._show_release(collected[0])
                            self.status_var.set(tr("Общий архив ссылок содержит {count} версий для выбранного канала.", count=len(collected)))
                            self.report = self._report_header() + tr("\nВерсий из общего архива: {count}", count=len(collected))
                        else:
                            self.release = None
                            self.latest_version = None
                            self._refresh_version_choices()
                            if archived:
                                self._show_release(archived[0])
                                self.status_var.set(tr("公式APIは新しい更新を案内していません。公式アーカイブの版を選択できます。") if not current_error else tr("現行版のAPI照会に失敗しましたが、公式アーカイブの版を選択できます。"))
                                self.report = self._report_header() + tr("\n最新配布：なし\n公式APIは更新を案内していません。公式アーカイブの過去版：{count}", count=len(archived))
                            else:
                                self.version_var.set(tr("現在の配布物はありません"))
                                self.release_var.set(self._target_label())
                                self.time_var.set(tr("今回の照会では更新なしの応答でした。"))
                                self.filename_var.set(tr("保存するファイル：—"))
                                self._set_changelog(tr("現在取得できる配布物がありません。時間をおいて再確認してください。"))
                                self.status_var.set(tr("公式APIから「更新なし」の応答がありました。") if not archive_error else tr("公式APIは更新を案内していません。公式アーカイブを取得できませんでした。"))
                                self.report = self._report_header() + tr("\n配布情報：更新なし")
                    else:
                        self.saved_path = result.path
                        self.progress.configure(value=100)
                        self.open_button.configure(state="normal")
                        saved_full = bool(result.verification.get("saved_full_image"))
                        if result.verification.get("saved_raw_xota"):
                            self.status_var.set(tr("XOTAを保存しました。"))
                            self.report = self._report_header() + tr("\nXOTA SHA-256：") + result.verification["xota_sha256"]
                        elif saved_full:
                            self.status_var.set(tr("フルflashイメージのダウンロード・検証が完了しました。") + (tr("　追加保存に問題があります。詳細をご確認ください。") if result.warnings else ""))
                            self.report = self._report_header() + tr("\nフルイメージ保存：成功／全体サイズ・SHA-256・ESPイメージ構成の検証：成功／SHA-256：") + result.verification["full_image_sha256"]
                        else:
                            self.status_var.set(tr("ダウンロード・検証完了。BINを保存しました。") + (tr("　追加保存に問題があります。詳細をご確認ください。") if result.warnings else ""))
                            self.report = self._report_header() + tr("\nBIN保存：成功\nサイズ・SHA-256・ESPイメージ検証：成功\nSHA-256：") + result.verification["plain_sha256"]
                        if result.verification.get("verification_scope"):
                            self.report += tr("\n公式アーカイブ提供のSHA-256：{state}\n検証範囲：{scope}",
                                              state=tr("あり") if result.verification.get("source_checksum_published") else tr("なし"),
                                              scope=result.verification["verification_scope"])
                        if result.warnings:
                            self.report += "\n" + "\n".join(result.warnings)
                            if not self.closing:
                                messagebox.showwarning(tr("追加保存について"), "\n".join(result.warnings), parent=self.root)
                        self.logger.info("Firmware verified and saved")
                elif kind == "idle":
                    self.busy = False
                    self.cancel_button.configure(state="disabled")
                    for button in (self.check_button, self.choose_button, self.settings_button, self.device_box, self.channel_box, self.version_box, self.app_tab_button, self.full_tab_button):
                        button.configure(state="readonly" if isinstance(button, ttk.Combobox) else "normal")
                    self._update_download_controls()
        except queue.Empty:
            pass
        if self.closing and not self.busy:
            self._finish_close()
            return
        self.poll_timer = self.root.after(80, self._poll)

    @staticmethod
    def _local_time(value):
        # %Z is the localized Windows zone name (e.g. Japanese on Japanese
        # Windows), so the English UI shows a numeric offset instead.
        pattern = "%Y-%m-%d %H:%M:%S UTC%z" if i18n.language() == "en" else "%d.%m.%Y %H:%M:%S %Z" if i18n.language() == "ru" else "%Y/%m/%d %H:%M:%S %Z"
        try:
            return datetime.fromisoformat(value).astimezone().strftime(pattern)
        except (TypeError, ValueError, OSError, OverflowError):
            return tr("不明")

    def _report_header(self):
        return tr("{app} v{version}\nOS：{os}\n対象：{device} / {channel}\nFW版：{firmware}", app=APP_NAME, version=__version__, device=DEVICES[self.settings.device_id].name, channel=CHANNELS[self.settings.channel_id].name,
                  os=f"{platform.system()} {platform.release()} {platform.machine()}",
                  firmware=self.release.version if self.release else tr("未取得"))

    def show_settings(self):
        if self.busy:
            return
        dialog = tk.Toplevel(self.root)
        dialog.title(tr("保存設定"))
        dialog.transient(self.root)
        dialog.resizable(False, False)
        frame = ttk.Frame(dialog, padding=24)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=tr("BINに加えて保存するファイル"), font=(self.font, 12, "bold")).pack(anchor="w")
        xota = tk.BooleanVar(value=self.settings.save_xota)
        metadata = tk.BooleanVar(value=self.settings.save_metadata)
        ttk.Checkbutton(frame, text=tr("配布元のXOTAも保存する"), variable=xota).pack(anchor="w", pady=(14, 6))
        ttk.Checkbutton(frame, text=tr("取得情報JSONも保存する"), variable=metadata).pack(anchor="w")
        ttk.Label(frame, text=tr("設定はEXEと同じフォルダの settings.json に保存します。\n取得情報には機種・版・取得元・検証結果を記録します。"), padding=(0, 16)).pack(anchor="w")
        # Language names are shown in their own language so either user can find theirs.
        choices = {"auto": tr("自動（Windowsの表示言語）"), "ja": "日本語", "en": "English", "ru": "Русский"}
        ttk.Label(frame, text="🌐 表示言語 / Language / Язык", font=(self.font, 12, "bold")).pack(anchor="w")
        language = tk.StringVar(value=choices.get(self.settings.language, choices["auto"]))
        self.language_box = ttk.Combobox(frame, textvariable=language, values=list(choices.values()),
                                         state="readonly", width=30)
        self.language_box.pack(anchor="w", pady=(8, 16))
        def save():
            self.settings.save_xota, self.settings.save_metadata = xota.get(), metadata.get()
            selected = next(key for key, label in choices.items() if label == language.get())
            changed = selected != self.settings.language
            self.settings.language = selected
            self._persist()
            dialog.destroy()
            if changed:
                message = {"ja": "表示言語の変更は、アプリの再起動後に反映されます。",
                           "en": "The language change takes effect after you restart the app.",
                           "ru": "Изменение языка вступит в силу после перезапуска приложения."}.get(i18n.language())
                messagebox.showinfo("🌐 Language / 表示言語 / Язык", message, parent=self.root)
        ttk.Button(frame, text=tr("設定を保存"), command=save).pack(anchor="e")
        dialog.grab_set()

    def show_report(self):
        report = self.report
        dialog = tk.Toplevel(self.root)
        dialog.title(tr("詳細・報告用情報"))
        dialog.transient(self.root)
        text = scrolledtext.ScrolledText(dialog, width=82, height=17, wrap="word", font=(self.font, 10))
        text.pack(fill="both", expand=True, padx=16, pady=16)
        text.insert("1.0", report)
        text.configure(state="disabled")
        def copy():
            self.root.clipboard_clear()
            self.root.clipboard_append(report)
        ttk.Button(dialog, text=tr("報告用情報をコピー"), command=copy).pack(pady=(0, 16))

    def open_destination(self):
        path = self.settings.destination_path(self.base)
        try:
            if not path.is_dir():
                raise OSError()
            if os.name == "nt":
                os.startfile(path)
            else:
                webbrowser.open(path.as_uri())
        except OSError:
            messagebox.showerror(tr("保存先を開けません"), tr("保存先フォルダが存在するか確認してください。"), parent=self.root)

    def open_manual(self):
        # A bundled manual works before the GitHub Pages site is published.
        relative = {"en": "docs/index.html", "ru": "docs/ru/index.html", "ja": "docs/ja/index.html"}.get(i18n.language(), "docs/index.html")
        manual = self.base / relative
        if manual.is_file():
            webbrowser.open(manual.as_uri())
        else:
            messagebox.showinfo(tr("マニュアル"), tr("配布ZIPの {path} を確認してください。", path=relative), parent=self.root)

    def about(self):
        messagebox.showinfo(tr("このアプリについて"), tr("{app}\nアプリ v{version}\n\nXTEINK X4 Pro / X4 Classic用Licorice EN版ファームウェア取得ツール\nXTEINK非公式・開発版\n\nFWは公式Global配布先から取得します。\n本アプリは端末への書き込みや地域設定の変更を行いません。\n\n第三者表記：THIRD_PARTY_NOTICES.md",
                               app=APP_NAME, version=__version__), parent=self.root)

    def close(self):
        if self.closing:
            return
        if self.busy:
            if not messagebox.askyesno(tr("処理中です"), tr("処理の中止を要求して、終了を待ってから閉じますか？"), parent=self.root):
                return
            self.closing = True
            self.request_cancel()
        else:
            self._finish_close()

    def _finish_close(self):
        self.closing = True
        self.root.after_cancel(self.poll_timer)
        for timer in self.startup_timers:
            self.root.after_cancel(timer)
        self._persist()
        for handler in self.logger.handlers[:]:
            handler.close()
            self.logger.removeHandler(handler)
        self.root.destroy()


def main():
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    root = tk.Tk()
    preview = sys.argv[1:] == ["--documentation-preview"]
    app = Application(root, auto_check=not preview)
    if preview:
        # Offline, deterministic view of real bundled metadata for documentation capture.
        app._refresh_version_choices()
        release = next(item for item in app.global_history
                       if item.device.id == "x4pro" and item.channel.id == "licorice")
        app._show_release(release)
        app._version_changed()
    root.mainloop()
