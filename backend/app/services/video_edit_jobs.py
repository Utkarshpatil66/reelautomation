from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import logging
import os
from pathlib import Path
from threading import Lock
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..database import SessionLocal
from ..models import BrandTemplate, Reel, utc_now
from .video_acquisition import UPLOAD_DIR, _inside_uploads
from .video_editor import EDITED_DIR, render_video, suggest_highlight_phrase

logger = logging.getLogger("reelautomation.render")
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="reel-render")
_lock = Lock()
_active: set[str] = set()
RENDER_STALE_SECONDS = max(300, int(os.getenv("RENDER_STALE_SECONDS", "3600")))


def _change(session_factory: sessionmaker, reel_id: str, **values: object) -> None:
    with session_factory() as session:
        reel = session.get(Reel, reel_id)
        if reel is None:
            return
        for name, value in values.items():
            setattr(reel, name, value)
        reel.updated_at = utc_now().replace(tzinfo=None)
        session.commit()


def mark_stale_renders(*, session_factory: sessionmaker = SessionLocal, db_session: Session | None = None) -> int:
    cutoff = utc_now().replace(tzinfo=None) - timedelta(seconds=RENDER_STALE_SECONDS)
    owns_session = db_session is None
    session = session_factory() if owns_session else db_session
    assert session is not None
    try:
        records = session.query(Reel).filter(Reel.editing_status.in_(["Rendering Queued", "Rendering"]), Reel.updated_at < cutoff).all()
        for reel in records:
            reel.editing_status = "Rendering Failed"
            reel.editing_error = "Rendering stopped before completion. Retry the render to try again."
            reel.editing_progress = 0
            reel.updated_at = utc_now().replace(tzinfo=None)
            logger.warning("Stale render marked failed reel_id=%s", reel.id)
        if records:
            session.commit()
        return len(records)
    finally:
        if owns_session:
            session.close()


def run_render(
    reel_id: str,
    *,
    session_factory: sessionmaker = SessionLocal,
    upload_dir: Path = UPLOAD_DIR,
    edited_dir: Path = EDITED_DIR,
    render=render_video,
) -> None:
    output: Path | None = None
    try:
        with session_factory() as session:
            reel = session.get(Reel, reel_id)
            if reel is None:
                return
            if not reel.selected_headline or not reel.selected_headline.strip():
                raise RuntimeError("Select and save a headline before rendering.")
            if reel.acquisition_status != "Completed" or not reel.video_path:
                raise RuntimeError("A downloaded or uploaded original video is required before rendering.")
            source = _inside_uploads(upload_dir / reel.video_path, upload_dir)
            if not source.is_file():
                raise RuntimeError("The original video file is missing.")
            template = session.get(BrandTemplate, reel.selected_template_id) if reel.selected_template_id else None
            if template is None:
                template = session.scalar(select(BrandTemplate).where(BrandTemplate.is_default.is_(True)))
            if template is None:
                raise RuntimeError("Create a branding template before rendering.")
            reel.selected_template_id = template.id
            settings = {
                "branding_settings": dict(template.branding_settings or {}),
                "original_header_settings": dict(template.original_header_settings or {}),
                "headline_settings": dict(template.headline_settings or {}),
                "logo_settings": dict(template.logo_settings or {}),
                "username_settings": dict(template.username_settings or {}),
                "video_settings": dict(template.video_settings or {}),
            }
            headline = reel.selected_headline
            highlighted_phrase = reel.highlighted_phrase
            reel.editing_status = "Rendering"
            reel.editing_error = None
            reel.editing_progress = 0
            reel.updated_at = utc_now().replace(tzinfo=None)
            session.commit()

        logger.info("Render started reel_id=%s template_id=%s", reel_id, template.id)
        output = edited_dir / f"reel-{reel_id}-{uuid4().hex}.mp4"

        def update_progress(value: float) -> None:
            _change(session_factory, reel_id, editing_progress=min(99.0, max(0.0, value)))

        result = render(
            source=source,
            headline=headline,
            template_id=template.id,
            highlighted_phrase=highlighted_phrase,
            **settings,
            output=output,
            progress=update_progress,
        )
        if not result.is_file() or result.stat().st_size <= 0:
            raise RuntimeError("FFmpeg did not produce a valid edited video.")
        _change(
            session_factory,
            reel_id,
            editing_status="Rendering Completed",
            edited_video_path=result.name,
            edited_video_size=result.stat().st_size,
            editing_error=None,
            editing_progress=100.0,
            edited_at=utc_now().replace(tzinfo=None),
            approval_status="pending",
            approved_at=None,
            rejected_at=None,
            rejection_reason=None,
            status="Ready for Approval",
        )
        logger.info("Render completed reel_id=%s bytes=%s", reel_id, result.stat().st_size)
    except Exception as exc:
        if output is not None:
            output.unlink(missing_ok=True)
        message = str(exc).replace("\r", " ").replace("\n", " ")[:1000] or "Video rendering failed."
        logger.error("Render failed reel_id=%s error_type=%s reason=%s", reel_id, type(exc).__name__, message)
        _change(session_factory, reel_id, editing_status="Rendering Failed", editing_error=message, editing_progress=0.0)


