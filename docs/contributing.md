# Contributing

Contributions are welcome. Open a focused issue before a large change. Include expected behavior, reproduction steps, platform/runtime versions, and redacted logs. Do not include private Instagram content, account JSON, OAuth material, local databases, or browser profiles.

## Local checks

```powershell
npm ci
npm run lint
npm run test:progress
npm run test:desktop
npm run build
```

Backend checks, from the repository root:

```powershell
$env:PYTHONPATH = (Join-Path $PWD "backend")
backend\.venv\Scripts\python.exe -m compileall -q backend\app
backend\.venv\Scripts\python.exe -m pytest backend\tests -q
```

Backend tests should use temporary SQLite databases and mock Meta, Ollama, `yt-dlp`, FFmpeg/FFprobe, and scheduler subprocess calls. Do not make CI depend on real credentials, public videos, or publishing.

## Pull requests

- Explain scope and user-visible behavior.
- Keep download, analysis, render, approval, and publishing status separate.
- Add focused regression tests for fixes.
- Update documentation and environment examples when configuration changes.
- Confirm `.env`, generated media, SQLite, logs, user assets, and account sessions are not staged.
- Never submit a live Instagram publishing action as a test.

## Style and review

Use the existing TypeScript/React and Python conventions. Keep API URLs centralized in `lib/api-client.ts`, backend routes modular, and long-running work in bounded workers. Avoid unrelated refactors and new runtime dependencies. A maintainer should review security and licensing impact before merging integrations.
