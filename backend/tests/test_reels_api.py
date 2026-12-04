from collections.abc import Generator
import asyncio

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.main import app
from backend.app.routes import reels as reels_routes
from backend.app import main as main_module
from backend.app.services import video_acquisition


class LocalASGITestClient:
    """Sync test helper over httpx ASGITransport; no server or network required."""
    def request(self, method: str, url: str, **kwargs):
        async def send():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
                return await client.request(method, url, **kwargs)
        return asyncio.run(send())

    def get(self, url: str, **kwargs): return self.request("GET", url, **kwargs)
    def post(self, url: str, **kwargs): return self.request("POST", url, **kwargs)
    def patch(self, url: str, **kwargs): return self.request("PATCH", url, **kwargs)
    def delete(self, url: str, **kwargs): return self.request("DELETE", url, **kwargs)


@pytest.fixture()
def client(tmp_path) -> Generator[LocalASGITestClient, None, None]:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    original_engine = main_module.engine
    original_session_local = video_acquisition.SessionLocal
    main_module.engine = test_engine
    TestSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db() -> Generator[Session, None, None]:
        session = TestSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    video_acquisition.SessionLocal = TestSession
    original_schedule = reels_routes.schedule_download
    original_upload_dir = reels_routes.UPLOAD_DIR
    reels_routes.schedule_download = lambda reel_id: True
    reels_routes.UPLOAD_DIR = tmp_path / "uploads"
    test_client = LocalASGITestClient()
    yield test_client
    reels_routes.schedule_download = original_schedule
    reels_routes.UPLOAD_DIR = original_upload_dir
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()
    main_module.engine = original_engine
    video_acquisition.SessionLocal = original_session_local


def sample_reel() -> dict[str, str]:
    return {"original_url": "https://www.instagram.com/reel/test123/", "platform": "Instagram", "title": "Test reel"}


def test_health(client: LocalASGITestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_caption_draft_endpoint_returns_editable_caption(client: LocalASGITestClient, monkeypatch) -> None:
    created = client.post("/api/reels", json=sample_reel())
    assert created.status_code == 201
    reel_id = created.json()["id"]
    monkeypatch.setattr(reels_routes, "generate_caption_draft", lambda _reel: {
        "caption": "Headline\n\nFollow @airoboticworld for more.",
        "source": "headline_fallback",
    })

    response = client.get(f"/api/reels/{reel_id}/caption")

    assert response.status_code == 200
    assert response.json() == {
        "caption": "Headline\n\nFollow @airoboticworld for more.",
        "source": "headline_fallback",
    }


def test_create_list_get_update_delete_reel(client: LocalASGITestClient) -> None:
    created = client.post("/api/reels", json=sample_reel())
    assert created.status_code == 201
    record = created.json()
    assert record["id"]
    assert record["status"] == "Submitted"
    assert record["platform"] == "Instagram"
    assert record["created_at"].endswith("Z")

    listed = client.get("/api/reels")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [record["id"]]

    fetched = client.get(f"/api/reels/{record['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["original_url"] == sample_reel()["original_url"]

    updated = client.patch(f"/api/reels/{record['id']}", json={"status": "AI Analysis", "title": "Updated title"})
    assert updated.status_code == 200
    assert updated.json()["status"] == "AI Analysis"
    assert updated.json()["title"] == "Updated title"

    deleted = client.delete(f"/api/reels/{record['id']}")
    assert deleted.status_code == 204
    assert client.get(f"/api/reels/{record['id']}").status_code == 404


@pytest.mark.parametrize("url", ["not-a-url", "https://example.com/reel/abc", "https://instagram.com/user/profile/"])
def test_reject_invalid_urls(client: LocalASGITestClient, url: str) -> None:
    payload = {"original_url": url, "platform": "Instagram"}
    assert client.post("/api/reels", json=payload).status_code == 422


def test_reject_platform_mismatch_and_duplicates(client: LocalASGITestClient) -> None:
    mismatch = {"original_url": "https://youtube.com/shorts/abc", "platform": "Instagram"}
    assert client.post("/api/reels", json=mismatch).status_code == 422
    payload = sample_reel()
    assert client.post("/api/reels", json=payload).status_code == 201
    duplicate = client.post("/api/reels", json=payload)
    assert duplicate.status_code == 201
    assert duplicate.json()["id"] == client.get("/api/reels").json()[0]["id"]


def test_youtube_short_and_cors_allowlist(client: LocalASGITestClient) -> None:
    response = client.post("/api/reels", json={"original_url": "https://youtube.com/shorts/abc123", "platform": "YouTube"}, headers={"Origin": "http://localhost:3000"})
    assert response.status_code == 201
    assert response.json()["platform"] == "YouTube"
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"

    blocked = client.get("/api/health", headers={"Origin": "https://example.com"})
    assert "access-control-allow-origin" not in blocked.headers


def test_missing_update_and_delete_return_404(client: LocalASGITestClient) -> None:
    assert client.patch("/api/reels/missing", json={"status": "Failed"}).status_code == 404
    assert client.delete("/api/reels/missing").status_code == 404




def test_create_requires_permission_or_sets_manual_fallback(client: LocalASGITestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    scheduled: list[str] = []
    monkeypatch.setattr(reels_routes, "schedule_download", lambda reel_id: scheduled.append(reel_id) or True)
    manual = client.post("/api/reels", json=sample_reel()).json()
    assert manual["acquisition_status"] == "Manual Upload Required"
    assert scheduled == []

    authorized = client.post("/api/reels", json={**sample_reel(), "original_url": "https://www.instagram.com/reel/authorized/", "permission_confirmed": True})
    assert authorized.status_code == 201
    assert authorized.json()["acquisition_status"] == "Pending"
    assert scheduled == [authorized.json()["id"]]


def test_duplicate_url_returns_existing_without_second_job(client: LocalASGITestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    scheduled: list[str] = []
    monkeypatch.setattr(reels_routes, "schedule_download", lambda reel_id: scheduled.append(reel_id) or True)
    payload = {**sample_reel(), "permission_confirmed": True}
    first = client.post("/api/reels", json=payload)
    second = client.post("/api/reels", json=payload)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    assert scheduled == [first.json()["id"]]


def test_manual_video_upload_and_preview(client: LocalASGITestClient) -> None:
    reel = client.post("/api/reels", json=sample_reel()).json()
    upload = client.post(f"/api/reels/{reel['id']}/upload", files={"file": ("clip.mp4", b"fake-video", "video/mp4")}, data={"permission_confirmed": "true"})
    assert upload.status_code == 200
    assert upload.json()["acquisition_status"] == "Completed"
    assert upload.json()["status"] == "Ready for AI Analysis"
    preview = client.get(f"/api/reels/{reel['id']}/video")
    assert preview.status_code == 200
    assert preview.content == b"fake-video"
