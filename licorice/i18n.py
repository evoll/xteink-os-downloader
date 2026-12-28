"""Japanese / English UI text.

Japanese source strings are the catalog keys, so the Japanese UI needs no
lookup and a missing English entry falls back to Japanese instead of failing.
Placeholders use str.format syntax and must match between both languages
(enforced by tests/test_i18n.py).
"""
from __future__ import annotations

import locale
import os

LANGUAGES = ("auto", "ja", "en", "ru")
_language: str | None = None


def detect() -> str:
    """Japanese when the Windows display language is Japanese, otherwise English.

    LICORICE_LANG=ja|en overrides detection (CLI users and tests)."""
    forced = os.environ.get("LICORICE_LANG", "").strip().lower()
    if forced in ("ja", "en", "ru"):
        return forced
    if os.name == "nt":
        try:
            import ctypes
            # LANG_JAPANESE == 0x11 (primary language id, low 10 bits).
            language_id = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
            return "ja" if language_id == 0x11 else "ru" if language_id == 0x19 else "en"
        except (AttributeError, OSError):
            pass
    try:
        name = locale.getlocale()[0] or ""
    except ValueError:
        name = ""
    name = name or os.environ.get("LC_ALL") or os.environ.get("LANG") or ""
    lowered = name.lower()
    return "ja" if lowered.startswith(("ja", "japanese")) else "ru" if lowered.startswith(("ru", "russian")) else "en"


def set_language(preference: str) -> str:
    global _language
    _language = preference if preference in ("ja", "en", "ru") else detect()
    return _language


def language() -> str:
    return _language or set_language("auto")


def tr(text: str, **values) -> str:
    if language() == "en":
        text = EN.get(text, text)
    elif language() == "ru":
        text = RU.get(text, EN.get(text, text))
    return text.format(**values) if values else text


def font_family() -> str:
    return "Yu Gothic UI" if language() == "ja" else "Segoe UI"


