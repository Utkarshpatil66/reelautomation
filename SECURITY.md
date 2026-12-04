# Security Policy

## Supported versions

There is no tagged stable release yet. Security fixes are intended for the current default development branch.

## Reporting a vulnerability

Please do not report a vulnerability in a public issue. Once the GitHub repository is created, maintainers should enable GitHub private vulnerability reporting / Security Advisories; use that private channel. Until it is available, contact a maintainer privately through an established channel and do not include exploit details publicly.

Do not attach `.env`, Meta credentials/tokens, OAuth codes/cookies/state, SQLite files, browser profiles, logs with private data, or user videos to a report. Share only the minimum redacted evidence needed to reproduce the issue.

## Security-sensitive areas

- OAuth state, callback handling, DPAPI token encryption, and log redaction.
- Local API binding/CORS and Electron process lifecycle.
- URL and filesystem validation for acquisition, uploads, renderer output, and deletion.
- `yt-dlp`, FFmpeg, local Ollama, and the external Meta Scheduler process boundary.

The application is local-first but not a security boundary against other software running as the same Windows user. Treat the SQLite database, local logs, media, and scheduler profile as private user data.
