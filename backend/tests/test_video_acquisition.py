from pathlib import Path
from datetime import timedelta
from threading import Event

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base
from backend.app.models import Reel, utc_now
from backend.app.services import video_acquisition as acquisition
from backend.app.services.video_acquisition import download_reel
from backend.app.services.video_acquisition import calculate_progress, mark_stale_downloads


def test_progress_handles_unknown_zero_and_estimated_totals():
    assert calculate_progress({"downloaded_bytes": 15}) is None
    assert calculate_progress({"downloaded_bytes": 15, "total_bytes": 0}) is None
    assert calculate_progress({"downloaded_bytes": 25, "total_bytes": 0, "total_bytes_estimate": 100}) == 25.0
    assert calculate_progress({"downloaded_bytes": 25, "total_bytes": 100}) == 25.0
    assert calculate_progress({"downloaded_bytes": 2, "total_bytes": float("nan")}) is None


def session_factory(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)


def add_reel(factory, url="https://www.youtube.com/shorts/mock123", platform="YouTube") -> str:
    with factory() as session:
        session.add(Reel(id="test-reel", original_url=url, platform=platform))
        session.commit()
    return "test-reel"


def read_reel(factory, reel_id="test-reel") -> Reel:
    with factory() as session:
        reel = session.get(Reel, reel_id)
        assert reel is not None
        session.expunge(reel)
        return reel


def test_supported_urls_are_recognized():
    from backend.app.schemas import detect_platform

    assert detect_platform("https://www.youtube.com/shorts/abc") == "YouTube"
    assert detect_platform("https://www.instagram.com/reel/abc/") == "Instagram"


def test_mocked_success_sets_completed_and_file_path(tmp_path: Path):
    engine, factory = session_factory(tmp_path)
    reel_id = add_reel(factory)
    uploads = tmp_path / "uploads"

    class FakeYDL:
        def __init__(self, options):
            self.options = options

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def extract_info(self, url, download=True):
            path = uploads / "reel-test.mp4"
            path.write_bytes(b"video")
            self.options["progress_hooks"][0]({"status": "downloading", "downloaded_bytes": 8, "total_bytes": 10})
            self.options["progress_hooks"][0]({"status": "finished", "filename": str(path)})
            return {"filepath": str(path)}

    download_reel(reel_id, session_factory=factory, ydl_factory=FakeYDL, upload_dir=uploads)
    record = read_reel(factory)
    assert record.acquisition_status == "Completed"
    assert record.status == "Ready for AI Analysis"
    assert record.download_progress == 100
    assert record.video_path == "reel-test.mp4"
    assert (uploads / record.video_path).read_bytes() == b"video"
    engine.dispose()


def test_failure_cleans_partial_download_and_reports_error(tmp_path: Path):
    engine, factory = session_factory(tmp_path)
    reel_id = add_reel(factory)
    uploads = tmp_path / "uploads"

    class FailedYDL:
        def __init__(self, options):
            self.options = options

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def extract_info(self, *_args, **_kwargs):
            temp = uploads / "partial.part"
            temp.write_bytes(b"partial")
            self.options["progress_hooks"][0]({"status": "downloading", "filename": str(temp), "downloaded_bytes": 5, "total_bytes": 10})
            raise RuntimeError("download failed")

    download_reel(reel_id, session_factory=factory, ydl_factory=FailedYDL, upload_dir=uploads)
    record = read_reel(factory)
    assert record.acquisition_status == "Failed"
    assert "download failed" in (record.error_message or "")
    assert not list(uploads.glob("*"))
    engine.dispose()


def test_missing_or_empty_output_is_a_failure(tmp_path: Path):
    for empty in (False, True):
        case_dir = tmp_path / f"case-{empty}"
        case_dir.mkdir()
        engine, factory = session_factory(case_dir)
        reel_id = add_reel(factory)
        uploads = tmp_path / f"uploads-{empty}"

        class NoOutputYDL:
            def __init__(self, options): self.options = options
            def __enter__(self): return self
            def __exit__(self, *_): return False
            def prepare_filename(self, _): return str(uploads / "missing.mp4")
            def extract_info(self, *_args, **_kwargs):
                uploads.mkdir(parents=True, exist_ok=True)
                path = uploads / "missing.mp4"
                if empty: path.write_bytes(b"")
                return {"filepath": str(path)}

        download_reel(reel_id, session_factory=factory, ydl_factory=NoOutputYDL, upload_dir=uploads)
        record = read_reel(factory)
        assert record.acquisition_status == "Failed"
        assert record.video_path is None
        assert not list(uploads.glob("*"))
        engine.dispose()


def test_private_or_auth_required_uses_manual_fallback(tmp_path: Path):
    engine, factory = session_factory(tmp_path)
    reel_id = add_reel(factory)

    class PrivateYDL:
        def __init__(self, *_): pass
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def extract_info(self, *_args, **_kwargs): raise RuntimeError("Login required for private video")

    download_reel(reel_id, session_factory=factory, ydl_factory=PrivateYDL, upload_dir=tmp_path / "uploads")
    assert read_reel(factory).acquisition_status == "Manual Upload Required"
    engine.dispose()


def test_concurrent_schedule_protects_same_reel(monkeypatch):
    entered, release = Event(), Event()
    calls = []

    def fake_download(reel_id, **_kwargs):
        calls.append(reel_id)
        entered.set()
        release.wait(timeout=2)

    monkeypatch.setattr(acquisition, "download_reel", fake_download)
    # A local executor makes completion deterministic without network work.
    monkeypatch.setattr(acquisition, "_executor", __import__("concurrent.futures").futures.ThreadPoolExecutor(max_workers=1))
    try:
        assert acquisition.schedule_download("same-id") is True
        assert entered.wait(timeout=2)
        assert acquisition.schedule_download("same-id") is False
        release.set()
        for _ in range(100):
            if not calls or "same-id" not in acquisition._active_jobs:
                break
            Event().wait(0.01)
        assert calls == ["same-id"]
    finally:
        release.set()
        acquisition._executor.shutdown(wait=True)


def test_stuck_download_is_marked_failed_without_restart(tmp_path: Path, monkeypatch):
    engine, factory = session_factory(tmp_path)
    reel_id = add_reel(factory)
    with factory() as session:
        record = session.get(Reel, reel_id)
        record.acquisition_status = "Downloading"
        record.updated_at = (utc_now() - timedelta(hours=2)).replace(tzinfo=None)
        session.commit()
    monkeypatch.setattr(acquisition, "STALE_JOB_SECONDS", 60)
    assert mark_stale_downloads(session_factory=factory) == 1
    record = read_reel(factory)
    assert record.acquisition_status == "Failed"
    assert "stopped making progress" in record.error_message
    assert mark_stale_downloads(session_factory=factory) == 0
    engine.dispose()