EN = {
    "外部アーカイブのリンク": "External archive link",
    "サーバー履歴": "server history",
    "Общий архив ссылок вернул неподдерживаемые данные.": "The shared link history returned unsupported data.",
    "Общий архив ссылок временно недоступен.": "The shared link history is temporarily unavailable.",
    "Не удалось получить общий архив ссылок.": "Could not retrieve the shared link history.",
    "Общий архив ссылок вернул некорректные данные.": "The shared link history returned invalid data.",
    "Общий архив прошивок вернул недопустимый адрес.": "The shared firmware history returned an invalid URL.",
    "Общий архив ссылок превышает допустимый размер.": "The shared link history exceeds the allowed size.",
    "Общий архив ссылок содержит {count} версий для выбранного канала.": "The shared link history contains {count} versions for the selected channel.",
    "\nВерсий из общего архива: {count}": "\nVersions from shared history: {count}",
    "デバイス": "Device",
    "ファームウェアバージョン": "Firmware version",
    "先に更新を確認してください": "Check for firmware first",
    "現在APIが案内する版": "current API version",
    "以前取得した版": "saved version",
    "取得済みの版を選択": "Select a saved version",
    "以前取得したバージョン {version} を選択しました。": "Previously received version {version} selected.",
    "ファームウェア履歴を保存できません。": "Could not save firmware version history.",
    "ファームウェアチャンネル": "Firmware channel",
    "配布チャンネルを変更しました。ファームウェアを再確認してください。": "Firmware channel changed. Check for firmware again.",
    "対象：{device} ／ {channel}": "Target: {device} / {channel}",
    "{app} v{version}\nOS：{os}\n対象：{device} / {channel}\nFW版：{firmware}": "{app} v{version}\nOS: {os}\nTarget: {device} / {channel}\nFirmware version: {firmware}",
    "{device} ／ {channel}　転送サイズ：{size:,} バイト": "{device} / {channel}   Download size: {size:,} bytes",
    "デバイスを変更しました。ファームウェアを再確認してください。": "Device changed. Check for firmware again.",
    "Licorice EN版を取得して、検証済みBINとして保存  /  アプリ v{version}": "Downloads Licorice EN and saves a verified BIN / App v{version}",
    "選択した機種とチャンネルの配布情報を検証できません。未対応の形式または情報の不一致です。": "Could not verify the release info for the selected device and channel. The format is unsupported or the details do not match.",
    # core
    "処理を中止しました。": "Cancelled.",
    "対応する公式HTTPS配布先ではありません。配布情報を再確認してください。":
        "This is not a supported official HTTPS download location. Please check the release info again.",
    "公式APIが正常な配布情報を返しませんでした。後ほど再確認してください。":
        "The official API did not return valid release info. Please check again later.",
    "API応答に配布情報の項目がありません。": "The API response contains no release info.",
    "配布情報が空でした。応答の意味を確認できません。":
        "The release info was empty, so the response could not be interpreted.",
    # network
    "転送に時間がかかりすぎています。接続を確認して再試行してください。":
        "The transfer is taking too long. Check your connection and try again.",
    "公式配布先が正常な応答を返しませんでした。": "The official download server did not return a valid response.",
    "配布先が示す転送サイズと照会結果が一致しません。再確認してください。":
        "The size reported by the download server does not match the release info. Please check again.",
    "受信データが許容サイズを超えています。": "The received data exceeds the allowed size.",
    "ダウンロードが途中で切れました。もう一度お試しください。": "The download was interrupted. Please try again.",
    "公式配布先への接続に失敗しました（HTTP {code}）。配布情報を再確認してください。":
        "Could not connect to the official download server (HTTP {code}). Please check the release info again.",
    "通信に失敗しました。インターネット接続を確認して再試行してください。":
        "Network error. Check your internet connection and try again.",
    "配布先の応答ヘッダーが不正です。": "The download server sent invalid response headers.",
    "通信を完了できませんでした。": "Could not complete the transfer.",
    "公式APIの応答をJSONとして読み取れません。": "Could not read the official API response as JSON.",
    # service
    "保存先に書き込めません。別のフォルダを選んでください。":
        "Cannot write to the destination folder. Please choose another folder.",
    "同名ファイルがあります。保存先と上書きの指定を確認してください。":
        "A file with the same name already exists. Check the destination and the overwrite choice.",
    "公式配布先からダウンロードしています…": "Downloading from the official server…",
    "XOTAを復号・抽出し、BINを検証しています…": "Decrypting the XOTA and extracting and verifying the BIN…",
    "公式アーカイブの全体イメージを検証しています…": "Verifying the full firmware image from the official archive…",
    "全体イメージの構成、ブートローダー、app0パーティション、チップID、XOR、アプリ末尾SHA-256": "full-image layout, bootloader, app0 partition, chip ID, XOR checksum and app SHA-256 trailer",
    "公式アーカイブのSHA-256とダウンロード内容が一致しません。": "The downloaded file does not match the SHA-256 published by the official archive.",
    "公式アーカイブの過去版を選択しました。BINはESPイメージ構造を検証して保存します。": "An older version from the official archive is selected. The BIN will be checked as an ESP image before saving.",
    "公式APIは新しい更新を案内していません。公式アーカイブの版を選択できます。": "The official API did not report a new release. You can select a version from the official archive.",
    "公式アーカイブ · {type}": "official archive · {type}",
    "\n公式アーカイブ提供のSHA-256：{state}\n検証範囲：{scope}": "\nSHA-256 published by archive: {state}\nChecks performed: {scope}",
    "あり": "yes",
    "なし": "no",
    "\n最新配布：なし\n公式APIは更新を案内していません。公式アーカイブの過去版：{count}": "\nLatest release: none\nThe official API reported no update. Older versions in the official archive: {count}",
    "公式アーカイブの配布情報を検証できません。": "Could not validate the official archive listing.",
    "公式アーカイブの応答をJSONとして読み取れません。": "Could not read the official archive response as JSON.",
    "現行版のAPI照会に失敗しましたが、公式アーカイブの版を選択できます。": "The current release API could not be queried, but you can select a version from the official archive.",
    "現行版のAPI照会に失敗しました。取得済みの情報から版を選択してください。": "The current release API could not be queried. Select a version from the available information.",
    "公式APIは更新を案内していません。公式アーカイブを取得できませんでした。": "The official API reported no update, and the official archive could not be retrieved.",
    "検証済みBINを保存しています…": "Saving the verified BIN…",
    "元のXOTAを追加保存できませんでした。BINは保存済みです。":
        "Could not also save the original XOTA. The BIN has been saved.",
    "取得情報JSONを追加保存できませんでした。BINは保存済みです。":
        "Could not also save the info JSON. The BIN has been saved.",
    # firmware
    "このOTA種別には対応していません。": "This OTA type is not supported.",
    "XOTAの機種情報を読み取れません。": "Could not read the device info in the XOTA.",
    "XOTAの機種情報が不正です。": "The device info in the XOTA is invalid.",
    "対応するESPアプリイメージではありません。": "This is not a supported ESP app image.",
    "ESPチップ情報またはイメージのSHA-256設定が対応していません。":
        "The ESP chip ID or the image's SHA-256 setting is not supported.",
    "ESPセグメントヘッダーが途中で切れています。": "An ESP segment header is truncated.",
    "ESPセグメントのサイズが不正です。": "An ESP segment has an invalid size.",
    "ESPアプリ記述情報を確認できません。": "The ESP app descriptor could not be found.",
    "ESPイメージの末尾サイズが不正です。": "The ESP image trailer has an invalid size.",
    "ESPイメージのXORチェックサムが一致しません。": "The ESP image XOR checksum does not match.",
    "ESPイメージ末尾のSHA-256が一致しません。": "The SHA-256 at the end of the ESP image does not match.",
    "アーカイブ全体のサイズが対応範囲外です。": "The archived full-image size is outside the supported range.",
    "アーカイブの全体イメージにESPブートローダーがありません。": "The archived full image does not contain an ESP bootloader.",
    "ブートローダーのセグメントが許容範囲を超えています。": "A bootloader segment exceeds the allowed range.",
    "ブートローダーのセグメントサイズが不正です。": "A bootloader segment has an invalid size.",
    "ブートローダーのサイズが許容範囲外です。": "The bootloader size is outside the supported range.",
    "ESPパーティションテーブルがありません。": "The ESP partition table is missing.",
    "ESPパーティションテーブルが破損しています。": "The ESP partition table is corrupted.",
    "app0パーティションが対応するX4レイアウトと一致しません。": "The app0 partition does not match the supported X4 layout.",
    "XOTAのサイズまたは先頭の形式が一致しません。": "The XOTA size or header format does not match.",
    "XOTA内部情報と配布情報が一致しません。": "The XOTA's internal info does not match the release info.",
    "XOTA内部の対象機種が一致しません。": "The target device inside the XOTA does not match.",
    "抽出したBINのサイズまたはSHA-256が一致しません。保存を中止しました。":
        "The extracted BIN's size or SHA-256 does not match. Nothing was saved.",
    # storage
    "ファイルを保存できません。空き容量・書き込み権限・ファイルが使用中でないか確認してください。":
        "Could not save the file. Check free space and write permission, and make sure the file is not in use.",
    "元の設定を安全に保管できないため、自動上書きを停止しています。":
        "Settings are not being saved because the original settings file could not be backed up safely.",
    "保存先の設定が不正です。保存先を選び直してください。":
        "The destination setting is invalid. Please choose the destination again.",
    "設定ファイルが大きすぎます。元の設定を保持し、自動上書きを停止しました。":
        "The settings file is too large. It was left untouched and settings will not be saved.",
    "この設定形式には未対応です。元の設定を保持し、自動上書きを停止しました。":
        "This settings format is not supported. The file was left untouched and settings will not be saved.",
    "設定を読み取れませんでした。元の設定を別名で保管し、初期設定で起動しました。":
        "Could not read the settings. The original file was kept under another name and the app started with defaults.",
    "設定を読み取れませんでした。元の設定を保持し、自動上書きを停止しました。":
        "Could not read the settings. The file was left untouched and settings will not be saved.",
    # gui: main window
    "まだ処理を実行していません。": "Nothing has been run yet.",
    "ログを保存できません。アプリフォルダの書き込み権限を確認してください。":
        "Cannot write the log. Check write permission for the app folder.",
    "設定・保存の確認": "Settings and saving",
    "Licorice EN版を取得して、検証済みBINとして保存  /  アプリ v{version}":
        "Fetches Licorice EN and saves a verified BIN  /  App v{version}",
    "公式APIが案内する配布FW": "Firmware offered by the official API",
    "公式カタログのフルflashイメージ": "Full flash images in the official catalog",
    "再確認": "Check again",
    "配布情報を未確認": "Release info not checked yet",
    "確認日時：—": "Checked: —",
    "配布元の更新内容（原文）": "Changelog from the vendor (original text)",
    "配布情報の取得後に表示します。": "Shown after the release info is retrieved.",
    "保存先": "Save to",
    "変更…": "Change…",
    "保存するファイル：配布情報の取得後に表示": "File to save: shown after the release info is retrieved",
    "配布情報を確認してください。": "Please check the release info.",
    "BINをダウンロード": "Download BIN",
    "XOTAをダウンロード": "Download original XOTA",
    "XOTAを保存しました。": "Original XOTA saved.",
    "XOTAの配布情報がありません。": "No XOTA is available for this release.",
    "\nXOTA SHA-256：": "\nXOTA SHA-256: ",
    "アプリBIN": "Application BIN",
    "フルflashイメージ": "Full flash images",
    "フルイメージをダウンロード": "Download full image",
    "対象モードを変更しました。公式配布情報を再確認してください。": "Download mode changed. Check the official release information again.",
    "公式カタログのフルflashイメージを選択しました。検証後、全体を保存します。": "An official full flash image is selected. The complete file will be saved after verification.",
    "Полный официальный flash-образ доступен. После проверки будет сохранён весь файл.": "An official full flash image is available. The complete file will be saved after verification.",
    "フルflashイメージのダウンロード・検証が完了しました。": "Full flash image download and verification completed.",
    "\nフルイメージ保存：成功／全体サイズ・SHA-256・ESPイメージ構成の検証：成功／SHA-256：": "\nFull image saved: yes / Overall size, SHA-256 and ESP image layout verified: yes / SHA-256: ",
    "\nПолные образы в официальном каталоге: {count}": "\nFull images in the official catalog: {count}",
    "Полный официальный flash-образ доступен. После проверки будет сохранён весь файл.": "An official full flash image is available. The complete file will be saved after verification.",
    "В официальном каталоге нет полного образа для выбранной модели.": "The official catalog has no full image for the selected model.",
    "Полных образов для выбранной модели нет": "No full image is available for the selected model.",
    "Полный образ не опубликован": "No full image has been published.",
    "Для этой версии не опубликован полный flash-образ.": "No full flash image has been published for this version.",
    "Сохраняемый файл: —": "File to save: —",
    "キャンセル": "Cancel",
    "保存先を開く": "Open folder",
    "設定": "Settings",
    "マニュアル・導入手順": "Manual & install guide",
    "詳細・報告用情報": "Details & report info",
    "このアプリについて": "About",
    "非公式ツールです。公式配布物からアプリBINを抽出します。端末への書き込みはRescue OSから行ってください。":
        "Unofficial tool. It extracts the app BIN from the official release. Flash it to the device using Rescue OS.",
    "設定を保存できません": "Cannot save settings",
    "設定を保存できませんでした。この操作で選んだ内容は今回の起動中は有効です。\nアプリフォルダの書き込み権限を確認してください。":
        "Could not save the settings. Your choice stays in effect until the app is closed.\nCheck write permission for the app folder.",
    "予期しないエラーが発生しました（{name}）。報告用情報を確認してください。":
        "An unexpected error occurred ({name}). Please see the report info.",
    "前回確認時の情報です。再確認中…": "Showing info from the last check. Checking again…",
    "公式APIで配布情報を確認しています…": "Checking the release info with the official API…",
    "FWの保存先を選択": "Choose where to save the firmware",
    "保存先を選べません": "Cannot use this folder",
    "フォルダが存在し、利用できるか確認してください。": "Make sure the folder exists and is accessible.",
    "アプリのフォルダ / {path}": "App folder / {path}",
    "保存先を確認できません": "Cannot check the destination",
    "保存先の権限と接続状態を確認してください。": "Check the destination's permissions and that it is connected.",
    "同名ファイルの確認": "Files already exist",
    "以下のファイルを、検証成功後に上書きしますか？\n\n":
        "Overwrite the following files after verification succeeds?\n\n",
    "中止を要求しました。通信や保存の終了を待っています…":
        "Cancel requested. Waiting for the transfer or save to stop…",
    "ダウンロード中：{current:.2f} / {total:.2f} MiB": "Downloading: {current:.2f} / {total:.2f} MiB",
    "前回確認時の情報：{time}": "Info from the last check: {time}",
    "\nエラー分類：{code}\n内容：{message}": "\nError type: {code}\nDetails: {message}",
    "確認：{checked}　配布日時（配布元表記）：{uploaded}":
        "Checked: {checked}   Released (as stated by the vendor): {uploaded}",
    "不明": "unknown",
    "保存するファイル：{name}": "File to save: {name}",
    "更新内容の記載はありません。": "No changelog was provided.",
    "配布情報を確認しました。保存先を確認し、ダウンロードしてください。":
        "Release info retrieved. Check the destination, then download.",
    "\n配布情報の取得：成功": "\nRelease info: retrieved",
    "現在の配布物はありません": "No release available",
    "今回の照会では更新なしの応答でした。": "The API reported no update for this check.",
    "保存するファイル：—": "File to save: —",
    "現在取得できる配布物がありません。時間をおいて再確認してください。":
        "No release is available right now. Please check again later.",
    "公式APIから「更新なし」の応答がありました。": "The official API reported “no update”.",
    "\n配布情報：更新なし": "\nRelease info: no update",
    "ダウンロード・検証完了。BINを保存しました。": "Downloaded and verified. The BIN has been saved.",
    "　追加保存に問題があります。詳細をご確認ください。": "  Some extra files could not be saved. See the details.",
    "\nBIN保存：成功\nサイズ・SHA-256・ESPイメージ検証：成功\nSHA-256：":
        "\nBIN saved: yes\nSize / SHA-256 / ESP image verification: passed\nSHA-256: ",
    "追加保存について": "Extra files",
    "未取得": "not retrieved",
    # gui: dialogs
    "保存設定": "Settings",
    "BINに加えて保存するファイル": "Files to save in addition to the BIN",
    "配布元のXOTAも保存する": "Also save the vendor's XOTA",
    "取得情報JSONも保存する": "Also save an info JSON",
    "設定はEXEと同じフォルダの settings.json に保存します。\n取得情報には機種・版・取得元・検証結果を記録します。":
        "Settings are saved to settings.json in the same folder as the EXE.\nThe info JSON records the device, version, source and verification results.",
    "自動（Windowsの表示言語）": "Auto (Windows display language)",
    "設定を保存": "Save settings",
    "報告用情報をコピー": "Copy report info",
    "保存先を開けません": "Cannot open the folder",
    "保存先フォルダが存在するか確認してください。": "Make sure the destination folder exists.",
    "マニュアル": "Manual",
    "配布ZIPの {path} を確認してください。": "See {path} in the release ZIP.",
    "{app}\nアプリ v{version}\n\nXTEINK X4 Pro / X4 Classic用Licorice EN版ファームウェア取得ツール\nXTEINK非公式・開発版\n\nFWは公式Global配布先から取得します。\n本アプリは端末への書き込みや地域設定の変更を行いません。\n\n第三者表記：THIRD_PARTY_NOTICES.md":
        "{app}\nApp v{version}\n\nDownloads the Licorice EN firmware for X4 Pro and X4 Classic\nUnofficial (not affiliated with XTEINK), development build\n\nThe firmware is fetched from the official Global server.\nThis app does not write to the device or change its region.\n\nThird-party notices: THIRD_PARTY_NOTICES.md",
    "処理中です": "Busy",
    "処理の中止を要求して、終了を待ってから閉じますか？":
        "Cancel the current task and close once it has stopped?",
    # cli
    "Xteink OS Downloader 開発用CLI": "Xteink OS Downloader development CLI",
    "検証済みBINの保存先。省略時は配布情報の照会のみ":
        "Folder to save the verified BIN to. Without it, only the release info is checked",
    "同名ファイルを上書きする": "Overwrite existing files with the same name",
    "XOTA・取得情報も保存": "Also save the XOTA and info JSON",
    "現在取得できる配布物がありません。": "No release is available right now.",
}





