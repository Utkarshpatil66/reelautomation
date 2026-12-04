from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Reel
from ..schemas import ReelRead
from ..services.video_editor import EDITED_DIR

router = APIRouter(prefix="/approval", tags=["approval"])


def _rendered(status: str, db: Session) -> list[Reel]:
    records = db.scalars(
        select(Reel)
        .where(
            Reel.approval_status == status,
            Reel.editing_status == "Rendering Completed",
            Reel.edited_video_path.is_not(None),
        )
        .order_by(Reel.edited_at.desc(), Reel.id.desc())
    ).all()
    available: list[Reel] = []
    root = EDITED_DIR.resolve()
    for record in records:
        filename = record.edited_video_path
        if not filename or Path(filename).name != filename:
            continue
        path = (root / filename).resolve()
        if root in path.parents and path.is_file():
            available.append(record)
    return available


@router.get("/pending", response_model=list[ReelRead])
def list_pending_approval(db: Session = Depends(get_db)) -> list[Reel]:
    return _rendered("pending", db)


@router.get("/approved", response_model=list[ReelRead])
def list_approved(db: Session = Depends(get_db)) -> list[Reel]:
    return _rendered("approved", db)


@router.get("/rejected", response_model=list[ReelRead])
def list_rejected(db: Session = Depends(get_db)) -> list[Reel]:
    return _rendered("rejected", db)
