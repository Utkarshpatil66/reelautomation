from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from backend.app.database import Base
from backend.app.models import Reel
from backend.app.routes import approval as approval_routes
from backend.app.routes import reels as reel_routes
from backend.app.schemas import RejectionReasonUpdate, RejectionRequest


@pytest.fixture
def context(tmp_path, monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    edited_dir = tmp_path / "edited"
    upload_dir = tmp_path / "uploads"
    edited_dir.mkdir()
    upload_dir.mkdir()
    monkeypatch.setattr(reel_routes, "EDITED_DIR", edited_dir)
    monkeypatch.setattr(reel_routes, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(approval_routes, "EDITED_DIR", edited_dir)
    yield sessions, edited_dir, upload_dir
    engine.dispose()


def add_rendered(sessions, edited_dir, reel_id: str, filename: str) -> Reel:
    (edited_dir / filename).write_bytes(b"rendered video")
    with sessions() as db:
        reel = Reel(
            id=reel_id,
            original_url=f"https://www.instagram.com/reel/{reel_id}/",
            platform="Instagram",
            status="Ready for Approval",
            editing_status="Rendering Completed",
            edited_video_path=filename,
            edited_at=datetime.now(timezone.utc).replace(tzinfo=None),
            selected_headline="A headline based on the reel",
        )
        db.add(reel)
        db.commit()
        db.refresh(reel)
        return reel


def test_rendered_approval_rejection_restore_and_persistence(context):
    sessions, edited_dir, _ = context
    add_rendered(sessions, edited_dir, "approved-one", "one.mp4")
    add_rendered(sessions, edited_dir, "rejected-two", "two.mp4")

    with sessions() as db:
        assert {item.id for item in approval_routes.list_pending_approval(db)} == {"approved-one", "rejected-two"}
        approved = reel_routes.approve_reel("approved-one", db)
        assert approved.approval_status == "approved" and approved.approved_at
        assert approval_routes.list_approved(db)[0].id == "approved-one"
        with pytest.raises(HTTPException) as duplicate:
            reel_routes.approve_reel("approved-one", db)
        assert duplicate.value.status_code == 409

        rejected = reel_routes.reject_reel("rejected-two", RejectionRequest(reason="Needs a tighter opening"), db)
        assert rejected.approval_status == "rejected"
        assert approval_routes.list_rejected(db)[0].rejection_reason == "Needs a tighter opening"
        changed = reel_routes.update_rejection_reason("rejected-two", RejectionReasonUpdate(reason="Use a faster opening"), db)
        assert changed.rejection_reason == "Use a faster opening"
        restored = reel_routes.restore_reel("rejected-two", db)
        assert restored.approval_status == "pending" and restored.rejected_at is None

    # A newly opened database session observes the persisted choice; restore is Undo.
    with sessions() as db:
        assert db.get(Reel, "approved-one").approval_status == "approved"
        assert reel_routes.restore_reel("approved-one", db).approval_status == "pending"


def test_only_existing_rendered_files_are_reviewable(context):
    sessions, _, _ = context
    with sessions() as db:
        with pytest.raises(HTTPException) as missing_id:
            reel_routes.approve_reel("no-such-reel", db)
        assert missing_id.value.status_code == 404

        db.add(Reel(id="not-rendered", original_url="https://www.instagram.com/reel/not-rendered/", platform="Instagram"))
        db.commit()
        with pytest.raises(HTTPException) as not_rendered:
            reel_routes.approve_reel("not-rendered", db)
        assert not_rendered.value.status_code == 409

        db.add(Reel(id="missing-file", original_url="https://www.instagram.com/reel/missing-file/", platform="Instagram", editing_status="Rendering Completed", edited_video_path="gone.mp4"))
        db.commit()
        with pytest.raises(HTTPException) as absent_file:
            reel_routes.approve_reel("missing-file", db)
        assert absent_file.value.status_code == 409


def test_rejected_delete_removes_only_its_own_files(context):
    sessions, edited_dir, upload_dir = context
    reel = add_rendered(sessions, edited_dir, "delete-this", "owned.mp4")
    (upload_dir / "source.mp4").write_bytes(b"source")
    (upload_dir / "unrelated.mp4").write_bytes(b"keep")
    with sessions() as db:
        stored = db.get(Reel, reel.id)
        stored.video_path = "source.mp4"
        stored.approval_status = "rejected"
        db.commit()
        response = reel_routes.permanently_delete_rejected_reel(reel.id, db)
        assert response.status_code == 204
        assert db.get(Reel, reel.id) is None
    assert not (edited_dir / "owned.mp4").exists()
    assert not (upload_dir / "source.mp4").exists()
    assert (upload_dir / "unrelated.mp4").read_bytes() == b"keep"
