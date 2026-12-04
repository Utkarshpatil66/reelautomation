from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import logging
import math
import os
from pathlib import Path
from threading import Lock
import re
from datetime import timedelta
from urllib.parse import urlsplit, urlunsplit

import yt_dlp
from sqlalchemy.orm import Session, sessionmaker

from ..database import DATA_DIR, SessionLocal
from ..models import Reel, utc_now
from ..schemas import detect_platform

UPLOAD_DIR = DATA_DIR / "uploads"
MAX_DOWNLOADS = 2
_executor = ThreadPoolExecutor(max_workers=MAX_DOWNLOADS, thread_name_prefix="reel-download")
_registry_lock = Lock()
_active_jobs: set[str] = set()
logger = logging.getLogger("reelautomation.video_acquisition")
SOCKET_TIMEOUT_SECONDS = max(5, int(os.getenv("YT_DLP_SOCKET_TIMEOUT", "30")))
STALE_JOB_SECONDS = max(60, int(os.getenv("ACQUISITION_STALE_SECONDS", "1800")))


def calculate_progress(data: dict) -> float | None:
    """Return a finite percentage when yt-dlp supplies a usable total size."""
    downloaded = data.get("downloaded_bytes")
    total = data.get("total_bytes")
    try:
        total_value = float(total)
        if not math.isfinite(total_value) or total_value <= 0:
            total_value = float(data.get("total_bytes_estimate"))
        downloaded_value = float(downloaded)
        if not math.isfinite(downloaded_value) or not math.isfinite(total_value) or total_value <= 0:
            return None
        return round(min(99.0, max(0.0, downloaded_value / total_value * 100)), 1)
    except (TypeError, ValueError, ZeroDivisionError, OverflowError):
        return None


def _safe_error(message: str, upload_dir: Path) -> str:
    message = message.replace("\r", " ").replace("\n", " ")
    message = re.sub(re.escape(str(upload_dir)), "[uploads]", message, flags=re.IGNORECASE)

    def strip_query(match: re.Match[str]) -> str:
        parts = urlsplit(match.group(0))
        host = parts.hostname or "video source"
        if parts.port:
            host = f"{host}:{parts.port}"
        return urlunsplit((parts.scheme, host, parts.path, "", ""))

    message = re.sub(r"https?://[^\s]+", strip_query, message)
    return message[:500] or "Video acquisition failed."


def mark_stale_downloads(*, session_factory: sessionmaker = SessionLocal, db_session: Session | None = None) -> int:
    """Mark old Downloading records failed; never restart them implicitly."""
    cutoff = utc_now().replace(tzinfo=None) - timedelta(seconds=STALE_JOB_SECONDS)
    owns_session = db_session is None
    session = session_factory() if owns_session else db_session
    assert session is not None
    try:
        unauthorized_pending = session.query(Reel).filter(
            Reel.acquisition_status == "Pending", Reel.download_authorized.is_(False)
        ).all()
        for reel in unauthorized_pending:
            reel.acquisition_status = "Manual Upload Required"
            reel.status = "Manual Upload Required"
            reel.error_message = "Confirm that you own this video or have permission to download and use it, or upload a video file manually."
            reel.updated_at = utc_now().replace(tzinfo=None)
            logger.info("Unconfirmed legacy video acquisition requires permission reel_id=%s", reel.id)
        stale = session.query(Reel).filter(Reel.acquisition_status == "Downloading", Reel.updated_at < cutoff).all()
        for reel in stale:
            reel.acquisition_status = "Failed"
            reel.status = "Failed"
            reel.download_progress = -1
            reel.error_message = "This download stopped making progress and timed out. Retry to start it again."
            reel.updated_at = utc_now().replace(tzinfo=None)
            logger.warning("Stale video acquisition marked failed reel_id=%s", reel.id)
        if stale or unauthorized_pending:
            session.commit()
        return len(stale) + len(unauthorized_pending)
    finally:
        if owns_session:
            session.close()


def _set_state(session_factory: sessionmaker, reel_id: str, **values: object) -> None:
    with session_factory() as session:
        reel = session.get(Reel, reel_id)
        if reel is None:
            return
        for key, value in values.items():
            setattr(reel, key, value)
        reel.updated_at = utc_now().replace(tzinfo=None)
        session.commit()


def _safe_stem(reel_id: str) -> str:
    prefix = re.sub(r"[^A-Za-z0-9_-]", "_", reel_id)[:45] or "reel"
    return f"{prefix}-{sha256(reel_id.encode('utf-8')).hexdigest()[:12]}"


def _inside_uploads(path_value: str | Path, upload_dir: Path) -> Path:
    candidate = Path(path_value).resolve()
    root = upload_dir.resolve()
    if candidate != root and root not in candidate.parents:
        raise ValueError("Downloader returned a path outside the upload directory.")
    return candidate


def _manual_required(message: str) -> bool:
    lowered = message.lower()
    return any(token in lowered for token in ("login", "sign in", "private", "members-only", "authentication", "not available", "unavailable in your country", "age-restricted", "403"))


