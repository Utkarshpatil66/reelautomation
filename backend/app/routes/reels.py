from datetime import timezone
from uuid import uuid4
from pathlib import Path
import mimetypes

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import BrandTemplate, Reel, utc_now
from ..schemas import HeadlineUpdate, PermissionConfirmation, PreviewRequest, ReelCreate, ReelRead, ReelUpdate, RenderRequest, RejectionRequest, RejectionReasonUpdate
from ..services.video_acquisition import UPLOAD_DIR, _inside_uploads, mark_stale_downloads, schedule_download
from ..services.analysis_jobs import mark_stale_analysis, schedule_analysis
from ..services.video_editor import EDITED_DIR, VideoRenderError, render_preview, suggest_highlight_phrase
from ..services.video_edit_jobs import mark_stale_renders, schedule_render
from ..services.caption_generator import generate_caption_draft

router = APIRouter(prefix="/reels", tags=["reels"])


@router.post("", response_model=ReelRead, status_code=status.HTTP_201_CREATED)
def create_reel(payload: ReelCreate, background_tasks: BackgroundTasks, db: Session = Depends(get_db)) -> Reel:
    existing = db.scalar(select(Reel).where(Reel.original_url == payload.original_url))
    if existing is not None:
        return existing
    created_at = payload.created_at or utc_now()
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    record = Reel(
        id=payload.id or f"RA-{uuid4().hex.upper()}",
        original_url=payload.original_url,
        platform=payload.platform,
        title=payload.title,
        status=payload.status,
        acquisition_status="Pending" if payload.permission_confirmed else "Manual Upload Required",
        download_progress=0.0,
        download_authorized=payload.permission_confirmed,
        error_message=None if payload.permission_confirmed else "Confirm that you own this video or have permission to download and use it, or upload a video file manually.",
        created_at=created_at.astimezone(timezone.utc).replace(tzinfo=None),
        updated_at=utc_now().replace(tzinfo=None),
    )
    db.add(record)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A reel with this ID or URL already exists.") from exc
    db.refresh(record)
    if payload.permission_confirmed:
        background_tasks.add_task(schedule_download, record.id)
    return record


@router.get("", response_model=list[ReelRead])
def list_reels(db: Session = Depends(get_db)) -> list[Reel]:
    mark_stale_downloads(db_session=db)
    mark_stale_analysis(db_session=db)
    return list(db.scalars(select(Reel).order_by(Reel.created_at.desc(), Reel.id.desc())).all())


