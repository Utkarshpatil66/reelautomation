# ReelAutomation

**Open-source AI-powered Instagram Reel automation platform.**

ReelAutomation is a local-first workspace for taking a short video from an authorized source or manual upload through local AI analysis, headline selection, branded rendering, human approval, and scheduled-content handoff. The application keeps video files on the workstation and stores workflow records in SQLite.

> **Project status:** This is an actively developed Windows-first project. Local video processing and the approval/scheduling workflow are implemented. Meta OAuth and live scheduling depend on external Meta configuration and a separate Meta Scheduler browser automation project; a successful live Instagram connection and real scheduled post have not been verified for this public release. Review [Open Source Readiness](OPEN_SOURCE_READINESS.md) before relying on any integration.

## What it does

- Submit supported Instagram Reel and YouTube Shorts URLs, or upload a video you have permission to use.
- Acquire accessible public videos with `yt-dlp`; show progress and retain a manual-upload path for unavailable/authenticated content.
- Analyze representative frames using a locally running Ollama vision model.
- Review the generated summary and two content-based headline suggestions.
- Configure a brand template and render an edited MP4 with FFmpeg.
- Review rendered videos in the Approval Centre and approve, reject, restore, or undo the latest decision.
- Prepare a caption draft, choose Instagram/Facebook destinations, and queue approved renders for the external Meta Scheduler CLI.
- Inspect job outcomes and retry eligible failed jobs; uncertain schedule actions are held for manual verification.
- Run as a Windows Electron desktop app with local FastAPI and Next.js services.

The app does not include a direct Instagram Graph API publishing implementation. Connecting an Instagram account through Meta OAuth and scheduling through the external CLI are separate features with separate credential/session handling.

## Screenshots

No reviewed, publishable screenshots are included yet. See [`docs/screenshots/README.md`](docs/screenshots/README.md) for the requested Dashboard, AI analysis, Approval Centre, scheduling, and publishing-workflow screenshots. Please provide sanitized screenshots before release; do not use private account data, private reels, or tokens.

## Architecture

```mermaid
flowchart LR
  U[User] --> UI[Next.js App Router UI]
  UI -->|HTTP JSON / media| API[FastAPI]
  API --> DB[(SQLite workflow database)]
  API -->|authorized URL| YTDLP[yt-dlp acquisition]
  YTDLP --> RAW[Local original videos]
  RAW --> FFMPEG[FFmpeg / FFprobe]
  FFMPEG --> FRAMES[Temporary representative frames]
  FRAMES --> OLLAMA[Local Ollama vision model]
  OLLAMA --> DB
  DB --> RENDER[FFmpeg branded renderer]
  RAW --> RENDER
  RENDER --> EDITED[Local rendered videos]
  EDITED --> REVIEW[Approval Centre]
  REVIEW -->|approved render + caption + platforms + time| JOB[Publishing job worker]
  JOB --> CLI[External Meta Scheduler CLI]
  CLI --> MBS[Meta Business Suite]
  MBS -->|scheduler confirmation/checkpoint| JOB
  API -. separate OAuth connection .-> META[Meta Login for Business]
  META -. encrypted local credential .-> DB
  DESKTOP[Electron service manager] --> UI
  DESKTOP --> API
  DESKTOP --> OLLAMA
```

For the full data model, status boundaries, and deployment flow see [`PROJECT_ARCHITECTURE.md`](PROJECT_ARCHITECTURE.md) and [`docs/architecture.md`](docs/architecture.md).

## Technology

| Area | Technology |
| --- | --- |
| Frontend | Next.js App Router, React, TypeScript, Tailwind CSS, Lucide React |
| Desktop shell | Electron |
| Backend API | Python, FastAPI, Pydantic, SQLAlchemy |
| Workflow storage | SQLite; uploaded and rendered media remain files |
| Video acquisition | `yt-dlp` |
| Analysis | Ollama vision-language model (default `llava`) |
| Frame extraction and rendering | FFmpeg and FFprobe |
| Scheduling bridge | External Meta Scheduler Node.js CLI |

## Project layout

