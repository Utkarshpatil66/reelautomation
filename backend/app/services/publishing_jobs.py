"""Background execution bridge from publishing jobs to the local Meta Scheduler CLI."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from threading import Lock

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from ..database import BACKEND_DIR, DATA_DIR, SessionLocal
from ..models import PublishingJob, Reel, utc_now
from .video_editor import EDITED_DIR

logger = logging.getLogger("reelautomation.publishing")
_DEFAULT_BACKEND_DIR = BACKEND_DIR
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="meta-scheduler")
_lock = Lock()
_active: set[str] = set()
LOG_LIMIT = 30_000
ASIA_KOLKATA = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")


def _data_directory() -> Path:
    # Keep test/development callers that patch BACKEND_DIR isolated while packaged
    # installs use the per-user DATA_DIR configured by the desktop host.
    return BACKEND_DIR / "data" if BACKEND_DIR != _DEFAULT_BACKEND_DIR else DATA_DIR


def _utc_naive(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _capture_output(stdout: str | bytes | None, stderr: str | bytes | None) -> str:
    def decode(value: str | bytes | None) -> str:
        if isinstance(value, bytes):
            return value.decode("utf-8", errors="replace")
        return value or ""

    combined = "[stdout]\n" + decode(stdout) + "\n[stderr]\n" + decode(stderr)
    return combined[-LOG_LIMIT:]


def _account_config(scheduler_dir: Path) -> Path:
    name = os.getenv("META_SCHEDULER_ACCOUNT", "").strip()
    if not name or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", name):
        raise RuntimeError("Set META_SCHEDULER_ACCOUNT to a configured Meta Scheduler account name.")
    accounts_dir = (scheduler_dir / "accounts").resolve()
    config = (accounts_dir / f"{name}.json").resolve()
    if accounts_dir not in config.parents or not config.is_file():
        raise RuntimeError("The configured Meta Scheduler account file was not found.")
    return config


def _scheduler_state_path(job_id: str) -> Path:
    """Return a stable per-job checkpoint file used to make retries safe."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", job_id):
        raise RuntimeError("The publishing job ID is invalid for scheduler state storage.")
    state_dir = _data_directory() / "meta_scheduler_jobs"
    state_dir.mkdir(parents=True, exist_ok=True)
    return state_dir / f"{job_id}.json"