def download_reel(
    reel_id: str,
    *,
    session_factory: sessionmaker = SessionLocal,
    ydl_factory=yt_dlp.YoutubeDL,
    upload_dir: Path = UPLOAD_DIR,
) -> None:
    created_files: set[Path] = set()
    stem: str | None = None
    try:
        with session_factory() as session:
            reel = session.get(Reel, reel_id)
            if reel is None:
                return
            if reel.acquisition_status == "Completed" and reel.video_path:
                existing = _inside_uploads(upload_dir / reel.video_path, upload_dir)
                if existing.is_file():
                    return
            url = reel.original_url
            platform = detect_platform(url)
            if platform != reel.platform:
                raise ValueError("The saved platform does not match the supported video URL.")
            logger.info("Video acquisition started reel_id=%s platform=%s", reel.id, platform)
            reel.acquisition_status = "Downloading"
            reel.status = "Downloading"
            reel.download_progress = -1
            reel.video_size_bytes = None
            reel.error_message = None
            reel.updated_at = utc_now().replace(tzinfo=None)
            session.commit()

        upload_dir.mkdir(parents=True, exist_ok=True)
        # A stable, reel-specific name lets yt-dlp resume its own .part file after an interrupted run.
        stem = f"reel-{_safe_stem(reel_id)}"

        def progress_hook(data: dict) -> None:
            filename = data.get("tmpfilename") or data.get("filename")
            if filename:
                try:
                    created_files.add(_inside_uploads(filename, upload_dir))
                except ValueError:
                    pass
            if data.get("status") == "downloading":
                percent = calculate_progress(data)
                logger.debug("yt-dlp progress reel_id=%s percent=%s downloaded_bytes=%s total_bytes=%s total_bytes_estimate=%s", reel_id, percent, data.get("downloaded_bytes"), data.get("total_bytes"), data.get("total_bytes_estimate"))
                _set_state(session_factory, reel_id, acquisition_status="Downloading", status="Downloading", download_progress=percent if percent is not None else -1)
            elif data.get("status") == "finished":
                _set_state(session_factory, reel_id, download_progress=99.0)

        options = {
            "format": "bestvideo*+bestaudio/best",
            "merge_output_format": "mp4",
            "outtmpl": str(upload_dir / f"{stem}.%(ext)s"),
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "progress_hooks": [progress_hook],
            "restrictfilenames": True,
            "overwrites": False,
            "continuedl": True,
            "ignoreerrors": False,
            "socket_timeout": SOCKET_TIMEOUT_SECONDS,
            "retries": 3,
            "fragment_retries": 3,
        }
        with ydl_factory(options) as downloader:
            result = downloader.extract_info(url, download=True)
            if not result:
                raise RuntimeError("The video could not be retrieved from this link.")
            output_path = result.get("filepath")
            if not output_path:
                downloads = result.get("requested_downloads") or []
                output_path = next((entry.get("filepath") for entry in downloads if entry.get("filepath")), None)
            if not output_path:
                output_path = downloader.prepare_filename(result)
                if options["merge_output_format"] == "mp4":
                    mp4_path = Path(output_path).with_suffix(".mp4")
                    if mp4_path.exists():
                        output_path = str(mp4_path)

        final_path = _inside_uploads(output_path, upload_dir)
        created_files.add(final_path)
        if not final_path.is_file():
            raise RuntimeError("The download finished without producing a video file.")
        file_size = final_path.stat().st_size
        logger.info("Video acquisition output validated reel_id=%s bytes=%s", reel_id, file_size)
        if file_size <= 0:
            raise RuntimeError("The downloaded video file is empty.")
        relative_path = final_path.relative_to(upload_dir.resolve()).as_posix()
        with session_factory() as session:
            reel = session.get(Reel, reel_id)
            if reel is not None:
                reel.title = result.get("title") or reel.title
                reel.video_path = relative_path
                reel.video_size_bytes = file_size
                reel.acquisition_status = "Completed"
                reel.status = "Ready for AI Analysis"
                reel.download_progress = 100.0
                reel.error_message = None
                reel.updated_at = utc_now().replace(tzinfo=None)
                session.commit()
        logger.info("Video acquisition completed reel_id=%s bytes=%s", reel_id, file_size)
        from .analysis_jobs import schedule_analysis

        schedule_analysis(reel_id, session_factory=session_factory, upload_dir=upload_dir)
    except Exception as error:
        # Never include host paths in an API-visible error.
        message = _safe_error(str(error), upload_dir)
        logger.error("Video acquisition failed reel_id=%s error_type=%s reason=%s", reel_id, type(error).__name__, message)
        for path in created_files:
            try:
                safe_path = _inside_uploads(path, upload_dir)
                if safe_path.is_file():
                    safe_path.unlink()
            except (OSError, ValueError):
                pass
        if stem:
            for partial in upload_dir.glob(f"{stem}.*"):
                try:
                    _inside_uploads(partial, upload_dir).unlink(missing_ok=True)
                except (OSError, ValueError):
                    pass
        fallback = "Manual Upload Required" if _manual_required(message) else "Failed"
        _set_state(session_factory, reel_id, acquisition_status=fallback, status=fallback, download_progress=-1, video_path=None, video_size_bytes=None, error_message=message)


def schedule_download(reel_id: str, *, session_factory: sessionmaker = SessionLocal, ydl_factory=yt_dlp.YoutubeDL, upload_dir: Path = UPLOAD_DIR) -> bool:
    """Submit once per reel; the bounded executor caps global concurrent downloads."""
    with _registry_lock:
        if reel_id in _active_jobs:
            return False
        _active_jobs.add(reel_id)

    def run() -> None:
        try:
            download_reel(reel_id, session_factory=session_factory, ydl_factory=ydl_factory, upload_dir=upload_dir)
        finally:
            with _registry_lock:
                _active_jobs.discard(reel_id)

    try:
        _executor.submit(run)
    except Exception as error:
        with _registry_lock:
            _active_jobs.discard(reel_id)
        message = "The video download could not be scheduled. Retry the submission."
        logger.error("Video acquisition scheduling failed reel_id=%s error_type=%s", reel_id, type(error).__name__)
        _set_state(session_factory, reel_id, acquisition_status="Failed", status="Failed", download_progress=-1, error_message=message)
        return False
    return True
