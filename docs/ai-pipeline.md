# AI video analysis

## Flow

Video acquisition/manual upload stores a local video file and its path/status in SQLite. Once the file is ready, FastAPI queues analysis in a bounded background thread. FFprobe reads duration; FFmpeg samples eight evenly distributed points, produces resized JPEGs, filters near-duplicates, and places frames in a temporary folder. The original video is not modified and the temporary frames are removed when analysis exits.

The backend sends frames to the configured local Ollama model. The default is `llava` at `http://127.0.0.1:11434`. A JSON schema constrains the response to a summary, subject/activity/setting/mood, observations and uncertainties, exactly two distinct headline suggestions (curiosity and informational), and a recommended headline. The backend validates the response before saving it to SQLite. Model errors are retryable; if a valid headline is recovered from a failed response it may be shown for review, but AI analysis status remains failed.

The app does not call a paid AI API or silently change providers. Analysis can be slow on CPU; a local GPU, installed compatible model, and adequate memory help. Model availability is checked in Settings.

## Setup

Install Ollama, run `ollama pull llava`, confirm `http://127.0.0.1:11434/api/tags` returns the model, and configure `OLLAMA_BASE_URL`, `OLLAMA_VISION_MODEL`, `OLLAMA_TIMEOUT_SECONDS`, `OLLAMA_NUM_CTX`, and `OLLAMA_NUM_PREDICT` if needed. Install FFmpeg and FFprobe for frame extraction. Restart FastAPI after changing environment settings.

## Boundaries

- The AI sees sampled frames, not a complete audio/video transcript. It can miss events between frames and cannot reliably infer spoken claims.
- It is instructed to mark uncertain visual details and avoid unsupported claims, but human review remains necessary.
- The user selects/edits headlines before render; the model's recommendation does not render or publish automatically.
- CI uses mocked model responses and does not require Ollama or a real video download.

See [Troubleshooting](troubleshooting.md) for missing model, timeout, FFmpeg, and malformed response cases.
