from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base
from backend.app.models import PublishingJob, Reel
from backend.app.routes import publishing as publishing_routes
from backend.app.schemas import PublishingJobCreate, validate_meta_schedule_window
from backend.app.services import publishing_jobs


@pytest.fixture
def context(tmp_path, monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    edited_dir = tmp_path / "edited"
    edited_dir.mkdir()
    (edited_dir / "approved.mp4").write_bytes(b"mock edited video")
    scheduler_dir = tmp_path / "meta-scheduler"
    (scheduler_dir / "accounts").mkdir(parents=True)
    (scheduler_dir / "schedule-post.js").write_text("// test-only mocked scheduler command")
    (scheduler_dir / "accounts" / "test-account.json").write_text(json.dumps({"name": "test-account"}))
    monkeypatch.setattr(publishing_routes, "EDITED_DIR", edited_dir)
    monkeypatch.setattr(publishing_jobs, "EDITED_DIR", edited_dir)
    monkeypatch.setattr(publishing_jobs, "BACKEND_DIR", tmp_path / "backend")
    monkeypatch.setenv("META_SCHEDULER_PATH", str(scheduler_dir))
    monkeypatch.setenv("META_SCHEDULER_ACCOUNT", "test-account")
    monkeypatch.setenv("META_SCHEDULER_TIMEOUT_SECONDS", "60")
    with sessions() as db:
        db.add(Reel(
            id="approved-reel",
            original_url="https://www.instagram.com/reel/approved-reel/",
            platform="Instagram",
            status="Approved",
            approval_status="approved",
            editing_status="Rendering Completed",
            edited_video_path="approved.mp4",
        ))
        db.commit()
    yield sessions, edited_dir, scheduler_dir
    engine.dispose()


def _create_job(sessions, monkeypatch, *, dry_run=True, platforms=None, caption="A test caption"):
    monkeypatch.setattr(publishing_routes, "dispatch_publishing_job", lambda _job_id: True)
    with sessions() as db:
        return publishing_routes.create_publishing_job(
            PublishingJobCreate(
                reel_id="approved-reel",
                scheduled_at=datetime.now(timezone.utc) + timedelta(days=2),
                caption=caption,
                platforms=platforms or ["Instagram", "Facebook"],
                dry_run=dry_run,
            ),
            db,
        )


def test_worker_passes_staged_video_caption_datetime_platforms_and_claims_once(context, monkeypatch):
    sessions, _, scheduler_dir = context
    final_caption = "Final manually edited caption, kept exactly as approved by the creator."
    job = _create_job(sessions, monkeypatch, caption=final_caption)
    calls = []

    def safe_runner(command, **kwargs):
        calls.append((command, kwargs))
        assert kwargs["cwd"] == str(scheduler_dir)
        assert kwargs["env"]["TZ"] == "Asia/Kolkata"
        assert "--dry-run" in command and "--headless" in command
        images_dir = command[command.index("--images") + 1]
        assert len(list(__import__("pathlib").Path(images_dir).glob("*.mp4"))) == 1
        caption_file = command[command.index("--caption") + 1]
        assert __import__("pathlib").Path(caption_file).read_text(encoding="utf-8") == final_caption
        assert command[command.index("--platforms") + 1] == "instagram,facebook"
        scheduled = job.scheduled_at.replace(tzinfo=timezone.utc) if job.scheduled_at.tzinfo is None else job.scheduled_at
        expected_date = scheduled.astimezone(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d %H:%M")
        assert command[command.index("--datetime") + 1] == expected_date
        return subprocess.CompletedProcess(command, 0, stdout="[dry-run] Upload, caption, and Instagram, Facebook destination selection verified. Skipping all Schedule/Publish controls.", stderr="")

    assert publishing_jobs.run_publishing_job(job.id, session_factory=sessions, runner=safe_runner)
    assert not publishing_jobs.run_publishing_job(job.id, session_factory=sessions, runner=safe_runner)
    assert len(calls) == 1
    with sessions() as db:
        saved = db.get(PublishingJob, job.id)
        assert saved.status == "dry_run_completed"
        assert saved.attempts == 1
        assert "Skipping all Schedule/Publish controls" in saved.log_output


def test_live_scheduler_success_is_recorded_as_scheduled(context, monkeypatch):
    sessions, _, _ = context
    job = _create_job(sessions, monkeypatch, dry_run=False, platforms=["Facebook"])

    def successful_scheduler(command, **_kwargs):
        assert "--dry-run" not in command
        assert command[command.index("--platforms") + 1] == "facebook"
        return subprocess.CompletedProcess(command, 0, stdout="[scheduled] Meta confirmed the Reel was scheduled.", stderr="")

    assert publishing_jobs.run_publishing_job(job.id, session_factory=sessions, runner=successful_scheduler)
    with sessions() as db:
        assert db.get(PublishingJob, job.id).status == "scheduled"


def test_explicit_meta_popup_confirmation_is_recorded_as_scheduled(context, monkeypatch):
    sessions, _, _ = context
    job = _create_job(sessions, monkeypatch, dry_run=False)

    def confirmed_popup(command, **_kwargs):
        return subprocess.CompletedProcess(
            command, 0,
            stdout="[scheduled] Meta confirmed the Reel was scheduled; job status=scheduled.",
            stderr="",
        )

    publishing_jobs.run_publishing_job(job.id, session_factory=sessions, runner=confirmed_popup)
    with sessions() as db:
        assert db.get(PublishingJob, job.id).status == "scheduled"


def test_missing_popup_confirmation_is_needs_verification_and_not_retryable(context, monkeypatch):
    sessions, _, _ = context
    job = _create_job(sessions, monkeypatch, dry_run=False)

    def missing_popup(command, **kwargs):
        state_path = Path(kwargs["env"]["META_SCHEDULER_STATE_FILE"])
        state = json.loads(state_path.read_text(encoding="utf-8"))
        entry = next(item for item in state["runs"] if item["id"] == job.id)
        entry["stage"] = "needs_verification"
        entry["status"] = "needs_verification"
        state_path.write_text(json.dumps(state), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="[needs_verification] Meta confirmation missing.", stderr="")

    publishing_jobs.run_publishing_job(job.id, session_factory=sessions, runner=missing_popup)
    with sessions() as db:
        saved = db.get(PublishingJob, job.id)
        assert saved.status == "needs_verification"
        assert "automatic retry is disabled" in saved.last_error
        with pytest.raises(Exception) as raised:
            publishing_routes.retry_publishing_job(job.id, db)
        assert getattr(raised.value, "status_code", None) == 409


def test_uncertain_schedule_action_becomes_needs_verification_without_retry(context, monkeypatch):
    sessions, _, _ = context
    job = _create_job(sessions, monkeypatch, dry_run=False, platforms=["Instagram"])
    calls = []

    def scheduler_run(command, **kwargs):
        calls.append(command)
        state_path = Path(kwargs["env"]["META_SCHEDULER_STATE_FILE"])
        state = json.loads(state_path.read_text(encoding="utf-8"))
        entry = next(item for item in state["runs"] if item["id"] == job.id)
        assert kwargs["env"]["META_SCHEDULER_JOB_ID"] == job.id
        assert "--verify-scheduled-only" not in command
        entry["stage"] = "scheduling"
        state_path.write_text(json.dumps(state), encoding="utf-8")
        return subprocess.CompletedProcess(command, 1, stdout="", stderr="scheduler stopped after final Schedule action")

    assert publishing_jobs.run_publishing_job(job.id, session_factory=sessions, runner=scheduler_run)
    assert len(calls) == 1
    with sessions() as db:
        saved = db.get(PublishingJob, job.id)
        assert saved.status == "needs_verification"
        assert "automatic retry is disabled" in saved.last_error
        with pytest.raises(Exception) as raised:
            publishing_routes.retry_publishing_job(job.id, db)
        assert getattr(raised.value, "status_code", None) == 409


def test_corrupt_scheduler_checkpoint_fails_closed(context, monkeypatch):
    sessions, _, _ = context
    job = _create_job(sessions, monkeypatch, dry_run=False)
    checkpoint = publishing_jobs.BACKEND_DIR / "data" / "meta_scheduler_jobs" / f"{job.id}.json"
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    checkpoint.write_text("not valid json", encoding="utf-8")
    launched = False

    def should_not_launch(*_args, **_kwargs):
        nonlocal launched
        launched = True
        raise AssertionError("Uncertain jobs must not invoke a normal scheduler run.")

    publishing_jobs.run_publishing_job(job.id, session_factory=sessions, runner=should_not_launch)
    assert launched is False
    with sessions() as db:
        saved = db.get(PublishingJob, job.id)
        assert saved.status == "needs_verification"
        assert "automatic scheduling is disabled" in saved.last_error


def test_scheduler_checkpoint_already_scheduled_does_not_launch_again(context, monkeypatch):
    sessions, _, _ = context
    job = _create_job(sessions, monkeypatch, dry_run=False)
    checkpoint = publishing_jobs.BACKEND_DIR / "data" / "meta_scheduler_jobs" / f"{job.id}.json"
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    checkpoint.write_text(json.dumps({"runs": [{"id": job.id, "stage": "scheduled", "status": "completed"}]}), encoding="utf-8")

    def should_not_launch(*_args, **_kwargs):
        raise AssertionError("An already-confirmed schedule must not invoke Meta Scheduler again.")

    publishing_jobs.run_publishing_job(job.id, session_factory=sessions, runner=should_not_launch)
    with sessions() as db:
        assert db.get(PublishingJob, job.id).status == "scheduled"


def test_meta_schedule_window_enforces_twenty_minutes_and_twenty_nine_days():
    now = datetime(2026, 11, 15, 12, 0, tzinfo=timezone.utc)
    validate_meta_schedule_window(now + timedelta(minutes=20), now=now)
    validate_meta_schedule_window(now + timedelta(days=29), now=now)
    with pytest.raises(ValueError, match="at least 20 minutes"):
        validate_meta_schedule_window(now + timedelta(minutes=19), now=now)
    with pytest.raises(ValueError, match="limited to 29 days"):
        validate_meta_schedule_window(now + timedelta(days=29, seconds=1), now=now)
    with pytest.raises(ValueError, match="timezone"):
        validate_meta_schedule_window(datetime(2026, 11, 16, 12, 0), now=now)


def test_failed_worker_captures_error_and_retry_requeues(context, monkeypatch):
    sessions, _, _ = context
    job = _create_job(sessions, monkeypatch)

    def failed_runner(command, **_kwargs):
        return subprocess.CompletedProcess(command, 1, stdout="", stderr="mock failure")

    assert publishing_jobs.run_publishing_job(job.id, session_factory=sessions, runner=failed_runner)
    with sessions() as db:
        failed = db.get(PublishingJob, job.id)
        assert failed.status == "failed"
        assert failed.attempts == 1
        assert failed.errors[-1]["message"] == "mock failure"
        assert "mock failure" in failed.log_output

    monkeypatch.setattr(publishing_routes, "dispatch_publishing_job", lambda _job_id: True)
    with sessions() as db:
        retried = publishing_routes.retry_publishing_job(job.id, db)
        assert retried.status == "queued"
        assert retried.attempts == 1
