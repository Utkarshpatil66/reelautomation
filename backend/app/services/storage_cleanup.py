"""Conservative local media retention and storage reporting."""
from datetime import datetime, timedelta, timezone
import logging
import os
from pathlib import Path
import shutil
from threading import Event, Lock, Thread

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..database import SessionLocal
from ..models import PublishingJob, Reel, StorageSettings, utc_now
from .brand_templates import BRANDING_DIR, DATA_DIR
from .video_acquisition import UPLOAD_DIR
from .video_editor import EDITED_DIR, PREVIEW_DIR

logger = logging.getLogger("reelautomation.storage")
ORIGINAL_RETENTION = timedelta(days=7)
EDITED_RETENTION = timedelta(days=7)
TEMP_RETENTION = timedelta(hours=24)
CLEANUP_INTERVAL_SECONDS = max(3600, int(os.getenv("STORAGE_CLEANUP_INTERVAL_SECONDS", "86400")))
TEMP_PREFIXES = ("reel-edit-text-", "reel-preview-text-", "reel-analysis-frames-")
_worker_lock = Lock()
_worker_stop: Event | None = None
_worker_thread: Thread | None = None


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _rooted_file(root: Path, relative: str | None) -> Path | None:
    if not relative:
        return None
    rel = Path(relative)
    if rel.is_absolute():
        return None
    base = root.resolve()
    raw = base / rel
    cursor = raw
    while cursor != base:
        if cursor.is_symlink():
            return None
        cursor = cursor.parent
    candidate = raw.resolve()
    if base not in candidate.parents or not candidate.is_file():
        return None
    return candidate


def _tree_size(root: Path) -> int:
    if not root.exists() or root.is_symlink():
        return 0
    total = 0
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [name for name in dirs if not (Path(current) / name).is_symlink()]
        for name in files:
            path = Path(current) / name
            try:
                if not path.is_symlink():
                    total += path.stat().st_size
            except OSError:
                continue
    return total


def _temporary_size(data_dir: Path) -> int:
    if not data_dir.exists():
        return 0
    return sum(_tree_size(path) for path in data_dir.iterdir()
               if path.name.startswith(TEMP_PREFIXES) and path.is_dir() and not path.is_symlink())


def storage_usage(*, data_dir: Path = DATA_DIR, uploads_dir: Path = UPLOAD_DIR, edited_dir: Path = EDITED_DIR,
                  branding_dir: Path = BRANDING_DIR, previews_dir: Path = PREVIEW_DIR,
                  database_path: Path | None = None) -> dict:
    database_bytes = 0
    if database_path and not database_path.is_symlink():
        for suffix in ("", "-wal", "-shm"):
            candidate = Path(f"{database_path}{suffix}")
            if candidate.is_file() and not candidate.is_symlink():
                database_bytes += candidate.stat().st_size
    excluded = {"uploads", "edited", "branding", "previews", "publishing_staging"}
    categories = {
        "original_videos": _tree_size(uploads_dir),
        "edited_videos": _tree_size(edited_dir),
        "temporary_files": _temporary_size(data_dir),
        "brand_assets": _tree_size(branding_dir),
        "previews": _tree_size(previews_dir),
        "publishing_staging": _tree_size(data_dir / "publishing_staging"),
        "database": database_bytes,
    }
    if data_dir.exists():
        direct_files = 0
        other_dirs = 0
        database_names = {"reelautomation.db", "reelautomation.db-wal", "reelautomation.db-shm"}
        for path in data_dir.iterdir():
            if path.name in excluded or path.name in database_names or path.name.startswith(TEMP_PREFIXES):
                continue
            if path.is_file() and not path.is_symlink():
                direct_files += path.stat().st_size
            elif path.is_dir() and not path.is_symlink():
                other_dirs += _tree_size(path)
        categories["other_data"] = direct_files + other_dirs
    categories["total"] = sum(categories.values())
    return {key: {"bytes": value} for key, value in categories.items()}


def _settings(session: Session) -> StorageSettings:
    record = session.get(StorageSettings, "default")
    if record is None:
        record = StorageSettings(id="default", auto_cleanup=True)
        session.add(record)
        session.commit()
        session.refresh(record)
    return record


def get_storage_settings(*, session_factory: sessionmaker = SessionLocal) -> dict:
    with session_factory() as session:
        settings = _settings(session)
        return {"auto_cleanup": settings.auto_cleanup, "last_cleanup_at": settings.last_cleanup_at,
                "original_retention_days": 7, "edited_retention_days_after_scheduling": 7}


def update_auto_cleanup(enabled: bool, *, session_factory: sessionmaker = SessionLocal) -> dict:
    with session_factory() as session:
        settings = _settings(session)
        settings.auto_cleanup = enabled
        settings.updated_at = utc_now().replace(tzinfo=None)
        session.commit()
        return {"auto_cleanup": settings.auto_cleanup, "last_cleanup_at": settings.last_cleanup_at,
                "original_retention_days": 7, "edited_retention_days_after_scheduling": 7}


def _jobs_protect_media(jobs: list[PublishingJob]) -> bool:
    # Failed, dry-run, pending, cancelled and unknown outcomes remain untouched.
    return any(job.status != "scheduled" or job.dry_run for job in jobs)