RU = {
    "外部アーカイブのリンク": "Международный архив ссылок",
"サーバー履歴":"история на сервере",
"Общий архив ссылок вернул неподдерживаемые данные.":"Общий архив ссылок вернул данные неподдерживаемого формата.",
"Общий архив ссылок временно недоступен.":"Общий архив ссылок временно недоступен.",
"Не удалось получить общий архив ссылок.":"Не удалось получить общий архив ссылок.",
"Общий архив ссылок вернул некорректные данные.":"Общий архив ссылок вернул некорректные данные.",
"Общий архив прошивок вернул недопустимый адрес.":"Общий архив ссылок вернул недопустимый адрес.",
"Общий архив ссылок превышает допустимый размер.":"Общий архив ссылок превышает допустимый размер.",
"Общий архив ссылок содержит {count} версий для выбранного канала.":"Общий архив ссылок содержит {count} версий для выбранного канала.",
"\nВерсий из общего архива: {count}":"\nВерсий из общего архива: {count}",
"デバイス":"Устройство",
"ファームウェアバージョン":"Версия прошивки",
"先に更新を確認してください":"Сначала проверьте обновления",
"現在APIが案内する版":"текущая версия API",
"以前取得した版":"сохранена локально",
"取得済みの版を選択":"Выберите полученную версию",
"以前取得したバージョン {version} を選択しました。":"Выбрана ранее полученная версия {version}.",
"ファームウェア履歴を保存できません。":"Не удалось сохранить историю версий прошивки.",
"ファームウェアチャンネル":"Канал прошивки",
"配布チャンネルを変更しました。ファームウェアを再確認してください。":"Канал изменён. Проверьте обновления заново.",
"対象：{device} ／ {channel}":"Устройство: {device} / {channel}",
"選択した機種とチャンネルの配布情報を検証できません。未対応の形式または情報の不一致です。":"Не удалось проверить сведения о прошивке для выбранных устройства и канала. Формат не поддерживается или данные не совпадают.",
"{app} v{version}\nOS：{os}\n対象：{device} / {channel}\nFW版：{firmware}":"{app} v{version}\nОС: {os}\nУстройство: {device} / {channel}\nВерсия FW: {firmware}",
"{device} ／ {channel}　転送サイズ：{size:,} バイト":"{device} / {channel} · Размер загрузки: {size:,} байт",
"デバイスを変更しました。ファームウェアを再確認してください。":"Устройство изменено. Проверьте обновления заново.",
"Licorice EN版を取得して、検証済みBINとして保存  /  アプリ v{version}":"Загрузка Licorice EN и сохранение проверенного BIN / Версия приложения {version}",
"処理を中止しました。":"Операция отменена.",
"対応する公式HTTPS配布先ではありません。配布情報を再確認してください。":"Источник не прошёл проверку безопасности. Проверьте сведения о выпуске.",
"公式APIが正常な配布情報を返しませんでした。後ほど再確認してください。":"Официальный API не вернул корректные сведения о прошивке. Повторите попытку позже.",
"API応答に配布情報の項目がありません。":"В ответе API отсутствуют сведения о прошивке.",
"配布情報が空でした。応答の意味を確認できません。":"API вернул пустые сведения о прошивке.",

"転送に時間がかかりすぎています。接続を確認して再試行してください。":"Передача занимает слишком много времени. Проверьте соединение и повторите попытку.",
"公式配布先が正常な応答を返しませんでした。":"Официальный сервер загрузки вернул некорректный ответ.",
"受信データが許容サイズを超えています。":"Размер полученных данных превышает допустимый.",
"ダウンロードが途中で切れました。もう一度お試しください。":"Загрузка прервалась. Повторите попытку.",
"公式配布先への接続に失敗しました（HTTP {code}）。配布情報を再確認してください。":"Не удалось подключиться к официальному серверу (HTTP {code}). Проверьте сведения о выпуске.",
"通信に失敗しました。インターネット接続を確認して再試行してください。":"Ошибка сети. Проверьте подключение к интернету и повторите попытку.",
"公式APIの応答をJSONとして読み取れません。":"Не удалось прочитать ответ официального API как JSON.",
"保存先に書き込めません。別のフォルダを選んでください。":"Не удалось записать файл. Выберите другую папку.",
"同名ファイルがあります。保存先と上書きの指定を確認してください。":"Файл с таким именем уже существует. Проверьте папку и настройки перезаписи.",
"公式配布先からダウンロードしています…":"Загрузка с официального сервера…",
"XOTAを復号・抽出し、BINを検証しています…":"Расшифровка XOTA, извлечение и проверка BIN…",
"公式アーカイブの全体イメージを検証しています…":"Проверка полного образа из официального архива…",
"アーカイブ全体のサイズが対応範囲外です。":"Размер полного архивного образа не поддерживается.",
"アーカイブの全体イメージにESPブートローダーがありません。":"В полном архивном образе отсутствует загрузчик ESP.",
"ブートローダーのセグメントが許容範囲を超えています。":"Сегменты загрузчика выходят за допустимые границы.",
"ブートローダーのセグメントサイズが不正です。":"Некорректный размер сегмента загрузчика.",
"ブートローダーのサイズが許容範囲外です。":"Размер загрузчика выходит за допустимые границы.",
"ESPパーティションテーブルがありません。":"Таблица разделов ESP отсутствует.",
"ESPパーティションテーブルが破損しています。":"Таблица разделов ESP повреждена.",
"app0パーティションが対応するX4レイアウトと一致しません。":"Раздел app0 не соответствует поддерживаемой разметке X4.",
"全体イメージの構成、ブートローダー、app0パーティション、チップID、XOR、アプリ末尾SHA-256":"структура полного образа, загрузчик, раздел app0, ID чипа, XOR и SHA-256 приложения",
"公式アーカイブのSHA-256とダウンロード内容が一致しません。":"SHA-256, опубликованный официальным архивом, не совпадает с загруженным файлом.",
"公式アーカイブの過去版を選択しました。BINはESPイメージ構造を検証して保存します。":"Выбрана прошлая версия из официального архива. Перед сохранением BIN проверяется как образ ESP.",
"公式APIは新しい更新を案内していません。公式アーカイブの版を選択できます。":"Официальный API не сообщил о новой версии. Можно выбрать прошивку из официального архива.",
"公式アーカイブ · {type}":"официальный архив · {type}",
"\n公式アーカイブ提供のSHA-256：{state}\n検証範囲：{scope}":"\nSHA-256 опубликован архивом: {state}\nЧто проверено: {scope}",
"あり":"да",
"なし":"нет",
"\n最新配布：なし\n公式APIは更新を案内していません。公式アーカイブの過去版：{count}":"\nТекущая версия: нет\nОфициальный API не сообщил об обновлении. Прошлых версий в официальном архиве: {count}",
"公式アーカイブの配布情報を検証できません。":"Не удалось проверить список официального архива.",
"公式アーカイブの応答をJSONとして読み取れません。":"Не удалось прочитать ответ официального архива как JSON.",
"現行版のAPI照会に失敗しましたが、公式アーカイブの版を選択できます。":"Не удалось запросить текущую версию, но можно выбрать прошивку из официального архива.",
"現行版のAPI照会に失敗しました。取得済みの情報から版を選択してください。":"Не удалось запросить текущую версию. Выберите версию из уже полученной информации.",
"公式APIは更新を案内していません。公式アーカイブを取得できませんでした。":"Официальный API не сообщил об обновлении, а получить официальный архив не удалось.",
"検証済みBINを保存しています…":"Сохранение проверенного BIN…",
"このOTA種別には対応していません。":"Этот тип OTA не поддерживается.",
"XOTAの機種情報を読み取れません。":"Не удалось прочитать сведения об устройстве из XOTA.",
"対応するESPアプリイメージではありません。":"Это не поддерживаемый образ приложения ESP.",
"ESPイメージのXORチェックサムが一致しません。":"Контрольная сумма XOR образа ESP не совпадает.",
"ESPイメージ末尾のSHA-256が一致しません。":"SHA-256 в конце образа ESP не совпадает.",
"XOTA内部情報と配布情報が一致しません。":"Внутренние метаданные XOTA не совпадают со сведениями API.",
"抽出したBINのサイズまたはSHA-256が一致しません。保存を中止しました。":"Размер или SHA-256 извлечённого BIN не совпадает. Сохранение отменено.",
"まだ処理を実行していません。":"Операции ещё не выполнялись.",
"ログを保存できません。アプリフォルダの書き込み権限を確認してください。":"Не удалось сохранить журнал. Проверьте права записи в папку приложения.",
"設定・保存の確認":"Проверка настроек и сохранения",
"Licorice EN版を取得して、検証済みBINとして保存  /  アプリ v{version}":"Загрузка Licorice EN и сохранение проверенного BIN / Версия приложения {version}",
"公式APIが案内する配布FW":"Прошивка, предлагаемая официальным API",
"公式カタログのフルflashイメージ":"Полные flash-образы в официальном каталоге",
"再確認":"Проверить ещё раз",
"配布情報を未確認":"Сведения о прошивке ещё не получены",
"確認日時：—":"Время проверки: —",
"配布元の更新内容（原文）":"Описание обновления от производителя (оригинал)",
"配布情報の取得後に表示します。":"Появится после получения сведений о прошивке.",
"保存先":"Папка сохранения",
"変更…":"Изменить…",
"保存するファイル：配布情報の取得後に表示":"Сохраняемый файл появится после получения сведений о прошивке",
"配布情報を確認してください。":"Сначала проверьте сведения о прошивке.",
"BINをダウンロード":"Скачать BIN",
"XOTAをダウンロード":"Скачать оригинальный XOTA",
"XOTAを保存しました。":"Исходный XOTA сохранён.",
"XOTAの配布情報がありません。":"Для этой версии XOTA недоступен.",
"\nXOTA SHA-256：":"\nSHA-256 XOTA: ",
"アプリBIN":"BIN приложения",
"フルflashイメージ":"Полные образы",
"フルイメージをダウンロード":"Скачать полный образ",
"対象モードを変更しました。公式配布情報を再確認してください。":"Режим загрузки изменён. Повторно проверьте официальные версии.",
"公式カタログのフルflashイメージを選択しました。検証後、全体を保存します。":"Выбран полный flash-образ из официального каталога. После проверки сохранится весь файл.",
"Полный официальный flash-образ доступен. После проверки будет сохранён весь файл.":"Доступен полный официальный flash-образ. После проверки сохранится весь файл.",
"フルflashイメージのダウンロード・検証が完了しました。":"Загрузка и проверка полного flash-образа завершены.",
"\nフルイメージ保存：成功／全体サイズ・SHA-256・ESPイメージ構成の検証：成功／SHA-256：":"\nПолный образ сохранён: да / общий размер, SHA-256 и структура ESP-образа проверены: да / SHA-256: ",
"\nПолные образы в официальном каталоге: {count}":"\nПолные образы в официальном каталоге: {count}",
"В официальном каталоге нет полного образа для выбранной модели.":"В официальном каталоге нет полного образа для выбранной модели.",
"Полных образов для выбранной модели нет":"Для выбранной модели нет полного образа",
"Полный образ не опубликован":"Полный образ не опубликован",
"Для этой версии не опубликован полный flash-образ.":"Для этой версии не опубликован полный flash-образ.",
"Сохраняемый файл: —":"Сохраняемый файл: —",
"キャンセル":"Отмена",
"保存先を開く":"Открыть папку",
"設定":"Настройки",
"マニュアル・導入手順":"Руководство и установка",
"詳細・報告用情報":"Подробности и данные для отчёта",
"このアプリについて":"О приложении",
"非公式ツールです。公式配布物からアプリBINを抽出します。端末への書き込みはRescue OSから行ってください。":"Неофициальная утилита извлекает BIN из официального пакета. Записывайте прошивку на устройство через Rescue OS.",
"予期しないエラーが発生しました（{name}）。報告用情報を確認してください。":"Непредвиденная ошибка ({name}). Проверьте сведения для отчёта.",
"公式APIで配布情報を確認しています…":"Запрос сведений о прошивке к официальному API…",
"FWの保存先を選択":"Выберите папку для сохранения прошивки",
"保存先を選べません":"Не удалось использовать эту папку",
"フォルダが存在し、利用できるか確認してください。":"Убедитесь, что папка существует и доступна.",
"保存先を確認できません":"Не удалось проверить папку сохранения",
"保存先の権限と接続状態を確認してください。":"Проверьте права доступа и подключение папки.",
"同名ファイルの確認":"Проверка существующих файлов",
"ダウンロード中：{current:.2f} / {total:.2f} MiB":"Загрузка: {current:.2f} / {total:.2f} МиБ",
"不明":"неизвестно",
"更新内容の記載はありません。":"Описание обновления отсутствует.",
"配布情報を確認しました。保存先を確認し、ダウンロードしてください。":"Сведения о прошивке получены. Проверьте папку сохранения и запустите загрузку.",
"現在の配布物はありません":"Нет доступной прошивки",
"現在取得できる配布物がありません。時間をおいて再確認してください。":"Сейчас прошивка недоступна. Повторите проверку позже.",
"ダウンロード・検証完了。BINを保存しました。":"Загрузка и проверка завершены. BIN сохранён.",
"保存設定":"Настройки сохранения",
"BINに加えて保存するファイル":"Файлы, сохраняемые дополнительно к BIN",
"配布元のXOTAも保存する":"Сохранять исходный XOTA",
"取得情報JSONも保存する":"Сохранять JSON с метаданными",
"自動（Windowsの表示言語）":"Автоматически (язык интерфейса Windows)",
"設定を保存":"Сохранить настройки",
"報告用情報をコピー":"Скопировать данные для отчёта",
"マニュアル":"Руководство",
"処理中です":"Выполняется операция",
"処理の中止を要求して、終了を待ってから閉じますか？":"Отменить текущую операцию и закрыть приложение после её завершения?"
,"配布先の応答ヘッダーが不正です。":"Сервер загрузки вернул некорректные HTTP-заголовки."
,"通信を完了できませんでした。":"Не удалось завершить передачу данных."
,"XOTAの機種情報が不正です。":"Сведения об устройстве в XOTA некорректны."
,"ESPセグメントヘッダーが途中で切れています。":"Заголовок сегмента ESP повреждён или усечён."
,"ESPセグメントのサイズが不正です。":"Некорректный размер сегмента ESP."
,"ESPアプリ記述情報を確認できません。":"Не удалось найти описание приложения ESP."
,"ESPイメージの末尾サイズが不正です。":"Некорректный размер завершающей части образа ESP."
,"XOTAのサイズまたは先頭の形式が一致しません。":"Размер XOTA или формат заголовка не совпадает."
,"XOTA内部の対象機種が一致しません。":"Модель устройства внутри XOTA не совпадает с целевой."
,"設定を保存できません":"Не удалось сохранить настройки"
,"前回確認時の情報です。再確認中…":"Показаны данные предыдущей проверки. Выполняется повторная проверка…"
,"アプリのフォルダ / {path}":"Папка приложения / {path}"
,"前回確認時の情報：{time}":"Сведения предыдущей проверки: {time}"
,"\nエラー分類：{code}\n内容：{message}":"\nТип ошибки: {code}\nОписание: {message}"

,"保存するファイル：{name}":"Сохраняемый файл: {name}"
,"\n配布情報の取得：成功":"\nПолучение сведений о прошивке: успешно"
,"今回の照会では更新なしの応答でした。":"API сообщил, что обновлений нет."
,"保存するファイル：—":"Сохраняемый файл: —"
,"公式APIから「更新なし」の応答がありました。":"Официальный API сообщил об отсутствии обновлений."
,"\n配布情報：更新なし":"\nСведения о прошивке: обновлений нет"
,"　追加保存に問題があります。詳細をご確認ください。":" Дополнительное сохранение выполнено с ошибками. См. подробности."
,"追加保存について":"Дополнительные файлы"
,"未取得":"не получено"
,"保存先を開けません":"Не удалось открыть папку сохранения"
,"保存先フォルダが存在するか確認してください。":"Убедитесь, что папка сохранения существует."
,"配布ZIPの {path} を確認してください。":"См. файл {path} в ZIP-архиве релиза."
,"Xteink OS Downloader 開発用CLI":"Xteink OS Downloader — CLI для разработки"
,"同名ファイルを上書きする":"Перезаписывать файлы с совпадающими именами"
,"XOTA・取得情報も保存":"Сохранять также XOTA и метаданные"
,"現在取得できる配布物がありません。":"Сейчас прошивка недоступна. Повторите проверку позже."
,"ファイルを保存できません。空き容量・書き込み権限・ファイルが使用中でないか確認してください。":"Не удалось сохранить файл. Проверьте свободное место, права записи и не используется ли файл другой программой."
,"{app}\nアプリ v{version}\n\nXTEINK X4 Pro / X4 Classic用Licorice EN版ファームウェア取得ツール\nXTEINK非公式・開発版\n\nFWは公式Global配布先から取得します。\n本アプリは端末への書き込みや地域設定の変更を行いません。\n\n第三者表記：THIRD_PARTY_NOTICES.md":"{app}\nВерсия приложения {version}\n\nЗагрузчик прошивки Licorice EN для X4 Pro и X4 Classic\nНеофициальная разработка, не связанная с XTEINK\n\nПрошивка загружается с официального Global-сервера.\nПриложение не записывает данные на устройство и не меняет регион.\n\nСведения о сторонних компонентах: THIRD_PARTY_NOTICES.md"
,"この設定形式には未対応です。元の設定を保持し、自動上書きを停止しました。":"Формат файла настроек не поддерживается. Исходный файл сохранён, автоматическая перезапись отключена."
,"元の設定を安全に保管できないため、自動上書きを停止しています。":"Автоматическая перезапись отключена: не удалось безопасно сохранить исходные настройки."
,"設定ファイルが大きすぎます。元の設定を保持し、自動上書きを停止しました。":"Файл настроек слишком большой. Исходный файл сохранён, автоматическая перезапись отключена."
,"ESPチップ情報またはイメージのSHA-256設定が対応していません。":"Идентификатор чипа ESP или настройка SHA-256 образа не поддерживается."
,"設定を保存できませんでした。この操作で選んだ内容は今回の起動中は有効です。\nアプリフォルダの書き込み権限を確認してください。":"Не удалось сохранить настройки. Выбранные параметры действуют до закрытия приложения.\nПроверьте права записи в папку приложения."
,"設定を読み取れませんでした。元の設定を別名で保管し、初期設定で起動しました。":"Не удалось прочитать настройки. Исходный файл сохранён под другим именем; приложение запущено с настройками по умолчанию."
,"以下のファイルを、検証成功後に上書きしますか？\n\n":"Перезаписать следующие файлы после успешной проверки?\n\n"
,"確認：{checked}　配布日時（配布元表記）：{uploaded}":"Проверено: {checked} · Дата публикации (по данным сервера): {uploaded}"
,"中止を要求しました。通信や保存の終了を待っています…":"Запрошена отмена. Ожидание завершения передачи или сохранения…"
,"設定はEXEと同じフォルダの settings.json に保存します。\n取得情報には機種・版・取得元・検証結果を記録します。":"Настройки сохраняются в settings.json рядом с EXE.\nJSON с метаданными содержит модель, версию, источник и результаты проверки."
,"\nBIN保存：成功\nサイズ・SHA-256・ESPイメージ検証：成功\nSHA-256：":"\nСохранение BIN: успешно\nРазмер, SHA-256 и проверка образа ESP: успешно\nSHA-256: "
,"取得情報JSONを追加保存できませんでした。BINは保存済みです。":"Не удалось дополнительно сохранить JSON с метаданными. BIN сохранён."
,"検証済みBINの保存先。省略時は配布情報の照会のみ":"Папка для сохранения проверенного BIN. Если не указана, выполняется только запрос сведений о прошивке."
,"設定を読み取れませんでした。元の設定を保持し、自動上書きを停止しました。":"Не удалось прочитать настройки. Исходный файл сохранён, автоматическая перезапись отключена."
,"元のXOTAを追加保存できませんでした。BINは保存済みです。":"Не удалось дополнительно сохранить исходный XOTA. BIN сохранён."
,"配布先が示す転送サイズと照会結果が一致しません。再確認してください。":"Размер ответа сервера не совпадает с данными API. Повторите проверку."
,"保存先の設定が不正です。保存先を選び直してください。":"Некорректная папка сохранения. Выберите папку заново."

}
