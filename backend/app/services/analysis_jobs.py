from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import logging
import os
from pathlib import Path
from threading import Lock

from sqlalchemy.orm import Session, sessionmaker

from ..database import SessionLocal
from ..models import Reel, utc_now
from .ai_analysis import AIAnalysisError, analyze_frames
from .frame_extraction import extract_representative_frames
from .video_acquisition import UPLOAD_DIR, _inside_uploads
from .video_edit_jobs import schedule_render
from .video_editor import suggest_highlight_phrase
from ..models import BrandTemplate
from sqlalchemy import select

logger = logging.getLogger("reelautomation.analysis")
# Local Ollama inference is memory intensive; serialize jobs to avoid starving
# one request while another video waits inside Ollama.
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="reel-analysis")
_lock = Lock()
_active: set[str] = set()
ANALYSIS_STALE_SECONDS = max(300, int(os.getenv("ANALYSIS_STALE_SECONDS", "3600")))


def _change(session_factory: sessionmaker, reel_id: str, **values: object) -> None:
    with session_factory() as session:
        reel = session.get(Reel, reel_id)
        if reel is None:
            return
        for name, value in values.items():
            setattr(reel, name, value)
        reel.updated_at = utc_now().replace(tzinfo=None)
        session.commit()


def mark_stale_analysis(*, session_factory: sessionmaker = SessionLocal, db_session: Session | None = None) -> int:
    cutoff = utc_now().replace(tzinfo=None) - timedelta(seconds=ANALYSIS_STALE_SECONDS)
    owns_session = db_session is None
    session = session_factory() if owns_session else db_session
    assert session is not None
    try:
        records = session.query(Reel).filter(Reel.analysis_status.in_(["Analysis Queued", "Analyzing"]), Reel.updated_at < cutoff).all()
        for reel in records:
            reel.analysis_status = "Analysis Failed"
            reel.analysis_error = "Analysis stopped before it completed. Retry analysis to try again."
            reel.updated_at = utc_now().replace(tzinfo=None)
            logger.warning("Stale analysis marked failed reel_id=%s", reel.id)
        if records:
            session.commit()
        return len(records)
    finally:
        if owns_session:
            session.close()


def queue_unstarted_analyses(*, session_factory: sessionmaker = SessionLocal) -> int:
    """Queue previously completed videos once after upgrading to Brick 6."""
    with session_factory() as session:
        ids = [row[0] for row in session.query(Reel.id).filter(
            Reel.acquisition_status == "Completed", Reel.video_path.is_not(None), Reel.analysis_status == "Not Started"
        ).all()]
    return sum(1 for reel_id in ids if schedule_analysis(reel_id, session_factory=session_factory))


def run_analysis(
    reel_id: str,
    *,
    session_factory: sessionmaker = SessionLocal,
    upload_dir: Path = UPLOAD_DIR,
    frame_extractor=extract_representative_frames,
    analyzer=analyze_frames,
) -> None:
    try:
        with session_factory() as session:
            reel = session.get(Reel, reel_id)
            if reel is None:
                return
            if reel.acquisition_status != "Completed" or not reel.video_path:
                raise RuntimeError("A downloaded or uploaded video is required before analysis.")
            video_path = _inside_uploads(upload_dir / reel.video_path, upload_dir)
            if not video_path.is_file():
                raise RuntimeError("The video file is missing. Reacquire or upload the video before analysis.")
            reel.analysis_status = "Analyzing"
            reel.analysis_error = None
            reel.updated_at = utc_now().replace(tzinfo=None)
            session.commit()
        logger.info("Video analysis started reel_id=%s", reel_id)
        with frame_extractor(video_path) as frames:
            result = analyzer(frames)
        _change(
            session_factory,
            reel_id,
            analysis_status="Analysis Completed",
            video_summary=result.video_summary,
            main_subject=result.main_subject,
            main_activity=result.main_activity,
            visual_setting=result.visual_setting,
            mood=result.mood,
            key_observations=result.key_observations,
            uncertainties=result.uncertainties,
            headline_options=[option.model_dump() for option in result.headline_options],
            recommended_headline=result.recommended_headline,
            recommendation_reason=result.recommendation_reason,
            analysis_error=None,
            analyzed_at=utc_now().replace(tzinfo=None),
        )
        logger.info("Video analysis completed reel_id=%s headlines=%s", reel_id, len(result.headline_options))
        _queue_recommended_render(reel_id, session_factory=session_factory, upload_dir=upload_dir)
    except Exception as exc:
        message = str(exc).replace("\r", " ").replace("\n", " ")[:1000] or "Video analysis failed."
        logger.error("Video analysis failed reel_id=%s error_type=%s reason=%s", reel_id, type(exc).__name__, message)
        failure_updates: dict[str, object] = {"analysis_status": "Analysis Failed", "analysis_error": message}
        if isinstance(exc, AIAnalysisError) and exc.headline_options:
            failure_updates["headline_options"] = [option.model_dump() for option in exc.headline_options]
            failure_updates["recommended_headline"] = exc.headline_options[0].text
            failure_updates["recommendation_reason"] = "Recovered from the AI response. Review the suggestion and edit it before rendering."
        _change(session_factory, reel_id, **failure_updates)


