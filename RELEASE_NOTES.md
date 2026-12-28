## 0.3.3-dev

- Bundle Global OTA links and captured descriptions from the unofficial XTEINK Firmware Archive.
- Scope entries by device and channel. Full flash images remain separate.
- Validate XOTA target, size and published SHA-256 before saving.
- Publish Windows test prereleases from dev. Pages remains on main.
- Keeps firmware selection order stable while scrolling and selecting archived releases.
- Adds original-XOTA-only downloads through the arrow beside Download BIN.
- Avoids unnecessary OTA requests in the full-image desktop tab and clears stale web download links when the selected firmware changes.

The snapshot contains links only. Availability of historical downloads has not
been verified. This is a development build.

## Исправление 0.3.2

Разделены история OTA/XOTA и каталог полных образов. Полные BIN больше не появляются во вкладке приложения при совпадении версий.

# Xteink OS Downloader v0.3.2

- Full images follow the selected device and channel. Changing either automatically refreshes the catalog.
- Licorice-named archive files are shown under Licorice when XT-Cloud reports the generic XT type.
- The Windows x64 ZIP and SHA-256 are published with v0.3.2. Older releases retain source archives only. Web Edition is published through GitHub Pages.

---

# Xteink OS Downloader v0.3.1

- Firmware version history for X4 Pro and X4 Classic, with up to 50 collected records per device/channel. The collector stores links and metadata only.
- Separate Full Images tab for available official full-flash images.
- Updated CDN allowlist and CORS bridge documentation.
- Windows x64 portable and static web editions.

---

# Licorice EN Downloader v0.2.1 — upstream baseline notes (archived)

[English](#english) | [日本語](#日本語)

## English

These notes describe the upstream v0.2.1 desktop baseline before this fork added X4 Classic and selectable Global channels. They are retained as historical release notes, not as instructions to download a current fork build. The fork-specific v0.3.0 Windows portable ZIP is available from this repository's Releases page; the current release is v0.3.1.

### What's fixed

- **Downloads no longer fail when the API leaves optional fields empty.** If the update API returned `null` for the changelog, upload time or checksum, v0.2.0 rejected the whole release info and could not download. These fields are now treated as absent. Required fields and file verification are as strict as before.
- **Touchpad scrolling.** Small scroll steps from precision touchpads were ignored, so the main window did not scroll. They now add up.
- **`settings.json` with a BOM.** A settings file saved as UTF-8 with a BOM (for example by older Notepad) was treated as broken and reset. It is now read normally.

The English UI from v0.2.0 is unchanged.

### Current fork distribution

The upstream v0.2.1 ZIP is not a substitute for this fork: it does not contain X4 Classic support or the channel-specific API selection. The stable fork release v0.3.0 is available from this repository's [Releases](https://github.com/evoll/xteink-os-downloader/releases). v0.3.1 adds firmware versions from the limited XT-Cloud full-package history, alongside manifests previously received by the app or browser. See the [repository README](README.md).

- [Manual (English)](https://evoll.github.io/xteink-os-downloader/manual/en/)
- [Rescue OS (release article, in Japanese)](https://note.com/ample_zephyr2723/n/necd67d1bccb3)
- [Bugs and requests](https://github.com/evoll/xteink-os-downloader/issues)

No firmware, device backups or personal settings are included in source or release archives.

### Status and limits

68 regression tests pass in both English and Japanese. Fetching, decrypting, verifying and saving the official EN firmware 26112001 were confirmed with this build.

**Installing, booting and choosing a language with the produced BIN on a real device have not been tested, so this is a development build.** Check the documentation of your Rescue OS and make sure you can back up and restore the device before installing. The app never writes to the device or changes its region. The supported Windows range is still being checked, and the EXE is unsigned.

## 日本語

この記録は、X4 ClassicとGlobalチャンネル選択を追加する前の上流v0.2.1デスクトップ版の履歴です。現在のフォーク用配布手順ではありません。フォーク版v0.3.0のWindowsポータブルZIPは本リポジトリのReleasesから入手できます。現在の開発ブランチはv0.4.2-devです。

### 修正点

- **APIが任意項目を空で返しても取得できるように。** 更新APIが更新内容・配布日時・チェックサムに `null` を返すと、v0.2.0では配布情報全体を不正と判定し、取得できませんでした。これらは項目なしとして扱います。必須項目とファイルの検証は従来どおり厳密です。
- **タッチパッドでのスクロール。** 高精度タッチパッドの細かいスクロールが無視され、本文がスクロールしませんでした。細かい量を累積して動くようにしました。
- **BOM付きの `settings.json`。** 古いメモ帳などでBOM付きUTF-8として保存した設定ファイルを壊れた設定として扱い、初期化していました。通常どおり読み込みます。

v0.2.0の英語表示はそのままです。

### 現在のフォークの配布

上流v0.2.1のZIPには、本フォークのX4 Classic対応とチャンネル別API選択が含まれないため代用しないでください。フォーク版の安定リリースv0.3.0は、本リポジトリの[Releases](https://github.com/evoll/xteink-os-downloader/releases)から入手できます。現在の開発ブランチはv0.4.2-devで、XT-Cloudの限定されたfull-package履歴と、以前取得したFWマニフェストからバージョンを選べます。ビルド手順は[README](README.ja.md)を確認してください。

- [操作マニュアル](https://evoll.github.io/xteink-os-downloader/manual/)
- [Rescue OSの入手先](https://note.com/ample_zephyr2723/n/necd67d1bccb3)
- [不具合・要望](https://github.com/evoll/xteink-os-downloader/issues)

FW本体・端末バックアップ・個人設定はソースや配布アーカイブに同梱しません。

### 確認済み・制約

この節は上流v0.2.1時点の履歴記録です。現在のテスト数と検証状況は[README](README.md)を確認してください。回帰テスト68件が日本語・英語の両方で成功しています。このビルドで、公式EN版26112001の取得・復号・検証・保存を確認しました。

**出力BINの実機導入・起動・言語選択は未検証のため、開発版として公開します。** 対応するRescue OSの説明を確認し、端末のバックアップ・復元方法を確認してから導入してください。本アプリは端末の書き込みやリージョン変更を実行しません。正式なWindows対応範囲は確認中で、EXEは未署名です。
