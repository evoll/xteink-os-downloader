Xteink OS Downloader v0.3.1 (portable release)

This fork supports XTEINK X4 Pro and X4 Classic and two Global firmware channels:
- Licorice EN (Global) — default
- XT/XTOS (Global)

The Windows portable ZIP is built from this repository's current source. Extract the whole ZIP to a writable folder, then run XteinkOSDownloader.exe.
You don't need to install Python. Settings are saved next to the EXE.
The UI is available in Japanese, English and Russian. It follows the Windows display language by default.
To change it: Settings > 表示言語 / Language, then restart the app.

1. Select the device and firmware channel.
2. Check the release information returned by the official Global API and the destination.
3. Click "Download BIN".
4. Wait until the status reads "Downloaded and verified".
5. Click "Open folder" to find the verified BIN.

For details, open docs/en/index.html, docs/index.html or docs/ru/index.html.

Rescue OS (release article by its author "E", in Japanese):
https://note.com/ample_zephyr2723/n/necd67d1bccb3
See the download section of the article. The installation guide is written for X4 Pro; installation on X4 Classic has not been verified.

Target: X4 Pro / X4 Classic, selected Global channel.
Unofficial tool. It downloads and verifies firmware but does not write to the device or change its region setting.
Installing or booting the produced BIN on a real device has not been verified.
The app is released under the MIT License. See LICENSE and THIRD_PARTY_NOTICES.md.
Source and releases: https://github.com/evoll/licorice-en-downloader
Online manual: https://evoll.github.io/licorice-en-downloader/manual/en/