def _load_scheduler_state(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("The Meta Scheduler checkpoint cannot be read; refusing to schedule again.") from exc
    if not isinstance(value, dict):
        raise RuntimeError("The Meta Scheduler checkpoint is invalid; refusing to schedule again.")
    return value


def _scheduler_stage(state: dict, job_id: str) -> tuple[str | None, str | None]:
    for item in state.get("runs", []):
        if isinstance(item, dict) and item.get("id") == job_id:
            return item.get("stage"), item.get("failedAtStage")
    return None, None


def _checkpoint_outcome(path: Path, job_id: str) -> str | None:
    try:
        state = _load_scheduler_state(path)
    except RuntimeError:
        return "needs_verification"
    stage, failed_at_stage = _scheduler_stage(state, job_id)
    if stage == "scheduled":
        return "scheduled"
    if stage == "needs_verification" or stage == "scheduling" or failed_at_stage == "scheduling":
        return "needs_verification"
    return None


def _ensure_scheduler_state(path: Path, job_id: str, job: dict, datetime_arg: str) -> None:
    state = _load_scheduler_state(path)
    runs = state.setdefault("runs", [])
    if not isinstance(runs, list):
        raise RuntimeError("The Meta Scheduler checkpoint is invalid; refusing to schedule again.")
    item = next((entry for entry in runs if isinstance(entry, dict) and entry.get("id") == job_id), None)
    if item is None:
        item = {"id": job_id, "stage": "pending", "status": "in_progress", "errors": []}
        runs.append(item)
    item.setdefault("job", {}).update({
        "captionText": job["caption"],
        "datetime": datetime_arg,
        "platforms": list(job["platforms"]),
    })
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _prepare_cli(job: PublishingJob, reel: Reel, scheduler_dir: Path) -> tuple[list[str], Path, Path]:
    cli = scheduler_dir / "schedule-post.js"
    if not scheduler_dir.is_dir() or not cli.is_file():
        raise RuntimeError("META_SCHEDULER_PATH must point to the Meta Scheduler project directory.")
    _account_config(scheduler_dir)

    if not reel.edited_video_path or Path(reel.edited_video_path).name != reel.edited_video_path:
        raise RuntimeError("The approved reel does not have a valid rendered video path.")
    root = EDITED_DIR.resolve()
    video = (root / reel.edited_video_path).resolve()
    if root not in video.parents or not video.is_file() or video.stat().st_size <= 0:
        raise RuntimeError("The approved reel's rendered video is missing or invalid.")

    staging_root = _data_directory() / "publishing_staging"
    staging_root.mkdir(parents=True, exist_ok=True)
    workspace = Path(tempfile.mkdtemp(prefix=f"{job.id.lower()}-", dir=staging_root))
    try:
        staged_video = workspace / f"reel{video.suffix.lower()}"
        try:
            os.link(video, staged_video)
        except OSError:
            shutil.copy2(video, staged_video)
        caption_file = workspace / "caption.txt"
        caption_file.write_text(job.caption, encoding="utf-8")

        # Meta Scheduler accepts machine-local wall time. Convert the UTC database
        # value to this host's local timezone, which is also Node's local timezone.
        scheduled_at = _utc_naive(job.scheduled_at).replace(tzinfo=timezone.utc).astimezone(ASIA_KOLKATA)
        date_arg = scheduled_at.strftime("%Y-%m-%d %H:%M")
        platforms = ",".join(platform.lower() for platform in job.platforms)
        account = os.environ["META_SCHEDULER_ACCOUNT"].strip()
        command = [
            os.getenv("META_SCHEDULER_NODE", "node").strip() or "node",
            str(cli),
            "--account", account,
            "--images", str(workspace),
            "--caption", str(caption_file),
            "--caption-start-line", "1",
            "--datetime", date_arg,
            "--platforms", platforms,
        ]
        state_path = _scheduler_state_path(job.id)
        _ensure_scheduler_state(state_path, job.id, {
            "caption": job.caption,
            "platforms": job.platforms,
        }, date_arg)
        if job.dry_run:
            command.extend(["--dry-run", "--headless"])
        return command, workspace, state_path
    except Exception:
        shutil.rmtree(workspace, ignore_errors=True)
        raise


def _finish(
    session_factory: sessionmaker,
    job_id: str,
    *,
    status: str,
    log_output: str,
    error: str | None = None,
    returncode: int | None = None,
) -> None:
    with session_factory() as session:
        job = session.get(PublishingJob, job_id)
        if job is None:
            return
        job.status = status
        job.log_output = log_output
        job.last_error = error
        job.updated_at = utc_now().replace(tzinfo=None)
        if error:
            job.errors = [
                *(job.errors or []),
                {
                    "at": utc_now().isoformat(),
                    "attempt": job.attempts,
                    "return_code": returncode,
                    "message": error,
                },
            ]
        session.commit()


def run_publishing_job(
    job_id: str,
    *,
    session_factory: sessionmaker = SessionLocal,
    runner=subprocess.run,
) -> bool:
    """Claim and process a queued job exactly once; return whether it was claimed."""
    with session_factory() as session:
        result = session.execute(
            update(PublishingJob)
            .where(PublishingJob.id == job_id, PublishingJob.status == "queued")
            .values(
                status="running",
                attempts=PublishingJob.attempts + 1,
                last_error=None,
                updated_at=utc_now().replace(tzinfo=None),
            )
        )
        session.commit()
        if result.rowcount != 1:
            return False
        job = session.get(PublishingJob, job_id)
        reel = session.get(Reel, job.reel_id) if job else None
        if job is None or reel is None:
            _finish(session_factory, job_id, status="failed", log_output="", error="The reel linked to this publishing job no longer exists.")
            return True
        job_snapshot = {
            "id": job.id,
            "reel_id": job.reel_id,
            "scheduled_at": job.scheduled_at,
            "caption": job.caption,
            "platforms": list(job.platforms),
            "dry_run": job.dry_run,
        }
        reel_snapshot = {
            "id": reel.id,
            "approval_status": reel.approval_status,
            "editing_status": reel.editing_status,
            "edited_video_path": reel.edited_video_path,
        }

    logger.info("Publishing job started job_id=%s", job_id)
    workspace: Path | None = None
    state_path: Path | None = None
    output = ""
    try:
        state_path = _scheduler_state_path(job_id)
        checkpoint_outcome = _checkpoint_outcome(state_path, job_id)
        if checkpoint_outcome:
            message = (
                "Meta Scheduler already recorded an explicit scheduled confirmation."
                if checkpoint_outcome == "scheduled"
                else "The Schedule action may already have been submitted. Confirm the Reel manually in Meta; automatic scheduling is disabled for this job."
            )
            _finish(
                session_factory,
                job_id,
                status=checkpoint_outcome,
                log_output=message,
                error=None if checkpoint_outcome == "scheduled" else message,
            )
            return True
        if reel_snapshot["approval_status"] != "approved":
            raise RuntimeError("The linked reel is no longer approved.")
        if reel_snapshot["editing_status"] != "Rendering Completed":
            raise RuntimeError("The linked reel no longer has a completed render.")
        scheduler_value = os.getenv("META_SCHEDULER_PATH", "").strip()
        if not scheduler_value:
            raise RuntimeError("Set META_SCHEDULER_PATH to the Meta Scheduler project directory.")
        command, workspace, state_path = _prepare_cli(
            PublishingJob(**job_snapshot),
            Reel(**reel_snapshot),
            Path(scheduler_value).expanduser().resolve(),
        )
        timeout = max(30, int(os.getenv("META_SCHEDULER_TIMEOUT_SECONDS", "900")))
        completed = runner(
            command,
            cwd=str(Path(scheduler_value).expanduser().resolve()),
            env={
                **os.environ,
                "TZ": "Asia/Kolkata",
                "META_SCHEDULER_STATE_FILE": str(state_path),
                "META_SCHEDULER_JOB_ID": job_id,
            },
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
        output = _capture_output(completed.stdout, completed.stderr)
        checkpoint_outcome = _checkpoint_outcome(state_path, job_id)
        if job_snapshot["dry_run"] and completed.returncode == 0 and "[dry-run] Upload, caption, and" in output:
            completed_status = "dry_run_completed"
            _finish(session_factory, job_id, status=completed_status, log_output=output)
            logger.info("Publishing job completed job_id=%s status=%s", job_id, completed_status)
        elif not job_snapshot["dry_run"] and completed.returncode == 0 and (
            "[scheduled] Meta confirmed the Reel was scheduled" in output or checkpoint_outcome == "scheduled"
        ):
            _finish(session_factory, job_id, status="scheduled", log_output=output)
            logger.info("Publishing job completed job_id=%s status=scheduled", job_id)
        elif not job_snapshot["dry_run"] and (
            "[needs_verification]" in output or checkpoint_outcome == "needs_verification"
        ):
            message = "Meta did not provide an explicit schedule confirmation. Verify the Reel manually; automatic retry is disabled."
            _finish(session_factory, job_id, status="needs_verification", log_output=output, error=message, returncode=completed.returncode)
            logger.warning("Publishing job requires manual verification job_id=%s", job_id)
        else:
            if completed.returncode == 0:
                message = "Meta Scheduler exited without its expected completion confirmation. Check the scheduler log before retrying."
            else:
                message = (completed.stderr or completed.stdout or "Meta Scheduler exited unsuccessfully.").strip()[-2000:]
            _finish(session_factory, job_id, status="failed", log_output=output, error=message, returncode=completed.returncode)
            logger.error("Publishing job failed job_id=%s returncode=%s", job_id, completed.returncode)
    except subprocess.TimeoutExpired as exc:
        output = _capture_output(exc.stdout, exc.stderr)
        outcome = _checkpoint_outcome(state_path, job_id) if state_path else None
        if outcome in {"scheduled", "needs_verification"}:
            message = "Meta confirmed this job as scheduled." if outcome == "scheduled" else "Meta scheduling outcome is uncertain. Verify manually; automatic retry is disabled."
            _finish(session_factory, job_id, status=outcome, log_output=output, error=None if outcome == "scheduled" else message)
            logger.warning("Publishing job timed out after schedule action job_id=%s status=%s", job_id, outcome)
        else:
            message = "Meta Scheduler timed out before schedule confirmation. Check the scheduler log before retrying."
            _finish(session_factory, job_id, status="failed", log_output=output, error=message)
            logger.error("Publishing job timed out job_id=%s", job_id)
    except Exception as exc:
        message = (str(exc).replace("\r", " ").replace("\n", " ")[:2000]) or "Meta Scheduler failed."
        outcome = _checkpoint_outcome(state_path, job_id) if state_path else None
        if outcome in {"scheduled", "needs_verification"}:
            safe_message = "Meta confirmed this job as scheduled." if outcome == "scheduled" else "Meta scheduling outcome is uncertain. Verify manually; automatic retry is disabled."
            _finish(session_factory, job_id, status=outcome, log_output=output, error=None if outcome == "scheduled" else safe_message)
            logger.warning("Publishing job ended after schedule action job_id=%s status=%s", job_id, outcome)
        else:
            _finish(session_factory, job_id, status="failed", log_output=output, error=message)
            logger.error("Publishing job failed job_id=%s error_type=%s reason=%s", job_id, type(exc).__name__, message)
    finally:
        if workspace is not None:
            shutil.rmtree(workspace, ignore_errors=True)
    return True


def dispatch_publishing_job(job_id: str) -> bool:
    with _lock:
        if job_id in _active:
            return False
        _active.add(job_id)

    def work() -> None:
        try:
            run_publishing_job(job_id)
        finally:
            with _lock:
                _active.discard(job_id)

    try:
        _executor.submit(work)
        return True
    except Exception:
        with _lock:
            _active.discard(job_id)
        logger.exception("Publishing job dispatch failed job_id=%s", job_id)
        return False


def recover_publishing_jobs(*, session_factory: sessionmaker = SessionLocal) -> int:
    """Fail interrupted runs conservatively, then resume jobs not yet claimed."""
    with session_factory() as session:
        interrupted = list(session.scalars(select(PublishingJob).where(PublishingJob.status == "running")).all())
        for job in interrupted:
            state_path = _scheduler_state_path(job.id)
            outcome = _checkpoint_outcome(state_path, job.id)
            if outcome == "scheduled":
                message = "Meta Scheduler recorded an explicit scheduled confirmation before the backend restarted."
                job.status = "scheduled"
                job.last_error = None
            elif outcome == "needs_verification":
                message = "The Schedule action may have been submitted before the backend restarted. Verify manually; automatic retry is disabled."
                job.status = "needs_verification"
                job.last_error = message
            else:
                message = "Backend restarted before Meta schedule confirmation. Retry is available because no final Schedule action was recorded."
                job.status = "failed"
                job.last_error = message
            job.errors = [*(job.errors or []), {"at": utc_now().isoformat(), "attempt": job.attempts, "message": message}]
            job.updated_at = utc_now().replace(tzinfo=None)
        queued_ids = list(session.scalars(select(PublishingJob.id).where(PublishingJob.status == "queued").order_by(PublishingJob.created_at)).all())
        session.commit()
    return sum(1 for job_id in queued_ids if dispatch_publishing_job(job_id))