def schedule_render(
    reel_id: str,
    *,
    template_id: str | None = None,
    session_factory: sessionmaker = SessionLocal,
    upload_dir: Path = UPLOAD_DIR,
) -> bool:
    with _lock:
        if reel_id in _active:
            return False
        with session_factory() as session:
            reel = session.get(Reel, reel_id)
            if reel is None or reel.acquisition_status != "Completed" or not reel.video_path or not reel.selected_headline:
                return False
            source = _inside_uploads(upload_dir / reel.video_path, upload_dir)
            if not source.is_file():
                return False
            selected_template = session.get(BrandTemplate, template_id or reel.selected_template_id) if (template_id or reel.selected_template_id) else None
            if selected_template is None:
                selected_template = session.scalar(select(BrandTemplate).where(BrandTemplate.is_default.is_(True)))
            if selected_template is None:
                return False
            if reel.editing_status in {"Rendering Queued", "Rendering"}:
                return False
            reel.selected_template_id = selected_template.id
            reel.editing_status = "Rendering Queued"
            reel.editing_error = None
            reel.editing_progress = 0.0
            reel.updated_at = utc_now().replace(tzinfo=None)
            session.commit()
        _active.add(reel_id)

    def work() -> None:
        try:
            run_render(reel_id, session_factory=session_factory, upload_dir=upload_dir)
        finally:
            with _lock:
                _active.discard(reel_id)

    try:
        _executor.submit(work)
        logger.info("Render queued reel_id=%s", reel_id)
        return True
    except Exception as exc:
        with _lock:
            _active.discard(reel_id)
        _change(session_factory, reel_id, editing_status="Rendering Failed", editing_error="Rendering could not be scheduled. Retry to try again.", editing_progress=0.0)
        logger.error("Render scheduling failed reel_id=%s error_type=%s", reel_id, type(exc).__name__)
        return False


def queue_unrendered_completed_analysis(
    *,
    session_factory: sessionmaker = SessionLocal,
    upload_dir: Path = UPLOAD_DIR,
) -> int:
    """Queue completed analyses after startup so their suggested brand output is produced once."""
    with session_factory() as session:
        default_template = session.scalar(select(BrandTemplate).where(BrandTemplate.is_default.is_(True)))
        if default_template is None:
            return 0
        ids = list(session.scalars(select(Reel.id).where(
            Reel.acquisition_status == "Completed",
            Reel.video_path.is_not(None),
            Reel.analysis_status == "Analysis Completed",
            Reel.editing_status == "Ready for Editing",
        )).all())
    queued = 0
    for reel_id in ids:
        with session_factory() as session:
            reel = session.get(Reel, reel_id)
            template = session.get(BrandTemplate, default_template.id)
            if reel is None or template is None or reel.editing_status != "Ready for Editing":
                continue
            if not reel.selected_headline:
                reel.selected_headline = reel.recommended_headline
            if not reel.selected_headline:
                continue
            if not reel.highlighted_phrase:
                reel.highlighted_phrase = suggest_highlight_phrase(reel.selected_headline)
            reel.selected_template_id = template.id
            session.commit()
        if schedule_render(reel_id, template_id=default_template.id, session_factory=session_factory, upload_dir=upload_dir):
            queued += 1
    return queued
