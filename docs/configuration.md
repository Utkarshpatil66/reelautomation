# Configuration

Copy `backend/.env.example` to `backend/.env` for development. Electron packaged mode reads `%APPDATA%\reelautomation\backend\.env`. Copy `.env.local.example` to root `.env.local` for the Next.js development frontend. These real configuration files are ignored by Git. Never put a secret in a `NEXT_PUBLIC_*` value.

| Variable | Default/example | Purpose |
| --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | `http://127.0.0.1:8000/api` | Public frontend base URL for FastAPI. It is compiled into the Next.js production bundle. |
| `NEXT_PUBLIC_INSTAGRAM_CONNECT_URL` | unset | Optional public URL for Meta OAuth connect; use only when the OAuth backend is exposed on a configured HTTPS origin. |
| `FRONTEND_ORIGINS` | `http://localhost:3000` | Comma-separated exact origins allowed by FastAPI CORS. |
| `FRONTEND_BASE_URL` | `http://localhost:3000` | Settings URL used after OAuth callback. |
| `DATABASE_URL` | SQLite under the data directory | Optional SQLAlchemy database URL; the supported default is local SQLite. |
| `REELAUTOMATION_DATA_DIR` | `backend/data` | Optional local data directory. Electron sets this for its per-user packaged data. |
| `REELAUTOMATION_ENV_FILE` | unset | Internal Electron override selecting the packaged `.env` file; usually do not set manually. |
| `LOG_LEVEL` | `INFO` | Python logging level. Keep logs local and review/redact before sharing. |
| `META_APP_ID` | empty | Meta Developer app ID used by the OAuth backend. |
| `META_APP_SECRET` | empty | Meta Developer app secret; server-side only. |
| `META_CONFIG_ID` | empty | Login for Business configuration ID for the selected Unified Login configuration. |
| `META_REDIRECT_URI` | safe example URL | HTTPS callback registered in that exact Meta configuration. |
| `META_AUTH_BASE_URL` | `https://www.facebook.com` | Meta authorization host. |
| `META_API_BASE_URL` | `https://graph.facebook.com` | Meta Graph API host. |
| `META_API_VERSION` | `v27.0` | Graph API version used by the implementation. |
| `META_INSTAGRAM_USERNAME` | safe example account | Optional target professional account used to select a returned account. |
| `META_SCHEDULER_PATH` | empty example path | Separate local Meta Scheduler project directory; required to process scheduling jobs. |
| `META_SCHEDULER_ACCOUNT` | empty | Account config name under the scheduler project's `accounts/` directory. |
| `META_SCHEDULER_NODE` | `node` | Node executable used to start the external scheduler CLI. |
| `META_SCHEDULER_TIMEOUT_SECONDS` | `900` | Maximum CLI execution duration (minimum enforced by code is 30 seconds). |
| `YT_DLP_SOCKET_TIMEOUT` | `30` | Acquisition network socket timeout in seconds. |
| `ACQUISITION_STALE_SECONDS` | `1800` | Age after which stale downloads are marked failed. |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Local Ollama API. |
| `OLLAMA_VISION_MODEL` | `llava` | Installed Ollama vision model name. |
| `OLLAMA_TIMEOUT_SECONDS` | `1200` | Analysis request timeout; code enforces a 60-second minimum. |
| `OLLAMA_NUM_CTX` | `12288` | Context size, clamped in code to 4096–16384. |
| `OLLAMA_NUM_PREDICT` | `3072` | Output token budget, clamped in code to 512–4096. |
| `ANALYSIS_STALE_SECONDS` | `3600` | Stale analysis threshold; code enforces a 300-second minimum. |
| `RENDER_TIMEOUT_SECONDS` | `3600` | Render timeout; code enforces a 120-second minimum. |
| `RENDER_STALE_SECONDS` | `3600` | Stale render threshold; code enforces a 300-second minimum. |
| `STORAGE_CLEANUP_INTERVAL_SECONDS` | `86400` | Automatic storage cleanup interval; code enforces at least one hour. |

For local Meta setup, see [Meta setup](meta-setup.md). For developer and installer setup, see [Installation](installation.md).