```text
app/                    Next.js routes and global styles
components/             Dashboard, forms, queue, approval, settings UI
lib/                    Frontend API client, types, and shared helpers
backend/app/             FastAPI app, routes, SQLAlchemy models, services
backend/tests/           Mocked backend tests
electron/                Windows desktop lifecycle and service manager
docs/                    Setup, integration, architecture, and contributor docs
.github/                 Issue/PR templates and CI
```

## Requirements

Development is documented for Windows 10/11. Use:

- Node.js `>=20.9` and npm.
- Python `>=3.10` (the current Windows desktop packaging flow bundles Python 3.10).
- FFmpeg and FFprobe on `PATH` for frame extraction, previews, and video rendering.
- Ollama plus a compatible vision model for local AI analysis.
- A separate Meta Scheduler checkout and its configured account/session only if you want to test scheduling.
- A Meta Developer app and an Instagram professional account assigned to a business portfolio only if you want to attempt the separate OAuth connection.

The Electron installer currently targets Windows x64. Docker is not provided: the desktop app relies on local Ollama, FFmpeg, a Windows DPAPI-protected OAuth credential, and an external browser session.

## Installation and local development

### 1. Install frontend packages

From the project root:

```powershell
npm ci
Copy-Item .env.local.example .env.local
```

`NEXT_PUBLIC_API_BASE_URL` is a build-time/public frontend setting; its safe local example points to `http://127.0.0.1:8000/api`. Do not put secrets in any `NEXT_PUBLIC_*` variable.

### 2. Configure and start FastAPI

In a second PowerShell terminal:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The API creates or safely extends its SQLite schema at startup. By default, the database and local media live in `backend/data/`. Do not copy that runtime directory into a public source repository.

### 3. Start the frontend

In a third terminal, from the project root:

```powershell
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). The backend health endpoint is [http://127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health); interactive API docs are at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

For a desktop development launch after dependencies and the backend virtual environment are prepared, run `npm run desktop`. Electron starts Ollama, waits for FastAPI health, then starts/checks the dashboard. Use **Start All**, **Restart All**, **Stop All**, and **Minimize** in the desktop UI as needed.

Detailed setup and configuration: [`docs/installation.md`](docs/installation.md), [`docs/configuration.md`](docs/configuration.md).

## Configure integrations

Copy [`backend/.env.example`](backend/.env.example) to `backend/.env` and set only the values needed for your local setup. The example contains safe placeholders; never commit `.env`.

### Local AI

Install Ollama, then fetch a vision model:

```powershell
ollama pull llava
ollama list
```

The default endpoint is `http://127.0.0.1:11434`. Check the Settings page for connection and model status. AI processing stays local; the application has no paid-cloud fallback.

### Meta OAuth connection

The optional OAuth flow uses the Meta Login for Business configuration set up for Instagram Unified Login. It requires an HTTPS callback registered against that configuration, app credentials, and appropriate Meta business/account setup. The token is encrypted with Windows DPAPI before SQLite persistence. See [`docs/meta-setup.md`](docs/meta-setup.md) and [`docs/instagram-integration.md`](docs/instagram-integration.md).

The OAuth connection is **not** the scheduler's login session. The scheduler CLI uses its own external account configuration and persistent browser profile. The OAuth flow has not been confirmed successful for this release; do not assume the account is connected until Settings reports it after a real authorization.

### External Meta Scheduler

Scheduling requires a separate Meta Scheduler project configured with an account and an authorized Meta Business Suite browser session. Set `META_SCHEDULER_PATH`, `META_SCHEDULER_ACCOUNT`, and optionally `META_SCHEDULER_NODE` in `backend/.env`. The bridge stages the approved rendered video and caption, passes selected platforms and a scheduled time to the CLI, and records the CLI result. It does not turn the OAuth token into a direct publishing token.

The scheduler source is not included or redistributed here. See [`docs/scheduling.md`](docs/scheduling.md) and [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md). Dry-run and test behavior must be verified before a live job; never use a live Schedule action as a CI test.

## Workflow

