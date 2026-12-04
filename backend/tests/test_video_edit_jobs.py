from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base
from backend.app.models import BrandTemplate, Reel
from backend.app.routes import reels as reel_routes
from backend.app.routes.templates import create_template, delete_template, update_template
from backend.app.schemas import BrandTemplateCreate, BrandTemplatePatch, RenderRequest
from backend.app.services import video_edit_jobs
from backend.app.services.brand_templates import template_defaults


def db_factory(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'editing.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)


def create_default(session):
    values = template_defaults()
    template = BrandTemplate(id="template-default", name="Default", **values, is_default=True)
    session.add(template)
    session.commit()
    return template


def create_renderable(session, uploads: Path, template_id: str, **changes):
    uploads.mkdir(parents=True, exist_ok=True)
    (uploads / "source.mp4").write_bytes(b"source")
    reel = Reel(
        id="edit-test", original_url="https://youtube.com/shorts/edit", platform="YouTube",
        acquisition_status="Completed", video_path="source.mp4", selected_headline="A selected headline",
        selected_template_id=template_id, analysis_status="Analysis Completed", **changes,
    )
    session.add(reel)
    session.commit()
    return reel


def test_template_create_update_and_delete_promotes_a_default(tmp_path: Path):
    engine, factory = db_factory(tmp_path)
    with factory() as session:
        first = create_template(BrandTemplateCreate(name="One", is_default=True), session)
        second = create_template(BrandTemplateCreate(name="Two"), session)
        assert first.is_default is True
        updated = update_template(second.id, BrandTemplatePatch(is_default=True), session)
        assert updated.is_default is True
        assert session.scalar(select(BrandTemplate).where(BrandTemplate.is_default.is_(True))).id == second.id
        delete_template(second.id, session)
        assert session.scalar(select(BrandTemplate).where(BrandTemplate.is_default.is_(True))).id == first.id
    engine.dispose()


def test_render_job_saves_output_and_progress(tmp_path: Path):
    engine, factory = db_factory(tmp_path)
    uploads = tmp_path / "uploads"
    edited = tmp_path / "edited"
    with factory() as session:
        template = create_default(session)
        create_renderable(session, uploads, template.id)

    def fake_render(**kwargs):
        kwargs["output"].parent.mkdir(parents=True, exist_ok=True)
        kwargs["output"].write_bytes(b"rendered video")
        kwargs["progress"](60)
        return kwargs["output"]

    video_edit_jobs.run_render("edit-test", session_factory=factory, upload_dir=uploads, edited_dir=edited, render=fake_render)
    with factory() as session:
        reel = session.get(Reel, "edit-test")
        assert reel.editing_status == "Rendering Completed"
        assert reel.editing_progress == 100
        assert reel.edited_video_size == len(b"rendered video")
        assert (edited / reel.edited_video_path).is_file()
    engine.dispose()


def test_render_job_rejects_missing_headline_and_duplicate_queue(tmp_path: Path, monkeypatch):
    engine, factory = db_factory(tmp_path)
    uploads = tmp_path / "uploads"
    with factory() as session:
        template = create_default(session)
        create_renderable(session, uploads, template.id)
        missing = Reel(id="missing-headline", original_url="https://youtube.com/shorts/missing", platform="YouTube", acquisition_status="Completed", video_path="source.mp4", selected_template_id=template.id)
        session.add(missing)
        session.commit()

    class HeldExecutor:
        def submit(self, callback):
            self.callback = callback
            return None

    monkeypatch.setattr(video_edit_jobs, "_executor", HeldExecutor())
    assert video_edit_jobs.schedule_render("edit-test", session_factory=factory, upload_dir=uploads) is True
    assert video_edit_jobs.schedule_render("edit-test", session_factory=factory, upload_dir=uploads) is False
    video_edit_jobs.run_render("missing-headline", session_factory=factory, upload_dir=uploads, edited_dir=tmp_path / "edited")
    with factory() as session:
        reel = session.get(Reel, "edit-test")
        assert reel.editing_status == "Rendering Queued"
        reel.editing_status = "Rendering Failed"
        assert session.get(Reel, "missing-headline").editing_error == "Select and save a headline before rendering."
        session.commit()
    video_edit_jobs._active.discard("edit-test")
    engine.dispose()


def test_render_endpoint_requires_saved_headline_and_video(tmp_path: Path):
    engine, factory = db_factory(tmp_path)
    with factory() as session:
        template = create_default(session)
        reel = Reel(id="not-ready", original_url="https://youtube.com/shorts/notready", platform="YouTube", acquisition_status="Pending", analysis_status="Not Started")
        session.add(reel)
        session.commit()
        with pytest.raises(HTTPException, match="headline"):
            reel_routes.render_reel(reel.id, RenderRequest(), session)
        reel.selected_headline = "A saved headline"
        session.commit()
        with pytest.raises(HTTPException, match="original video"):
            reel_routes.render_reel(reel.id, RenderRequest(), session)
    engine.dispose()
