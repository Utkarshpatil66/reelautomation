# Installation

## Supported setup

The documented desktop release target is Windows x64. Development uses Node.js `>=20.9`, Python `>=3.10`, and npm. FFmpeg and FFprobe are required for analysis/rendering. Ollama is optional until AI analysis is used. The desktop installer does not bundle user credentials, SQLite data, video files, Meta Scheduler, Ollama, or FFmpeg.

## Development install

From the repository root in PowerShell:

```powershell
npm ci
Copy-Item .env.local.example .env.local
```

Prepare FastAPI in a second terminal:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Start the Next.js UI in a third terminal from the repository root:

```powershell
npm run dev
```

Open `http://localhost:3000`. FastAPI health and documentation are at `http://127.0.0.1:8000/api/health` and `/docs`. Configure the exact frontend origin in `FRONTEND_ORIGINS` if using another hostname or port.

## Local tools

### Ollama

Install Ollama for Windows, start its local service, then:

```powershell
ollama pull llava
ollama list
Invoke-RestMethod http://127.0.0.1:11434/api/tags
```

The backend defaults to `http://127.0.0.1:11434`; set `OLLAMA_VISION_MODEL` to a compatible installed vision-language model if using another model.

### FFmpeg and FFprobe

Install a trusted Windows FFmpeg build and add its `bin` directory to `PATH`. Verify in a new terminal:

```powershell
ffmpeg -version
ffprobe -version
```

FFmpeg distributions have different build flags and licenses. ReelAutomation does not redistribute FFmpeg; review the license of the build you install.

## Electron development and installer

After installing Node and backend dependencies, from the root:

```powershell
npm run desktop
```

To create an unpacked app or Windows NSIS installer:

```powershell
npm run desktop:pack
npm run desktop:installer
```

The installer is emitted to `dist/ReelAutomation-Setup-0.1.0.exe`. It bundles the Electron host, standalone Next.js server, and Python backend/runtime. SQLite, `.env`, uploads/renders, and the external Meta Scheduler profile remain per-user/runtime data. After installation, create `%APPDATA%\reelautomation\backend\.env` from `backend/.env.example` and set local configuration. The app preserves existing per-user app data on upgrade/uninstall; back it up separately.

## Database initialization and upgrades

The backend creates `backend/data/reelautomation.db` on first development startup. In the packaged app the Electron host sets the data directory beneath `%APPDATA%\reelautomation\backend\data`. Existing schemas are extended additively in `ensure_schema`; no Alembic migrations are present. Back up the SQLite database and media directories before upgrading or manually moving data.

## Tests

See the root README and [Contributing](contributing.md) for lint/build/test commands. CI mocks networked Meta/Ollama behaviors; it does not log in, download real videos, or schedule a post.
