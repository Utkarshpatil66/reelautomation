from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base
from backend.app.models import PublishingJob, Reel, StorageSettings
from backend.app.services import storage_cleanup


def setup(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'storage.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    data = tmp_path / "data"
    uploads = data / "uploads"
    edited = data / "edited"
    uploads.mkdir(parents=True)
    edited.mkdir(parents=True)
    return engine, sessions, data, uploads, edited


def add_reel(session, reel_id: str, uploads: Path, edited: Path, *, analysis="Analysis Completed", job_status=None, dry_run=False, job_age_days=9):
    original = uploads / f"{reel_id}.mp4"
    output = edited / f"{reel_id}.mp4"
    original.write_bytes(b"original-media")
    output.write_bytes(b"edited-media")
    old = (datetime.now(timezone.utc) - timedelta(days=10)).timestamp()
    import os
    os.utime(original, (old, old))
    os.utime(output, (old, old))
    reel = Reel(
        id=reel_id, original_url=f"https://youtube.com/shorts/{reel_id}", platform="YouTube",
        acquisition_status="Completed", video_path=original.name, analysis_status=analysis,
        editing_status="Rendering Completed", edited_video_path=output.name, approval_status="approved",
    )
    session.add(reel)
    if job_status:
        session.add(PublishingJob(
            id=f"job-{reel_id}", reel_id=reel_id, scheduled_at=datetime.now(timezone.utc), caption="caption",
            platforms=["Instagram"], status=job_status, dry_run=dry_run, attempts=1, errors=[],
            updated_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=job_age_days),
        ))
    session.commit()
    return original, output


def test_removes_old_original_and_scheduled_edit_after_retention_and_clears_paths(tmp_path: Path):
    engine, sessions, data, uploads, edited = setup(tmp_path)
    try:
        with sessions() as db:
            original, output = add_reel(db, "eligible", uploads, edited, job_status="scheduled")
        result = storage_cleanup.cleanup_storage(session_factory=sessions, data_dir=data, uploads_dir=uploads,
                                                edited_dir=edited, now=datetime.now(timezone.utc))
        assert result["deleted"] == {"original_videos": 1, "edited_videos": 1, "temporary_directories": 0}
        assert not original.exists() and not output.exists()
        with sessions() as db:
            reel = db.get(Reel, "eligible")
            assert reel.video_path is None and reel.video_size_bytes is None
            assert reel.edited_video_path is None and reel.edited_video_size is None
    finally:
        engine.dispose()


def test_failed_pending_dry_run_and_unanalyzed_media_are_preserved(tmp_path: Path):
    engine, sessions, data, uploads, edited = setup(tmp_path)
    try:
        files = {}
        with sessions() as db:
            for reel_id, status, dry in [("failed", "failed", False), ("queued", "queued", False),
                                         ("running", "running", False), ("dry", "dry_run_completed", True)]:
                files[reel_id] = add_reel(db, reel_id, uploads, edited, job_status=status, dry_run=dry)
            files["unanalyzed"] = add_reel(db, "unanalyzed", uploads, edited, analysis="Analysis Failed")
        result = storage_cleanup.cleanup_storage(session_factory=sessions, data_dir=data, uploads_dir=uploads,
                                                edited_dir=edited, now=datetime.now(timezone.utc))
        assert result["deleted"]["original_videos"] == 0
        assert result["deleted"]["edited_videos"] == 0
        assert all(original.is_file() and output.is_file() for original, output in files.values())
    finally:
        engine.dispose()


def test_recent_scheduled_edit_and_unsafe_paths_are_preserved(tmp_path: Path):
    engine, sessions, data, uploads, edited = setup(tmp_path)
    try:
        with sessions() as db:
            original, output = add_reel(db, "recent", uploads, edited, job_status="scheduled", job_age_days=3)
            unsafe = Reel(id="unsafe", original_url="https://youtube.com/shorts/unsafe", platform="YouTube",
                          acquisition_status="Completed", video_path="../outside.mp4", analysis_status="Analysis Completed",
                          editing_status="Rendering Completed")
            db.add(unsafe)
            db.commit()
        result = storage_cleanup.cleanup_storage(session_factory=sessions, data_dir=data, uploads_dir=uploads,
                                                edited_dir=edited, now=datetime.now(timezone.utc))
        assert result["deleted"]["original_videos"] == 1
        assert result["deleted"]["edited_videos"] == 0
        assert not original.exists() and output.exists()
        assert result["skipped"]["unsafe_or_missing_paths"] >= 1
    finally:
        engine.dispose()