def cleanup_storage(*, session_factory: sessionmaker = SessionLocal, data_dir: Path = DATA_DIR,
                    uploads_dir: Path = UPLOAD_DIR, edited_dir: Path = EDITED_DIR,
                    now: datetime | None = None, force: bool = False) -> dict:
    current = _utc(now or datetime.now(timezone.utc))
    cutoff_original = current - ORIGINAL_RETENTION
    deleted = {"original_videos": 0, "edited_videos": 0, "temporary_directories": 0}
    freed = {"original_videos": 0, "edited_videos": 0, "temporary_directories": 0}
    skipped = {"active_or_uncertain_jobs": 0, "processing_reels": 0, "unsafe_or_missing_paths": 0}

    with session_factory() as session:
        settings = _settings(session)
        if not force and not settings.auto_cleanup:
            return {"deleted": deleted, "freed_bytes": freed, "skipped": skipped, "disabled": True}
        reels = list(session.scalars(select(Reel)).all())
        for reel in reels:
            jobs = list(session.scalars(select(PublishingJob).where(PublishingJob.reel_id == reel.id)).all())
            if _jobs_protect_media(jobs):
                skipped["active_or_uncertain_jobs"] += 1
                continue
            if reel.analysis_status in {"Analysis Queued", "Analyzing"} or reel.editing_status in {"Rendering Queued", "Rendering"}:
                skipped["processing_reels"] += 1
                continue

            if (reel.acquisition_status == "Completed" and reel.analysis_status == "Analysis Completed"
                    and reel.editing_status == "Rendering Completed" and reel.video_path):
                source = _rooted_file(uploads_dir, reel.video_path)
                if source is None:
                    skipped["unsafe_or_missing_paths"] += 1
                elif datetime.fromtimestamp(source.stat().st_mtime, timezone.utc) <= cutoff_original:
                    size = source.stat().st_size
                    try:
                        source.unlink()
                        reel.video_path = None
                        reel.video_size_bytes = None
                        deleted["original_videos"] += 1
                        freed["original_videos"] += size
                    except OSError as exc:
                        logger.warning("Could not remove expired original media reel_id=%s error_type=%s", reel.id, type(exc).__name__)

            if reel.edited_video_path and reel.editing_status == "Rendering Completed":
                confirmed = [job for job in jobs if job.status == "scheduled" and not job.dry_run]
                if confirmed and all(job.status == "scheduled" and not job.dry_run for job in jobs):
                    scheduled_at = max(_utc(job.updated_at) for job in confirmed)
                    if scheduled_at <= current - EDITED_RETENTION:
                        output = _rooted_file(edited_dir, reel.edited_video_path)
                        if output is None:
                            skipped["unsafe_or_missing_paths"] += 1
                        else:
                            size = output.stat().st_size
                            try:
                                output.unlink()
                                reel.edited_video_path = None
                                reel.edited_video_size = None
                                deleted["edited_videos"] += 1
                                freed["edited_videos"] += size
                            except OSError as exc:
                                logger.warning("Could not remove expired edited media reel_id=%s error_type=%s", reel.id, type(exc).__name__)

        active_work = session.scalar(select(Reel.id).where(
            Reel.analysis_status.in_(["Analysis Queued", "Analyzing"])
            | Reel.editing_status.in_(["Rendering Queued", "Rendering"])
        ).limit(1)) is not None
        if not active_work and data_dir.exists():
            temp_cutoff = current - TEMP_RETENTION
            for path in data_dir.iterdir():
                if not path.name.startswith(TEMP_PREFIXES) or not path.is_dir() or path.is_symlink():
                    continue
                try:
                    resolved = path.resolve()
                    if data_dir.resolve() not in resolved.parents or datetime.fromtimestamp(path.stat().st_mtime, timezone.utc) > temp_cutoff:
                        continue
                    size = _tree_size(path)
                    shutil.rmtree(path)
                    deleted["temporary_directories"] += 1
                    freed["temporary_directories"] += size
                except OSError as exc:
                    logger.warning("Could not remove abandoned temporary directory error_type=%s", type(exc).__name__)

        settings.last_cleanup_at = current.replace(tzinfo=None)
        session.commit()
    return {"deleted": deleted, "freed_bytes": freed, "skipped": skipped, "disabled": False}


def _worker(stop_event: Event) -> None:
    while not stop_event.is_set():
        try:
            report = cleanup_storage()
            if not report.get("disabled"):
                logger.info("Storage cleanup completed deleted=%s freed_bytes=%s", report["deleted"], report["freed_bytes"])
        except Exception as exc:
            logger.exception("Storage cleanup failed error_type=%s", type(exc).__name__)
        if stop_event.wait(CLEANUP_INTERVAL_SECONDS):
            return


def start_cleanup_worker() -> None:
    global _worker_stop, _worker_thread
    with _worker_lock:
        if _worker_thread and _worker_thread.is_alive():
            return
        _worker_stop = Event()
        _worker_thread = Thread(target=_worker, args=(_worker_stop,), name="storage-cleanup", daemon=True)
        _worker_thread.start()


def stop_cleanup_worker() -> None:
    global _worker_stop, _worker_thread
    with _worker_lock:
        stop_event, worker = _worker_stop, _worker_thread
        _worker_stop = None
        _worker_thread = None
    if stop_event:
        stop_event.set()
    if worker:
        worker.join(timeout=3)
