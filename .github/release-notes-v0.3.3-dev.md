## Xteink OS Downloader 0.3.3 development build

- Adds a bundled Global OTA link catalog from the unofficial XTEINK Firmware Archive.
- Keeps device and channel selection separate. Full flash images remain in their own tab.
- Verifies downloaded XOTA metadata and the published application SHA-256 before saving a BIN.
- The archive does not host firmware. Older links may no longer be available.
- Keeps firmware selection order stable while scrolling and selecting archived releases.
- Adds original-XOTA-only downloads through the arrow beside Download BIN.
- Avoids unnecessary OTA requests in the full-image desktop tab and clears stale web download links when the selected firmware changes.

- Restores white readonly firmware selectors, labels the current API version even when the server also archived it, and hides the compact XOTA arrow in full-image mode.

- Adds the new unified Xteink OS Downloader app icon, window icon, header and web favicon.

- Rewrites the project documentation in English, with complete Russian and Japanese READMEs and manuals, separate device profiles and retained upstream/Evoll copyright notices.

This is a test prerelease from dev. GitHub Pages continues to publish from main after testing and merge.