def test_auto_toggle_and_manual_cleanup(tmp_path: Path):
    engine, sessions, data, uploads, edited = setup(tmp_path)
    try:
        with sessions() as db:
            original, output = add_reel(db, "paused", uploads, edited)
            db.add(StorageSettings(id="default", auto_cleanup=False))
            db.commit()
        automatic = storage_cleanup.cleanup_storage(session_factory=sessions, data_dir=data, uploads_dir=uploads, edited_dir=edited)
        assert automatic["disabled"] is True
        assert original.exists() and output.exists()
        storage_cleanup.update_auto_cleanup(True, session_factory=sessions)
        manual = storage_cleanup.cleanup_storage(session_factory=sessions, data_dir=data, uploads_dir=uploads,
                                                edited_dir=edited, force=True)
        assert manual["deleted"]["original_videos"] == 1
        assert not original.exists()
    finally:
        engine.dispose()


def test_only_stale_abandoned_temporary_directories_are_removed(tmp_path: Path):
    engine, sessions, data, uploads, edited = setup(tmp_path)
    try:
        old = data / "reel-edit-text-abandoned"
        recent = data / "reel-preview-text-recent"
        old.mkdir(); recent.mkdir()
        (old / "filter.txt").write_bytes(b"old temp")
        (recent / "filter.txt").write_bytes(b"recent temp")
        import os
        stamp = (datetime.now(timezone.utc) - timedelta(days=2)).timestamp()
        os.utime(old, (stamp, stamp))
        result = storage_cleanup.cleanup_storage(session_factory=sessions, data_dir=data, uploads_dir=uploads,
                                                edited_dir=edited, now=datetime.now(timezone.utc))
        assert result["deleted"]["temporary_directories"] == 1
        assert not old.exists() and recent.exists()
    finally:
        engine.dispose()


def test_abandoned_temp_sweep_waits_while_analysis_is_active(tmp_path: Path):
    engine, sessions, data, uploads, edited = setup(tmp_path)
    try:
        with sessions() as db:
            db.add(Reel(id="active", original_url="https://youtube.com/shorts/active", platform="YouTube",
                        acquisition_status="Completed", analysis_status="Analyzing", editing_status="Rendering Queued"))
            db.commit()
        old = data / "reel-analysis-frames-running"
        old.mkdir()
        import os
        stamp = (datetime.now(timezone.utc) - timedelta(days=2)).timestamp()
        os.utime(old, (stamp, stamp))
        storage_cleanup.cleanup_storage(session_factory=sessions, data_dir=data, uploads_dir=uploads,
                                        edited_dir=edited, now=datetime.now(timezone.utc))
        assert old.exists()
    finally:
        engine.dispose()


def test_usage_reports_storage_by_category_without_following_symlinks(tmp_path: Path):
    data = tmp_path / "data"
    uploads = data / "uploads"
    edited = data / "edited"
    branding = data / "branding"
    previews = data / "previews"
    for directory in (uploads, edited, branding, previews):
        directory.mkdir(parents=True)
    (uploads / "source.mp4").write_bytes(b"12345")
    (edited / "render.mp4").write_bytes(b"1234567")
    (branding / "logo.png").write_bytes(b"123")
    (previews / "preview.png").write_bytes(b"12")
    usage = storage_cleanup.storage_usage(data_dir=data, uploads_dir=uploads, edited_dir=edited,
                                          branding_dir=branding, previews_dir=previews)
    assert usage["original_videos"]["bytes"] == 5
    assert usage["edited_videos"]["bytes"] == 7
    assert usage["brand_assets"]["bytes"] == 3
    assert usage["previews"]["bytes"] == 2
    assert usage["total"]["bytes"] == 17
