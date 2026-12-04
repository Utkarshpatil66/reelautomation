# ReelAutomation Architecture

## Scope and status

ReelAutomation is a Windows-first, local application composed of a Next.js interface, FastAPI backend, SQLite database, local media files, and optional local/external tools. The code provides an end-to-end workflow and mocked tests. The direct Meta OAuth connection has not been independently verified against a live account in this release, and a real scheduled Reel has not been confirmed. Scheduling is delegated to a separate Meta Scheduler CLI; it is not direct Graph API publishing.

## Components

```mermaid
flowchart TB
  person[Creator / reviewer]
  electron[Electron desktop shell<br/>service health + lifecycle]
  next[Next.js App Router<br/>Dashboard, queue, approval, settings]
  api[FastAPI REST API<br/>validation + background dispatch]
  sqlite[(SQLite<br/>reels, templates, approval, jobs, OAuth metadata)]
  media[(Local files<br/>original, edited, temporary)]
  downloader[yt-dlp worker]
  ffmpeg[FFmpeg + FFprobe]
  ollama[Ollama vision-language model]
  scheduler[External Meta Scheduler CLI<br/>Playwright + account profile]
  meta[Meta Business Suite]
  oauth[Meta Login for Business / Unified Login]

  person --> electron
  electron --> next
  electron --> api
  electron -. starts/checks .-> ollama
  next <-->|HTTP JSON and local media| api
  api <--> sqlite
  api --> downloader
  downloader --> media
  media --> ffmpeg
  ffmpeg -->|temporary sampled frames| ollama
  ollama -->|summary/headlines| api
  ffmpeg -->|rendered MP4| media
  person -->|review + decision| next
  api -->|approved render + caption + destinations + time| scheduler
  scheduler -->|browser-assisted scheduling| meta
  meta -->|explicit confirmation/checkpoint| scheduler
  scheduler -->|status/log/checkpoint| api
  next -->|Connect Instagram| oauth
  oauth -->|encrypted credential metadata| sqlite
```

## Reel data flow

1. The frontend validates and submits an Instagram/YouTube URL or sends a manually uploaded file request. The backend checks supported domains and records the Reel in SQLite. Duplicate source URLs are rejected or return the existing record according to the endpoint.
2. If the user confirms permission to acquire the source, a bounded `yt-dlp` worker retrieves it into the backend data directory. Download state and progress are stored separately from analysis and approval state. A manual upload is available when retrieval is unavailable or not permitted.
3. When a local video is ready, the analysis worker uses FFprobe for duration and FFmpeg to sample eight spread-out frames. Temporary frames are cleaned up after analysis. The Ollama service returns a validated summary, observations, uncertainty notes, two headlines, and a recommendation. The creator may edit or select a headline.
4. The rendering worker reads the chosen headline, template configuration, original video, and local assets. FFmpeg produces an edited MP4 in the local edited-media directory; the original remains separate.
5. Only a rendered video with a valid local file may enter approval. The reviewer approves or rejects it; approval state is stored on the same Reel row and is not a publishing status.
6. A publishing job can be created only for an approved Reel with an existing completed render. A background worker stages the rendered file and final caption, and passes the selected platforms and requested time to the external CLI configured by `META_SCHEDULER_PATH`. The scheduler has its own account configuration and browser session. The job becomes `scheduled` only when the scheduler supplies its recognized confirmation/checkpoint. An ambiguous action is `needs_verification`; automatic resubmission is disabled in that case.

## Storage boundaries

- SQLite stores Reel metadata, analysis results, template settings, approval decisions, OAuth metadata, and publishing-job state. The schema is created and extended with additive startup checks in `backend/app/main.py`; there is no Alembic migration history at present.
- Original downloads, manual uploads, rendered videos, branding assets, temporary analysis frames, job checkpoints, logs, and OAuth diagnostic logs are files. Runtime storage defaults to `backend/data/` in development and a per-user app-data directory in packaged Electron mode.
- The Meta Scheduler project, its account JSON, and its persistent browser profile are outside this repository. They are not part of the SQLite database or ReelAutomation installer.

## Instagram connection vs. scheduling

Meta OAuth uses a Login for Business/Instagram Unified Login configuration. Its access token is encrypted locally with Windows DPAPI. The scheduler bridge does not consume this token: it invokes a separate CLI that uses its own Meta Business Suite session. The OAuth connection and the scheduler therefore have independent setup, status, and failure modes. Neither is described as verified live publishing until a real authorized test is completed.

## Main entry points

- Electron lifecycle and service ordering: `electron/main.cjs`, `electron/service-manager.cjs`.
- Frontend route shell and client: `app/`, `components/`, `lib/api-client.ts`.
- FastAPI initialization, schema creation, and routers: `backend/app/main.py`.
- ORM models: `backend/app/models.py`.
- Acquisition, analysis, rendering, cleanup, and scheduling workers: `backend/app/services/`.
- API routes: `backend/app/routes/`.
- Mocked backend and desktop tests: `backend/tests/`, `electron/tests/`, `lib/`.

See [`docs/architecture.md`](docs/architecture.md) for component responsibilities and [`docs/scheduling.md`](docs/scheduling.md) for the external scheduling boundary.
