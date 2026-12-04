# Scheduling and publishing bridge

## What the integration does

The frontend prepares a caption, date/time, and Instagram/Facebook/both destination selection. The API accepts a job only for an approved Reel with a successfully rendered file that remains inside the local edited-media directory. Job state, attempts, errors, output, and timestamps are stored in SQLite. The requested time is timezone-aware and validated against Meta's current 20-minute-to-29-day scheduling window; the application UI and scheduler bridge use Asia/Kolkata time.

FastAPI runs one bounded background publishing worker. It stages the video and caption in a per-job workspace, calls the configured external `schedule-post.js` CLI with account, file, caption, datetime, and platform arguments, and captures the CLI outcome. The external scheduler uses a separate Meta Business Suite browser profile/session; it is not part of this source tree. A dry run skips Schedule/Publish controls. Live scheduling is considered successful only after the scheduler records recognized explicit confirmation/checkpoint data. If the outcome is uncertain after the schedule action, the job is marked `needs_verification` and will not be automatically scheduled again.

## Configure the separate CLI

Set in `backend/.env`:

```dotenv
META_SCHEDULER_PATH=C:/path/to/meta-scheduler
META_SCHEDULER_ACCOUNT=your-account-config-name
META_SCHEDULER_NODE=node
META_SCHEDULER_TIMEOUT_SECONDS=900
```

The account config must be present under the external project's `accounts/` directory. Complete any required interactive Meta login using the scheduler project itself. Do not copy its account JSON, browser profile, cookies, screenshots, or login data into this repository.

ReelAutomation does not include the external CLI or its dependencies. Read the separate project's license and instructions before configuring it. This integration uses browser automation and is subject to Meta/Instagram terms, account permissions, product changes, and the external scheduler's maintenance status. No direct Graph API publishing code is implemented here.

## Job safety

- Approval and publishing are separate status fields.
- Retries are offered for eligible failed jobs; checkpoint state prevents resubmitting jobs whose schedule action may already have occurred.
- Dry-run jobs are explicitly stored as dry-run outcomes and do not count as a live scheduled post.
- Never blindly retry `needs_verification`; inspect Meta Business Suite first.
- CI and automated tests mock scheduler execution; they do not log in, upload content, or click Schedule/Publish.

## Caption drafts

Caption generation is deterministic from saved analysis/headline, requires no additional Ollama request, and provides a headline-based fallback when analysis failed. The creator can edit the auto-filled caption before the final text is stored with the job. A call to action currently uses ReelAutomation's existing brand default; review branding/caption defaults before using a fork for another account.
