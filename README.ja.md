# Xteink OS Downloader

日本語 | [English](README.md) | [Русский](docs/ru/index.html)

XTEINK製電子書籍リーダー X4 ProまたはX4 Classic用ファームウェアを公式Global更新APIから取得し、Rescue OSで導入するアプリBINとして保存する、Windows用の非公式ツールです。Licorice EN (Global、初期設定) と XT/XTOS (Global) を選択できます。ソースコードはMITライセンスで公開します。

**デスクトップ/Web版 v0.3.1。**

## Web版

- [ブラウザー版ファームウェアダウンローダー](https://evoll.github.io/xteink-os-downloader/)
- [ロシア語マニュアル](https://evoll.github.io/xteink-os-downloader/manual/ru/)

## ダウンロード

- **最新の安定版：** v0.3.1のWindows x64ポータブルZIPとSHA-256をReleasesからダウンロードできます。
- [配布ページ・リリース情報](https://github.com/evoll/xteink-os-downloader/releases)
- [日本語の操作マニュアル](https://evoll.github.io/xteink-os-downloader/manual/)

GitHubの「Code → Download ZIP」はソースコードです。実行ファイルは Releases の ZIP に含まれています。

## 使い方

Releases のポータブルZIPを展開し、`XteinkOSDownloader.exe` を起動してください。ソースからビルドする場合は下記の開発・ビルド手順を参照してください。
導入方法と確認事項は[操作マニュアル](https://evoll.github.io/xteink-os-downloader/manual/)を確認してください。

![開発版v0.1.1の画面](docs/images/main.jpg)

Rescue OSの入手先：[Rescue OS for X4 Pro — 作者Eさんの配布記事](https://note.com/ample_zephyr2723/n/necd67d1bccb3)。記事内のダウンロード欄を確認してください。準備についてはマニュアルの第5章で別に扱います。

画面・マニュアルは日本語・英語・ロシア語に対応しています（画面はWindowsの表示言語に合わせて自動選択し、「設定」から変更できます）。配布元の更新内容は原文で表示します。端末接続・アカウント・実端末IDの入力は必要ありません。FWへのパッチや、端末への直接書き込みは行いません。

## 機能

- X4 ProまたはX4 Classicと、Globalファームウェアチャンネル（Licorice EN / XT/XTOS）を選択して配布情報を確認。Licorice ENが初期選択です。
- 機種・チャンネルごとの以前受信したマニフェスト（最大24件）と、XT-Cloudの公式full-package履歴（X4 Pro / X4 Classic向け、全過去版ではありません）からFWバージョンを選択できます。「アプリBIN」ではfull-flash BINからX4のapp0（0x10000）を検証して抽出します。「フルイメージ」では構造検証後に公式full-flashファイル全体を保存します。OTAだけが存在する版はフルイメージ一覧には出ません。製造元のSHA-256がない場合は、その制約を表示します。別のfirmware-announcements履歴は更新内容のみで、BINのURLは含みません（2026年12月18日時点でX4 Pro 15件、X4 Classic 17件）。
- XOTAの復号・抽出、サイズ・SHA-256・対象識別情報・ESPイメージの検証。
- 検証成功後のBIN保存、同名ファイルの上書き確認、キャンセル。
- 任意で元のXOTAと取得情報JSONを追加保存。
- EXEと同じフォルダへの設定保存。アプリフォルダ内の保存先は相対指定。
- 詳細・報告用情報の表示とコピー。
- 日本語・英語の表示切り替え（自動・日本語・English）。

## 開発環境

Python 3.10以降、Tkinter、cryptographyを使用します。Windows x64 / Python 3.10.11 / Tcl/Tk 8.6.12で開発・確認しています。正式な対応Windows範囲は確認中です。

```powershell
git clone https://github.com/evoll/xteink-os-downloader.git
cd xteink-os-downloader
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe main.py
```

### テスト

```powershell
python -m unittest discover -s tests -v
```

84件のPython回帰テストと、FW履歴を検証する4件のNodeテストを収録しています。ネットワークに接続せず、公式FWをフィクスチャとして同梱することもありません。GUIテストはWindowsの画面環境を使用します。GitHub ActionsでもWindows上で実行します。

### 開発用CLI

```powershell
python -m licorice.cli
python -m licorice.cli --download .dev-validation/live --extras
```

省略時は配布情報の照会のみです。`--download` 指定時は公式配布物を取得して検証・保存します。同名ファイルは `--overwrite` を指定した場合だけ上書きします。

### Windowsポータブル版のビルド

```powershell
python tools/build.py
```

テスト後にPyInstallerでEXE化し、マニュアル・MITライセンス・第三者ライセンス・バグ修正記録を含むZIPと、そのSHA-256を `dist` に作成します。設定・ログ・取得済みFWは同梱しません。Windows x64版Pythonで実行してください。ビルド環境にTcl/Tkのライセンス文書が必要です。Tcl 8.6.12の文書は同じ版の公式ソース由来のものを収録しています。

## 文書

- [仕様書](SPECIFICATION.md)
- [操作マニュアル](docs/index.html)
- [実装・検証状況](IMPLEMENTATION.md)
- [バグ調査・修正記録](BUG_AUDIT.md)
- [第三者表記](THIRD_PARTY_NOTICES.md)
- [MITライセンス](LICENSE)
- [不具合・機能・対応機種の要望](https://github.com/evoll/xteink-os-downloader/issues)

不具合報告にはアプリの「詳細・報告用情報」を利用してください。個体バックアップや認証情報の投稿は不要です。XTEINKのFWには本アプリのMITライセンスを適用しません。


## ブラウザー版ファームウェアダウンローダー（GitHub Pages）

GitHub Pages向けのWeb版を追加しました（Pages公開設定後に利用可能）。

- **Web版ファームウェア取得ページ：** https://evoll.github.io/xteink-os-downloader/
- ブラウザーから公式Global更新APIを照会し、XOTAを直接取得、ローカルで復号・検証した後、検証済みBINを保存します。
- ファームウェアをリポジトリやGitHub Pagesへ保存・アップロードしません。
- Web版はダウンローダーであり、USB/シリアル経由の端末書き込みには対応しません。
- 公式API・ファイル配布ホストのCORS許可が必要です。CORSが許可されていない場合、ブラウザーからの取得は失敗します。静的ページ側でCORS制限を回避することはできません。

詳細は `web/README.md` を参照してください。