@router.get("/{reel_id}", response_model=ReelRead)
def get_reel(reel_id: str, db: Session = Depends(get_db)) -> Reel:
    mark_stale_downloads(db_session=db)
    mark_stale_analysis(db_session=db)
    record = db.get(Reel, reel_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reel not found.")
    return record


@router.get("/{reel_id}/caption")
def get_caption_draft(reel_id: str, db: Session = Depends(get_db)) -> dict[str, str]:
    record = db.get(Reel, reel_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reel not found.")
    try:
        return generate_caption_draft(record)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.patch("/{reel_id}", response_model=ReelRead)
def update_reel(reel_id: str, payload: ReelUpdate, db: Session = Depends(get_db)) -> Reel:
    record = db.get(Reel, reel_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reel not found.")
    if payload.status == "Ready for Approval":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Use the Send to Approval Centre action after rendering completes.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(record, field, value)
    record.updated_at = utc_now().replace(tzinfo=None)
    db.commit()
    db.refresh(record)
    return record


@router.delete("/{reel_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_reel(reel_id: str, db: Session = Depends(get_db)) -> Response:
    record = db.get(Reel, reel_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reel not found.")
    db.delete(record)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{reel_id}/permanent", status_code=status.HTTP_204_NO_CONTENT)
def permanently_delete_rejected_reel(reel_id: str, db: Session = Depends(get_db)) -> Response:
    record = db.get(Reel, reel_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Reel not found.")
    if record.approval_status != "rejected":
        raise HTTPException(status_code=409, detail="Only rejected reels can be permanently deleted here.")

    # Delete only safe, reel-owned files that are not referenced by any other row.
    safe_files: list[Path] = []
    for filename, root in ((record.video_path, UPLOAD_DIR), (record.edited_video_path, EDITED_DIR)):
        if not filename or Path(filename).name != filename:
            continue
        if db.scalar(select(Reel.id).where(Reel.id != reel_id, Reel.video_path == filename).limit(1)) or db.scalar(select(Reel.id).where(Reel.id != reel_id, Reel.edited_video_path == filename).limit(1)):
            continue
        candidate = (root / filename).resolve()
        if root.resolve() in candidate.parents and candidate.is_file():
            safe_files.append(candidate)

    db.delete(record)
    db.commit()
    for path in safe_files:
        path.unlink(missing_ok=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{reel_id}/video")
def get_reel_video(reel_id: str, db: Session = Depends(get_db)) -> FileResponse:
    record = db.get(Reel, reel_id)
    if record is None or record.acquisition_status != "Completed" or not record.video_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video preview is not available.")
    try:
        path = _inside_uploads(UPLOAD_DIR / record.video_path, UPLOAD_DIR)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video preview is not available.") from exc
    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video preview is not available.")
    return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream", filename=path.name, content_disposition_type="inline")


@router.get("/{reel_id}/edited-video")
def get_edited_video(reel_id: str, download: bool = False, db: Session = Depends(get_db)) -> FileResponse:
    record = db.get(Reel, reel_id)
    if record is None or record.editing_status != "Rendering Completed" or not record.edited_video_path:
        raise HTTPException(status_code=404, detail="Edited video is not available.")
    if Path(record.edited_video_path).name != record.edited_video_path:
        raise HTTPException(status_code=404, detail="Edited video is not available.")
    path = (EDITED_DIR / record.edited_video_path).resolve()
    if EDITED_DIR.resolve() not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="Edited video is not available.")
    return FileResponse(path, media_type="video/mp4", filename=path.name, content_disposition_type="attachment" if download else "inline")


def _analysis_record(reel_id: str, db: Session) -> Reel:
    mark_stale_analysis(db_session=db)
    record = db.get(Reel, reel_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reel not found.")
    return record


def _require_video(record: Reel) -> None:
    if record.acquisition_status != "Completed" or not record.video_path:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A downloaded or uploaded video is required before analysis.")
    try:
        path = _inside_uploads(UPLOAD_DIR / record.video_path, UPLOAD_DIR)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The stored video path is invalid. Reacquire or upload the video before analysis.") from exc
    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The video file is missing. Reacquire or upload the video before analysis.")


@router.post("/{reel_id}/analyze", response_model=ReelRead, status_code=status.HTTP_202_ACCEPTED)
def analyze_reel(reel_id: str, db: Session = Depends(get_db)) -> Reel:
    record = _analysis_record(reel_id, db)
    _require_video(record)
    if record.analysis_status in {"Analysis Queued", "Analyzing"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Analysis is already queued or running.")
    if record.analysis_status == "Analysis Completed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Analysis is already complete. Use reanalyze to generate new suggestions.")
    if not schedule_analysis(reel_id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Analysis could not be queued. Check the video and try again.")
    db.refresh(record)
    return record


@router.get("/{reel_id}/analysis", response_model=ReelRead)
def get_reel_analysis(reel_id: str, db: Session = Depends(get_db)) -> Reel:
    return _analysis_record(reel_id, db)


@router.post("/{reel_id}/reanalyze", response_model=ReelRead, status_code=status.HTTP_202_ACCEPTED)
def reanalyze_reel(reel_id: str, db: Session = Depends(get_db)) -> Reel:
    record = _analysis_record(reel_id, db)
    _require_video(record)
    if record.analysis_status in {"Analysis Queued", "Analyzing"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Analysis is already queued or running.")
    if not schedule_analysis(reel_id, force=True):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Analysis could not be queued. Check the video and try again.")
    db.refresh(record)
    return record


@router.patch("/{reel_id}/headline", response_model=ReelRead)
def save_headline(reel_id: str, payload: HeadlineUpdate, db: Session = Depends(get_db)) -> Reel:
    record = db.get(Reel, reel_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reel not found.")
    if record.analysis_status not in {"Analysis Completed", "Analysis Failed"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Complete analysis, or wait for it to fail, before saving a headline.")
    if record.editing_status in {"Rendering Queued", "Rendering"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A video render is already running for this reel.")
    if record.acquisition_status != "Completed" or not record.video_path:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A downloaded or uploaded original video is required before rendering.")
    template = db.get(BrandTemplate, payload.template_id) if payload.template_id else db.query(BrandTemplate).filter(BrandTemplate.is_default.is_(True)).first()
    record.selected_headline = payload.selected_headline
    record.highlighted_phrase = payload.highlighted_phrase or suggest_highlight_phrase(payload.selected_headline)
    if template is not None:
        record.selected_template_id = template.id
    record.updated_at = utc_now().replace(tzinfo=None)
    db.commit()
    db.refresh(record)
    # Keep headline selection usable for databases created before brand templates
    # existed. The render action will become available once a template is created.
    if template is None:
        return record
    if not schedule_render(record.id, template_id=template.id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Headline was saved, but the render could not be queued. Use Generate edited video to retry.")
    db.refresh(record)
    return record


@router.post("/{reel_id}/render", response_model=ReelRead, status_code=status.HTTP_202_ACCEPTED)
def render_reel(reel_id: str, payload: RenderRequest, db: Session = Depends(get_db)) -> Reel:
    record = db.get(Reel, reel_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Reel not found.")
    if not record.selected_headline or not record.selected_headline.strip():
        raise HTTPException(status_code=409, detail="Select and save a headline before rendering.")
    if record.acquisition_status != "Completed" or not record.video_path:
        raise HTTPException(status_code=409, detail="A downloaded or uploaded original video is required before rendering.")
    if record.editing_status in {"Rendering Queued", "Rendering"}:
        raise HTTPException(status_code=409, detail="A render is already queued or running for this reel.")
    if payload.template_id and db.get(BrandTemplate, payload.template_id) is None:
        raise HTTPException(status_code=404, detail="Brand template not found.")
    if not schedule_render(record.id, template_id=payload.template_id):
        raise HTTPException(status_code=409, detail="Render could not be queued. Check the video, headline, and template, then retry.")
    db.refresh(record)
    return record


@router.get("/{reel_id}/editing-status", response_model=ReelRead)
def get_editing_status(reel_id: str, db: Session = Depends(get_db)) -> Reel:
    mark_stale_renders(db_session=db)
    record = db.get(Reel, reel_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Reel not found.")
    return record


@router.post("/{reel_id}/preview")
async def preview_reel_template(reel_id: str, payload: PreviewRequest, db: Session = Depends(get_db)) -> Response:
    record = db.get(Reel, reel_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Reel not found.")
    if record.acquisition_status != "Completed" or not record.video_path:
        raise HTTPException(status_code=409, detail="A downloaded or uploaded original video is required for a preview.")
    try:
        source = _inside_uploads(UPLOAD_DIR / record.video_path, UPLOAD_DIR)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail="The original video path is invalid.") from exc
    headline = payload.headline or record.selected_headline or record.recommended_headline
    if not headline:
        raise HTTPException(status_code=409, detail="Select or generate a headline before previewing the template.")
    template_id = payload.template_id or record.selected_template_id
    if not template_id:
        raise HTTPException(status_code=409, detail="Choose a branding template before previewing.")
    try:
        preview = await run_in_threadpool(
            render_preview,
            source=source,
            headline=headline,
            highlighted_phrase=payload.highlighted_phrase or record.highlighted_phrase or suggest_highlight_phrase(headline),
            template_id=template_id,
            branding_settings=payload.branding_settings.model_dump(),
            original_header_settings=payload.original_header_settings.model_dump(),
            headline_settings=payload.headline_settings.model_dump(),
            logo_settings=payload.logo_settings.model_dump(),
            username_settings=payload.username_settings.model_dump(),
            video_settings=payload.video_settings.model_dump(),
        )
        content = preview.read_bytes()
        preview.unlink(missing_ok=True)
        return Response(content=content, media_type="image/png")
    except (VideoRenderError, ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/{reel_id}/approval", response_model=ReelRead)
def send_to_approval(reel_id: str, db: Session = Depends(get_db)) -> Reel:
    record = db.get(Reel, reel_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Reel not found.")
    if record.editing_status != "Rendering Completed" or not record.edited_video_path:
        raise HTTPException(status_code=409, detail="Only successfully rendered videos can be sent to the Approval Centre.")
    path = (EDITED_DIR / record.edited_video_path).resolve()
    if EDITED_DIR.resolve() not in path.parents or not path.is_file():
        raise HTTPException(status_code=409, detail="The edited video file is missing. Render the video again before approval.")
    record.status = "Ready for Approval"
    record.updated_at = utc_now().replace(tzinfo=None)
    db.commit()
    db.refresh(record)
    return record


def _reviewable_reel(reel_id: str, db: Session) -> Reel:
    record = db.get(Reel, reel_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Reel not found.")
    if record.editing_status != "Rendering Completed" or not record.edited_video_path:
        raise HTTPException(status_code=409, detail="Only successfully rendered reels can be reviewed.")
    if Path(record.edited_video_path).name != record.edited_video_path:
        raise HTTPException(status_code=409, detail="The edited video reference is invalid.")
    path = (EDITED_DIR / record.edited_video_path).resolve()
    if EDITED_DIR.resolve() not in path.parents or not path.is_file():
        raise HTTPException(status_code=409, detail="The rendered video file is missing. Render the reel again before reviewing it.")
    return record


@router.post("/{reel_id}/approve", response_model=ReelRead)
def approve_reel(reel_id: str, db: Session = Depends(get_db)) -> Reel:
    record = _reviewable_reel(reel_id, db)
    if record.approval_status != "pending":
        raise HTTPException(status_code=409, detail="This reel already has an approval decision.")
    record.approval_status = "approved"
    record.approved_at = utc_now().replace(tzinfo=None)
    record.rejected_at = None
    record.rejection_reason = None
    record.status = "Approved"
    record.updated_at = utc_now().replace(tzinfo=None)
    db.commit()
    db.refresh(record)
    return record


@router.post("/{reel_id}/reject", response_model=ReelRead)
def reject_reel(reel_id: str, payload: RejectionRequest, db: Session = Depends(get_db)) -> Reel:
    record = _reviewable_reel(reel_id, db)
    if record.approval_status != "pending":
        raise HTTPException(status_code=409, detail="This reel already has an approval decision.")
    record.approval_status = "rejected"
    record.rejected_at = utc_now().replace(tzinfo=None)
    record.approved_at = None
    record.rejection_reason = payload.reason
    record.status = "Rejected"
    record.updated_at = utc_now().replace(tzinfo=None)
    db.commit()
    db.refresh(record)
    return record


@router.post("/{reel_id}/restore", response_model=ReelRead)
def restore_reel(reel_id: str, db: Session = Depends(get_db)) -> Reel:
    record = _reviewable_reel(reel_id, db)
    if record.approval_status not in {"approved", "rejected"}:
        raise HTTPException(status_code=409, detail="Only an approved or rejected reel can be restored to pending review.")
    record.approval_status = "pending"
    record.approved_at = None
    record.rejected_at = None
    record.rejection_reason = None
    record.status = "Ready for Approval"
    record.updated_at = utc_now().replace(tzinfo=None)
    db.commit()
    db.refresh(record)
    return record


@router.patch("/{reel_id}/rejection-reason", response_model=ReelRead)
def update_rejection_reason(reel_id: str, payload: RejectionReasonUpdate, db: Session = Depends(get_db)) -> Reel:
    record = db.get(Reel, reel_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Reel not found.")
    if record.approval_status != "rejected":
        raise HTTPException(status_code=409, detail="A rejection reason can only be changed for a rejected reel.")
    record.rejection_reason = payload.reason
    record.updated_at = utc_now().replace(tzinfo=None)
    db.commit()
    db.refresh(record)
    return record


@router.post("/{reel_id}/retry-download", response_model=ReelRead, status_code=status.HTTP_202_ACCEPTED)
def retry_download(reel_id: str, confirmation: PermissionConfirmation, background_tasks: BackgroundTasks, db: Session = Depends(get_db)) -> Reel:
    mark_stale_downloads(db_session=db)
    record = db.get(Reel, reel_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reel not found.")
    if record.acquisition_status == "Completed" and record.video_path:
        try:
            if _inside_uploads(UPLOAD_DIR / record.video_path, UPLOAD_DIR).is_file():
                return record
        except ValueError:
            pass
    if record.acquisition_status == "Downloading":
        return record
    if not confirmation.permission_confirmed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Confirm that you own this video or have permission to download and use it.")
    record.download_authorized = True
    record.acquisition_status = "Pending"
    record.status = "Submitted"
    record.download_progress = 0
    record.error_message = None
    record.updated_at = utc_now().replace(tzinfo=None)
    db.commit()
    db.refresh(record)
    background_tasks.add_task(schedule_download, record.id)
    return record


MAX_MANUAL_UPLOAD_BYTES = 1024 * 1024 * 1024


@router.post("/{reel_id}/upload", response_model=ReelRead)
async def upload_video(reel_id: str, file: UploadFile = File(...), permission_confirmed: bool = Form(False), db: Session = Depends(get_db)) -> Reel:
    record = db.get(Reel, reel_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reel not found.")
    if not permission_confirmed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Confirm that you own this video or have permission to use it.")
    if not file.content_type or not file.content_type.startswith("video/"):
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Choose a video file.")
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    extension = Path(file.filename or "").suffix.lower()
    allowed_extensions = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}
    if extension not in allowed_extensions:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Use an MP4, MOV, M4V, WebM, MKV, or AVI video file.")
    target = UPLOAD_DIR / f"manual-{uuid4().hex}{extension}"
    safe_target = _inside_uploads(target, UPLOAD_DIR)

    def write_upload() -> int:
        total = 0
        with safe_target.open("xb") as output:
            while chunk := file.file.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_MANUAL_UPLOAD_BYTES:
                    raise ValueError("Video upload exceeds the 1 GB size limit.")
                output.write(chunk)
        return total

    size = 0
    try:
        size = await run_in_threadpool(write_upload)
        if size == 0:
            raise ValueError("The selected video file is empty.")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE if "1 GB" in str(exc) else status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The video upload could not be saved.") from exc
    finally:
        if size == 0:
            safe_target.unlink(missing_ok=True)
        await file.close()

    record.video_path = safe_target.relative_to(UPLOAD_DIR.resolve()).as_posix()
    record.video_size_bytes = size
    record.download_authorized = True
    record.acquisition_status = "Completed"
    record.download_progress = 100
    record.status = "Ready for AI Analysis"
    record.error_message = None
    record.updated_at = utc_now().replace(tzinfo=None)
    db.commit()
    db.refresh(record)
    schedule_analysis(record.id)
    db.refresh(record)
    return record
