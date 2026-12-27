# Development workflow

- Develop new versions on `dev`. Keep `main` unchanged during development.
- Run the Python, web and proxy tests and verify the Windows build before
  proposing a merge to `main`. Merge only after testing is complete.
- The `release-dev.yml` workflow publishes Windows prereleases from `dev`
  with unique tags. Do not reuse stable tags or delete existing releases.
- GitHub Pages deploys from `main`. Do not deploy development changes to it.
- Store historical firmware URLs and metadata only. Never commit firmware
  binaries. Keep device, channel and full-image records separate.
- Treat external catalog data as untrusted. Validate the official host,
  model, OTA type and published SHA-256 before saving a BIN.
