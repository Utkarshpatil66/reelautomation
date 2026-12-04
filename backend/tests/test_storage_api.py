from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.main import app
from backend.app.routes import storage as storage_routes


def test_storage_settings_and_cleanup_endpoints(tmp_path, monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db():
        with sessions() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(storage_routes, "cleanup_storage", lambda **_kwargs: {
        "deleted": {"original_videos": 0, "edited_videos": 0, "temporary_directories": 0},
        "freed_bytes": {"original_videos": 0, "edited_videos": 0, "temporary_directories": 0},
        "skipped": {"active_or_uncertain_jobs": 0, "processing_reels": 0, "unsafe_or_missing_paths": 0},
        "disabled": False,
    })
    try:
        client = TestClient(app)
        initial = client.get("/api/storage")
        assert initial.status_code == 200
        assert initial.json()["auto_cleanup"] is True
        assert "original_videos" in initial.json()["usage"]
        assert "total" in initial.json()["usage"]

        paused = client.patch("/api/storage/settings", json={"auto_cleanup": False})
        assert paused.status_code == 200 and paused.json()["auto_cleanup"] is False
        enabled = client.patch("/api/storage/settings", json={"auto_cleanup": True})
        assert enabled.status_code == 200 and enabled.json()["auto_cleanup"] is True

        cleaned = client.post("/api/storage/cleanup", json={})
        assert cleaned.status_code == 200
        assert cleaned.json()["deleted"]["original_videos"] == 0
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()
