from datetime import timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import PublishingJob, Reel, utc_now
from ..schemas import PublishingJobCreate, PublishingJobRead, validate_meta_schedule_window
from ..services.publishing_jobs import dispatch_publishing_job
from ..services.video_editor import EDITED_DIR

router = APIRouter(prefix="/publishing/jobs", tags=["publishing"])


def _approved_render(reel_id: str, db: Session) -> Reel:
    reel = db.get(Reel, reel_id)
    if reel is None:
        raise HTTPException(status_code=404, detail="Reel not found.")
    if reel.approval_status != "approved":
        raise HTTPException(status_code=409, detail="Only approved reels can be scheduled.")
    if reel.editing_status != "Rendering Completed" or not reel.edited_video_path:
        raise HTTPException(status_code=409, detail="The reel does not have a successfully rendered video.")
    if Path(reel.edited_video_path).name != reel.edited_video_path:
        raise HTTPException(status_code=409, detail="The rendered video reference is invalid.")
    root = EDITED_DIR.resolve()
    video = (root / reel.edited_video_path).resolve()
    if root not in video.parents or not video.is_file() or video.stat().st_size <= 0:
        raise HTTPException(status_code=409, detail="The rendered video file is missing or invalid.")
    return reel


@router.post("", response_model=PublishingJobRead, status_code=status.HTTP_201_CREATED)
def create_publishing_job(payload: PublishingJobCreate, db: Session = Depends(get_db)) -> PublishingJob:
    _approved_render(payload.reel_id, db)
    scheduled_at = payload.scheduled_at.astimezone(timezone.utc).replace(tzinfo=None)
    job = PublishingJob(
        id=f"PUB-{uuid4().hex.upper()}",
        reel_id=payload.reel_id,
        scheduled_at=scheduled_at,
        caption=payload.caption,
        platforms=list(payload.platforms),
        status="queued",
        dry_run=payload.dry_run,
        attempts=0,
        errors=[],
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    dispatch_publishing_job(job.id)
    return job


@router.get("", response_model=list[PublishingJobRead])
def list_publishing_jobs(reel_id: str | None = Query(default=None, max_length=80), db: Session = Depends(get_db)) -> list[PublishingJob]:
    query = select(PublishingJob).order_by(PublishingJob.created_at.desc(), PublishingJob.id.desc())
    if reel_id:
        query = query.where(PublishingJob.reel_id == reel_id)
    return list(db.scalars(query).all())


@router.post("/{job_id}/retry", response_model=PublishingJobRead)
def retry_publishing_job(job_id: str, db: Session = Depends(get_db)) -> PublishingJob:
    job = db.get(PublishingJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Publishing job not found.")
    if job.status != "failed":
        raise HTTPException(status_code=409, detail="Only failed publishing jobs can be retried.")
    _approved_render(job.reel_id, db)
    try:
        validate_meta_schedule_window(job.scheduled_at.replace(tzinfo=timezone.utc))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=f"{exc} Create a new schedule with an updated date and time.") from exc
    job.status = "queued"
    job.last_error = None
    job.updated_at = utc_now().replace(tzinfo=None)
    db.commit()
    db.refresh(job)
    dispatch_publishing_job(job.id)
    return job
