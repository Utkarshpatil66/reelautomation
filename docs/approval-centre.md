# Approval Centre

Only Reels with a completed render and a valid edited video file are listed for review. The Approval Centre shows the edited video, selected headline, source, render/template metadata where available, and playback controls.

The reviewer can approve or reject a Reel. Decisions are saved in the same SQLite Reel row under `approval_status`, separately from acquisition, analysis, rendering, and publishing-job status. The review UI supports keyboard actions and undo for the latest decision. Rejected Reels can be restored, or permanently deleted after confirmation; deletion checks only files contained in the ReelAutomation media directories.

Approval has no automatic side effect on Instagram. An approved Reel becomes eligible for scheduling only if the rendered file still exists and is valid. The scheduling API rechecks both conditions before it accepts a job.

Endpoints:

- `GET /api/approval/pending`, `/approved`, `/rejected`
- `POST /api/reels/{id}/approve`, `/reject`, `/restore`
- `PATCH /api/reels/{id}/rejection-reason`

Inspect the queue and confirm the rendered file before approving. Back up SQLite and local media together when moving a workspace.