1. **Submit:** enter a supported URL and confirm you own or have permission to use it, or upload a video manually.
2. **Acquire:** yt-dlp retrieves accessible content in a bounded background worker. Unsupported or restricted sources need a manual upload.
3. **Analyze:** FFmpeg samples temporary frames; Ollama returns a validated summary and two headline suggestions. The user reviews and saves a headline.
4. **Render:** choose a saved brand template; FFmpeg creates an edited MP4 while preserving the original.
5. **Approve:** review the rendered output. Only successfully rendered reels can enter the Approval Centre. Approval never publishes automatically.
6. **Schedule:** approved rendered reels can be given a caption, destination(s), and a time in Meta's supported scheduling window. A background worker invokes the configured external CLI. The final schedule result is reported only after the scheduler's confirmation/checkpoint; ambiguous cases require manual verification.

See the workflow guides: [AI pipeline](docs/ai-pipeline.md), [Approval Centre](docs/approval-centre.md), [Scheduling](docs/scheduling.md).

## Tests and production builds

Frontend checks:

```powershell
npm run lint
npm run test:progress
npm run test:desktop
npm run build
```

Backend checks from the project root (PowerShell):

```powershell
$env:PYTHONPATH = (Join-Path $PWD "backend")
backend\.venv\Scripts\python.exe -m compileall -q backend\app
backend\.venv\Scripts\python.exe -m pytest backend\tests -q
```

The tests mock Meta and model responses and do not publish to Instagram. See [`docs/contributing.md`](docs/contributing.md) for CI and contribution practices.

For the Windows installer:

```powershell
npm run desktop:installer
```

The installer is written to `dist/ReelAutomation-Setup-0.1.0.exe`. Runtime data, `.env` files, uploads, scheduler accounts, and browser sessions are excluded from the source repository and installer resources; per-user setup is described in [`docs/installation.md`](docs/installation.md).

## Troubleshooting

- **Frontend cannot reach FastAPI:** check that port 8000 is serving this app and `/api/health` returns `200`; verify `.env.local` points to `http://127.0.0.1:8000/api`. Packaged Electron waits for backend health before opening the dashboard.
- **Ollama unavailable/model missing:** start Ollama, verify `/api/tags`, pull the model named by `OLLAMA_VISION_MODEL`, and restart the backend.
- **FFmpeg/FFprobe missing:** add their `bin` directory to Windows `PATH`, open a new terminal, and verify both commands.
- **Analysis failure:** inspect the queue's readable error; verify the local model is present, video is readable, and FFmpeg is available; retry only after correcting the cause.
- **Scheduling unavailable:** confirm the scheduler path, account config, Node runtime, browser session, and Meta's scheduling window. For an uncertain outcome, inspect Meta Business Suite before retrying.
- **Instagram disconnected:** inspect the Settings connection state and safe backend diagnostics. Verify the Meta configuration and HTTPS callback. Do not share OAuth logs, tokens, cookies, state, or `.env` contents publicly.

More cases: [`docs/troubleshooting.md`](docs/troubleshooting.md).

## Roadmap

- Confirm and document a repeatable real Meta OAuth connection path.
- Complete a maintainer-supervised live scheduling verification on a test account.
- Add reviewed, privacy-safe product screenshots and a demo clip.
- Provide pinned Python dependency constraints and a repeatable release build.
- Improve automated startup/runtime recovery and documented platform support.
- Add optional provider abstractions only when a real, tested need exists.

## Contributing

Bug reports and focused pull requests are welcome. Read [`CONTRIBUTING.md`](CONTRIBUTING.md), run the frontend and backend checks, and never include secrets, databases, user videos, or browser profiles in a contribution.

## License

The original ReelAutomation code is proposed for release under the MIT License; see [`LICENSE`](LICENSE). Third-party packages, bundled runtime components, brand assets, and the separate Meta Scheduler project retain their own licenses and attribution requirements. Review [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md) and the pending ownership notes in [`OPEN_SOURCE_READINESS.md`](OPEN_SOURCE_READINESS.md) before publication.

## Acknowledgements

Thanks to the maintainers of Next.js, React, FastAPI, SQLAlchemy, Pydantic, Ollama, yt-dlp, FFmpeg, Electron, and the open-source tools listed in [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md). Meta and Instagram are trademarks of Meta Platforms, Inc.; this project is not affiliated with or endorsed by Meta.
