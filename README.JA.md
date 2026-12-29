# Xteink OS Downloader

[English](README.md) | [Русский](README.RU.md) | 日本語

![Xteink OS Downloader](docs/images/app-icon.png)

XTEINK X4 Pro / X4 Classic 向けの非公式ファームウェア取得ツールです。公式 Global 配布物を取得し、ローカルで検証してアプリ BIN またはフル flash イメージとして保存します。[miya-bee/licorice-en-downloader](https://github.com/miya-bee/licorice-en-downloader) を基に Evoll が開発しています。MIT ライセンスです。

## ダウンロードと Web 版

- [Windows x64 リリース](https://github.com/evoll/xteink-os-downloader/releases)：ZIP を展開し、`XteinkOSDownloader.exe` を実行します。ソースアーカイブには EXE は含まれません。
- [Web 版](https://evoll.github.io/xteink-os-downloader/)：HTTPS 対応のモダンブラウザーで動作します。
- [日本語マニュアル](https://evoll.github.io/xteink-os-downloader/manual/ja/) · [英語](https://evoll.github.io/xteink-os-downloader/manual/) · [ロシア語](https://evoll.github.io/xteink-os-downloader/manual/ru/)

安定版は 0.3.2、開発版は 0.3.3-dev です。dev から Windows 開発版を公開し、公開 Web 版は main から更新されます。

## 対応機種

| 機種 | チャンネル |
|---|---|
| XTEINK X4 Pro | Licorice EN (Global), XT/XTOS (Global) |
| XTEINK X4 Classic | Licorice EN (Global), XT/XTOS (Global) |

初期チャンネルは Licorice EN です。フルイメージは公式カタログに公開されている機種・チャンネルのもののみ表示します。

## 機能

- 機種・Global チャンネル・バージョン選択と切替時の自動更新。
- 公式 API の現行版、機種・チャンネル別に最大24件のローカル履歴と最大50件のサーバー履歴、検証された Global アーカイブのリンク。
- 更新内容、公開日時、サイズ（取得可能な場合）。アーカイブ XOTA の BIN サイズは構造から算出し、取得時に検証します。
- 検証済みアプリ BIN、ダウンロードボタン右の矢印から元の XOTA、別タブでフルイメージを保存。
- 対象機種・サイズ・SHA-256・ESP イメージを検証。フルイメージはブートローダーと app0 の構造も確認し、公開ハッシュがない場合は明示します。
- 安定したバージョンリスト、進捗、キャンセル、英語・ロシア語・日本語、共通アイコン。
- Windows：ポータブル設定、保存先、アトミック保存、上書き確認、XOTA/JSON の追加保存、診断情報。
- Web：Web Crypto によるローカル検証、ブラウザー保存、XOTA 直接リンク、CORS 障害時のローカルファイル検証。

![過去版を選択した Windows アプリ](docs/images/main-ja.png)

*組込 Global 履歴カタログの版を表示した Windows アプリの実画面。*

## 使い方

1. Windows または Web 版を起動します。
2. アプリ BIN またはフルイメージを選び、機種とチャンネルを指定します。
3. バージョン、対象機種、更新内容を確認します。
4. ダウンロードを実行します。元の XOTA のみ保存する場合は BIN ボタン横の矢印を使います。
5. Windows では指定先、Web では検証済みファイルのリンクから保存します。機種に合う導入手順を確認してください。

端末接続やログインは不要です。このツールは書込み、地域変更、ファームウェア改変を行いません。全組合せの実機導入は未検証です。[Rescue OS 作者の X4 Pro 向け説明](https://note.com/ample_zephyr2723/n/necd67d1bccb3) を参照し、機種との互換性を確認してください。

## 履歴と CORS ブリッジ

VPS 収集ツールは URL、サイズ、ハッシュ、更新内容のみ保存します。ファームウェアは保存せず、タイマー開始前に未取得だった版は復元できません。組込 Global カタログは [非公式 XTEINK Firmware Archive](https://xtos-archive.notion.site/XTEINK-Firmware-Archive-43462351328781ddaf08e12e766f2def) を参照します。古いリンクは失効することがあります。

静的 Web サイトは公式 API/CDN に限定した CORS ブリッジを使用します。汎用プロキシとして公開しないでください。フルイメージの説明は専用カタログの記録のみを使用します。[ブリッジ設定](https://github.com/evoll/xteink-os-downloader/tree/dev/proxy) と [Web 版](https://github.com/evoll/xteink-os-downloader/tree/dev/web) を参照してください。

## 開発・ビルド

Windows は Python 3.10+、Tkinter、cryptography を使用します。ビルドには PyInstaller と Pillow、Web/ブリッジテストには Node.js が必要です。

```powershell
git clone https://github.com/evoll/xteink-os-downloader.git
cd xteink-os-downloader
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe main.py
```

表示言語はシステムまたは設定画面で選択します（再起動が必要）。開発時は `LICORICE_LANG=ja|en|ru` を指定できます。

```
python -m unittest discover -s tests -v
node --test tests/*.test.mjs
npm test --prefix proxy
```

GUI テストは画面環境が必要で、Windows CI で実行します。メーカーのバイナリではなく合成テストデータを使用します。

```powershell
python tools/build.py
```

Windows x64 で実行します。ZIP と SHA-256 は `dist` に生成されます。共通アイコンは `web/assets/icon.png` です。個人設定、ログ、ファームウェアは配布物に含めません。

開発用 CLI（初期機種/チャンネル）：

```powershell
python -m licorice.cli
python -m licorice.cli --download .dev-validation/live --extras
```

前者は情報照会のみ、後者は取得・検証を実行します。上書きには `--overwrite` が必要です。

## 文書

- マニュアル：[日本語](docs/ja/index.html)、[English](docs/index.html)、[Русский](docs/ru/index.html)
- 機種プロファイル：[X4 Pro](docs/x4-pro-profile.md)、[X4 Classic](docs/x4-classic-profile.md)
- [仕様](SPECIFICATION.md) · [実装](IMPLEMENTATION.md) · [バグ調査](BUG_AUDIT.md) · [リリース履歴](RELEASE_NOTES.md)
- [第三者表記](THIRD_PARTY_NOTICES.md) · [MIT License](LICENSE)
- [不具合報告](https://github.com/evoll/xteink-os-downloader/issues)

開発は dev で行い、テスト完了後 main にマージします。診断情報の共有前に個人情報、署名付き URL、端末バックアップが含まれていないことを確認してください。
