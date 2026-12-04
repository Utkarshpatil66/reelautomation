# Troubleshooting

## Dashboard says it cannot reach FastAPI

1. Check `http://127.0.0.1:8000/api/health` returns HTTP 200.
2. Confirm the backend process is the ReelAutomation backend and has not exhausted its SQLite connection pool.
3. Confirm root `.env.local` / packaged frontend uses `http://127.0.0.1:8000/api`; public `NEXT_PUBLIC_*` values are compiled into the production bundle, so rebuild/reinstall after changing them.
4. In packaged Electron mode, the dashboard starts after FastAPI health. Use Start All/Restart All after resolving a backend error.
5. Check local service logs under Electron user-data `logs/` or backend data logs. Redact tokens, paths, codes, and private URLs before sharing.

## Ollama cannot connect

Verify Ollama is running and `http://127.0.0.1:11434/api/tags` responds. Confirm the configured model appears in the response, then compare it with `OLLAMA_VISION_MODEL`. The backend normalizes the default localhost Ollama endpoint to IPv4. Restart the backend after changing its `.env`.

## Missing FFmpeg or FFprobe

Run `ffmpeg -version` and `ffprobe -version` in a newly opened PowerShell window. Add the install's `bin` folder to `PATH` if either command is missing, then restart the backend. Do not replace the original media while diagnosing a render.

## Video retrieval fails

Check that the source is accessible without login and the user has permission to download/use it. The app intentionally does not bypass authentication, privacy, DRM, paywalls, geographic restrictions, or cookies. Use manual upload for a permitted file when public retrieval is unavailable.

## AI response fails

Check Ollama/model availability, review the readable queue error, verify FFmpeg/FFprobe and video integrity, and retry only after correcting the issue. The analyzer samples frames and can miss content outside those samples. Human review is required.

## Scheduler configuration or uncertain result

Verify `META_SCHEDULER_PATH`, `META_SCHEDULER_ACCOUNT`, Node, account config, browser session, and schedule window. If a job is `needs_verification`, inspect the account's scheduled content before taking any action. Never assume a UI timeout means Meta did not schedule the post.

## Meta OAuth disconnected

Verify the exact selected Unified Login configuration, HTTPS callback, app credentials, and account/business assignment. Do not share `.env`, OAuth logs, database files, authorization codes, cookies, or tokens. Use safe stage/status diagnostics only. OAuth and scheduler connection states are independent.
