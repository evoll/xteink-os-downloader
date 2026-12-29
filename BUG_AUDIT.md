# Xteink OS Downloader — bug audit

This record covers the Evoll fork. Earlier upstream changes remain available in Git history.

## Corrected defects

| Area | Defect | Correction and regression coverage |
|---|---|---|
| Device and channel | Wrong firmware offered when switching profiles | Separate API models, OTA types, encrypted metadata and URL validation. Python and JavaScript manifest tests. |
| Full images | Full BINs appeared in OTA history, or belonged to another device/channel | Separate full-package catalog, model/channel filtering and full-image names. Archive tests in both clients. |
| Full-image descriptions | OTA notes were attached to full-package records | Use only the selected full-package record's own notes. |
| History | Previously seen versions disappeared | Bounded local manifest history, VPS collection (50 per device/channel), and validated bundled Global links. Deduplicate versions within the selected profile. |
| Archive sizes | Imported links had unknown package sizes | Record CDN HEAD sizes where available; derive plaintext size from XOTA overhead and verify on download. |
| Desktop selectors | Wheel navigation cycled between items; selecting an older entry moved it to the top | Keep stable order and restore readonly comboboxes after requests. Current API version takes label precedence over server history. GUI tests exercise wheel boundaries and tab changes. |
| Web metadata | A pending OTA check blocked switching to full images | Cancel superseded requests, check request identity and apply deadlines; ignore stale results. |
| Web downloads | Previous BIN link remained after changing version | Clear prepared download and fallback state; revoke obsolete object URLs. |
| XOTA-only download | No direct original-package choice | Compact menu in application mode; hidden in full-image mode. Desktop verifies the original bytes before writing; web opens the official CDN URL directly. |
| Source integrity | Invalid target, incomplete package, malformed metadata, incorrect SHA-256 or ESP image | Reject before committing verified output. Full images also validate layout and available source checksum. |
| Saving | Cancellation, filename conflicts and failed optional writes | Atomic writes, explicit overwrite consent, partial-success warnings for optional extras. |
| Settings and network | Broken JSON, malformed manifests, slow transfers, missing optional fields | Bounded parsing and transfers, recovery of settings, useful errors and cancellation. |
| CORS | Unexpected hosts, paths and origins could expose a general proxy | Exact origin, official API/CDN allowlists, bounded redirects, rate and size limits. Proxy tests cover accepted and rejected routes. |
| Branding | Generic title-bar icon and different desktop/web artwork | Shared artwork and multi-resolution ICO; tests verify PNG dimensions, ICO sizes and Tk image loading. |

## Validation

- `python -m unittest discover -s tests -v` covers firmware parsing, decryption, archive layout, storage, localization and GUI regressions.
- `node --test tests/*.test.mjs` covers web firmware and request control.
- `npm test --prefix proxy` covers bridge and collector behavior.
- Windows CI runs widget tests and builds the portable EXE. The tests use synthetic firmware fixtures, not vendor binaries.
- New development work is isolated on `dev`; GitHub Pages remains on `main`.

## Remaining limitations

Historical CDN links may expire or disappear. The collector cannot recover versions it never observed, and a full image may lack a published SHA-256. Real-device installation and boot of every supported firmware have not been independently verified by the project. This utility does not flash devices. Test status should be checked for the exact commit or release rather than inferred from this document.
