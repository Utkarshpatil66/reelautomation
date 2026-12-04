from pathlib import Path

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import engine, get_db
from ..services.storage_cleanup import cleanup_storage, get_storage_settings, storage_usage, update_auto_cleanup

router = APIRouter(prefix="/storage", tags=["storage"])


class AutoCleanupUpdate(BaseModel):
    auto_cleanup: bool


@router.get("")
def read_storage(db: Session = Depends(get_db)) -> dict:
    settings = get_storage_settings(session_factory=lambda: db)
    database_path = Path(engine.url.database) if engine.url.database and engine.url.database != ":memory:" else None
    return {**settings, "usage": storage_usage(database_path=database_path)}


@router.patch("/settings")
def patch_storage_settings(payload: AutoCleanupUpdate, db: Session = Depends(get_db)) -> dict:
    return update_auto_cleanup(payload.auto_cleanup, session_factory=lambda: db)


@router.post("/cleanup")
def run_manual_cleanup(db: Session = Depends(get_db)) -> dict:
    result = cleanup_storage(session_factory=lambda: db, force=True)
    database_path = Path(engine.url.database) if engine.url.database and engine.url.database != ":memory:" else None
    return {**result, "usage": storage_usage(database_path=database_path)}