def _queue_recommended_render(reel_id: str, *, session_factory: sessionmaker, upload_dir: Path) -> bool:
    with session_factory() as session:
        reel = session.get(Reel, reel_id)
        if reel is None or reel.analysis_status != "Analysis Completed":
            return False
        template = session.scalar(select(BrandTemplate).where(BrandTemplate.is_default.is_(True)))
        if template is None:
            logger.warning("Automatic branded render skipped: no default template reel_id=%s", reel_id)
            return False
        if not reel.selected_headline:
            reel.selected_headline = reel.recommended_headline
        if not reel.selected_headline:
            logger.warning("Automatic branded render skipped: no headline reel_id=%s", reel_id)
            return False
        if not reel.highlighted_phrase:
            reel.highlighted_phrase = suggest_highlight_phrase(reel.selected_headline)
        reel.selected_template_id = template.id
        session.commit()
        template_id = template.id
    queued = schedule_render(reel_id, template_id=template_id, session_factory=session_factory, upload_dir=upload_dir)
    if not queued:
        logger.warning("Automatic branded render could not be queued reel_id=%s", reel_id)
    return queued


def schedule_analysis(reel_id: str, *, session_factory: sessionmaker = SessionLocal, upload_dir: Path = UPLOAD_DIR, force: bool = False) -> bool:
    with _lock:
        if reel_id in _active:
            return False
        with session_factory() as session:
            reel = session.get(Reel, reel_id)
            if reel is None or reel.acquisition_status != "Completed" or not reel.video_path:
                return False
            if reel.analysis_status in {"Analysis Queued", "Analyzing"}:
                return False
            if reel.analysis_status == "Analysis Completed" and not force:
                return False
            try:
                video_path = _inside_uploads(upload_dir / reel.video_path, upload_dir)
            except ValueError:
                return False
            if not video_path.is_file():
                return False
            reel.analysis_status = "Analysis Queued"
            reel.analysis_error = None
            reel.updated_at = utc_now().replace(tzinfo=None)
            session.commit()
        _active.add(reel_id)

    def work() -> None:
        try:
            run_analysis(reel_id, session_factory=session_factory, upload_dir=upload_dir)
        finally:
            with _lock:
                _active.discard(reel_id)

    try:
        _executor.submit(work)
        logger.info("Video analysis queued reel_id=%s", reel_id)
        return True
    except Exception as exc:
        with _lock:
            _active.discard(reel_id)
        _change(session_factory, reel_id, analysis_status="Analysis Failed", analysis_error="Analysis could not be scheduled. Retry to try again.")
        logger.error("Video analysis scheduling failed reel_id=%s error_type=%s", reel_id, type(exc).__name__)
        return False
