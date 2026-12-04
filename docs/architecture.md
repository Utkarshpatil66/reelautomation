# Architecture

See the root [PROJECT_ARCHITECTURE.md](../PROJECT_ARCHITECTURE.md) for the full Mermaid diagram and data-flow description.

## Frontend and API

Next.js App Router renders the dashboard sections and client components. Components use the shared `lib/api-client.ts` module for FastAPI requests. In the local desktop app the frontend calls the loopback API at `http://127.0.0.1:8000/api`; FastAPI allows the configured frontend origin through CORS. The API returns metadata/status as JSON and serves original and edited media through Reel-specific routes rather than exposing a public static uploads directory.

Electron owns local service startup and shutdown. It checks the backend health endpoint and OpenAPI title before it marks FastAPI ready, then starts/checks the dashboard. It also checks Ollama and warms the configured local model. The publishing worker runs inside FastAPI; it is not a separate service process.

## Database and files

SQLAlchemy models store Reels, templates, Instagram credentials/state, storage settings, and publishing jobs in SQLite. Database rows refer to media files; binary videos and images are not stored in SQLite. Startup calls `Base.metadata.create_all` and contains additive SQLite column updates for earlier versions. There are no versioned migration scripts yet, so back up the database before upgrades and treat a future move to Alembic as roadmap work.

## Status boundaries

Download/acquisition status, AI analysis status, render status, approval status, and publishing-job status are distinct. Approval (`pending`, `approved`, `rejected`) never means a Reel is scheduled. Publishing-job statuses include queued/running and terminal outcomes such as scheduled, failed, dry-run-completed, cancelled, and needs-verification. A Reel is eligible to schedule only after approval and a valid rendered file.

## Local and external services

`yt-dlp`, FFmpeg/FFprobe, and Ollama are local programs. Meta Scheduler is a separate CLI project selected by environment configuration. Meta OAuth is a distinct API flow; the scheduler uses its own persistent browser profile. None of these external tools or their credentials/profile data are committed in this repository.
