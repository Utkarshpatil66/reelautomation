from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi import HTTPException

from backend.app.database import Base
from backend.app.models import BrandTemplate, Reel
from backend.app.routes import reels as reel_routes
from backend.app.routes.reels import save_headline
from backend.app.schemas import HeadlineOption, HeadlineUpdate, VideoAnalysisResult
from backend.app.services import analysis_jobs
from backend.app.services.ai_analysis import AIAnalysisError


def db_factory(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'analysis.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)


def add_download(factory, uploads: Path):
    uploads.mkdir(parents=True, exist_ok=True)
    (uploads / "clip.mp4").write_bytes(b"video")
    with factory() as session:
        session.add(Reel(id="analysis-test", original_url="https://youtube.com/shorts/abc", platform="YouTube", status="Ready for AI Analysis", acquisition_status="Completed", video_path="clip.mp4", analysis_status="Not Started"))
        session.commit()


def fake_result() -> VideoAnalysisResult:
    return VideoAnalysisResult.model_validate({
        "video_summary": "Hands fold dough on a floured counter.",
        "main_subject": "Dough",
        "main_activity": "Folding dough",
        "visual_setting": "A kitchen counter",
        "mood": "Calm",
        "key_observations": ["Flour is visible"],
        "uncertainties": [],
        "headline_options": [
            {"text": "Why the baker folds this dough twice", "style": "curiosity", "reason": "Points to the repeated fold."},
            {"text": "A quick look at shaping sourdough", "style": "informational", "reason": "Describes the visible process."},
        ],
        "recommended_headline": "Why the baker folds this dough twice",
        "recommendation_reason": "It refers to the repeated fold shown in the frames.",
    })


def test_analysis_job_saves_structured_result(tmp_path: Path):
    engine, factory = db_factory(tmp_path)
    uploads = tmp_path / "uploads"
    add_download(factory, uploads)
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(b"frame")

    @contextmanager
    def extractor(_path):
        yield [frame]

    analysis_jobs.run_analysis("analysis-test", session_factory=factory, upload_dir=uploads, frame_extractor=extractor, analyzer=lambda _frames: fake_result())
    with factory() as session:
        reel = session.get(Reel, "analysis-test")
        assert reel.analysis_status == "Analysis Completed"
        assert len(reel.headline_options) == 2
        assert reel.selected_headline is None
        assert reel.analyzed_at is not None
    engine.dispose()


def test_missing_video_and_model_failure_are_retryable(tmp_path: Path):
    engine, factory = db_factory(tmp_path)
    uploads = tmp_path / "uploads"
    add_download(factory, uploads)
    (uploads / "clip.mp4").unlink()
    analysis_jobs.run_analysis("analysis-test", session_factory=factory, upload_dir=uploads)
    with factory() as session:
        reel = session.get(Reel, "analysis-test")
        assert reel.analysis_status == "Analysis Failed"
        assert "video file is missing" in reel.analysis_error
        reel.video_path = "clip.mp4"
        (uploads / "clip.mp4").write_bytes(b"video")
        session.commit()

    @contextmanager
    def extractor(_path):
        yield [Path("frame.jpg")]

    analysis_jobs.run_analysis("analysis-test", session_factory=factory, upload_dir=uploads, frame_extractor=extractor, analyzer=lambda _frames: (_ for _ in ()).throw(AIAnalysisError("Ollama unavailable")))
    with factory() as session:
        reel = session.get(Reel, "analysis-test")
        assert reel.analysis_status == "Analysis Failed"
        assert reel.analysis_error == "Ollama unavailable"
    engine.dispose()


def test_analysis_failure_preserves_recovered_headlines_for_manual_use(tmp_path: Path):
    engine, factory = db_factory(tmp_path)
    uploads = tmp_path / "uploads"
    add_download(factory, uploads)
    recovered = [{"text": "Why SpaceX keeps landing its rockets", "style": "curiosity", "reason": "Recovered suggestion."}]

    @contextmanager
    def extractor(_path):
        yield [Path("frame.jpg")]

    analysis_jobs.run_analysis(
        "analysis-test",
        session_factory=factory,
        upload_dir=uploads,
        frame_extractor=extractor,
        analyzer=lambda _frames: (_ for _ in ()).throw(AIAnalysisError("Headline validation failed", headline_options=[HeadlineOption.model_validate(recovered[0])])),
    )
    with factory() as session:
        reel = session.get(Reel, "analysis-test")
        assert reel.analysis_status == "Analysis Failed"
        assert reel.headline_options[0]["text"] == recovered[0]["text"]
        assert reel.recommended_headline == recovered[0]["text"]
    engine.dispose()


def test_duplicate_analysis_is_blocked_and_failed_job_can_retry(tmp_path: Path, monkeypatch):
    engine, factory = db_factory(tmp_path)
    uploads = tmp_path / "uploads"
    add_download(factory, uploads)
    queued = []

    class HeldExecutor:
        def submit(self, function):
            queued.append(function)

    monkeypatch.setattr(analysis_jobs, "_executor", HeldExecutor())
    monkeypatch.setattr(analysis_jobs, "run_analysis", lambda *_args, **_kwargs: None)
    assert analysis_jobs.schedule_analysis("analysis-test", session_factory=factory, upload_dir=uploads) is True
    assert analysis_jobs.schedule_analysis("analysis-test", session_factory=factory, upload_dir=uploads) is False
    queued.pop()()
    with factory() as session:
        reel = session.get(Reel, "analysis-test")
        reel.analysis_status = "Analysis Failed"
        session.commit()
    assert analysis_jobs.schedule_analysis("analysis-test", session_factory=factory, upload_dir=uploads) is True
    queued.pop()()
    engine.dispose()


def test_headline_selection_and_edit_are_saved(tmp_path: Path):
    engine, factory = db_factory(tmp_path)
    with factory() as session:
        reel = Reel(id="analysis-test", original_url="https://youtube.com/shorts/abc", platform="YouTube", acquisition_status="Completed", video_path="clip.mp4", analysis_status="Analysis Completed")
        session.add(reel)
        session.commit()
        save_headline("analysis-test", HeadlineUpdate(selected_headline="An edited headline about folding dough"), session)
        session.expire_all()
        saved = session.get(Reel, "analysis-test")
        assert saved.selected_headline == "An edited headline about folding dough"
    engine.dispose()


def test_manual_headline_can_be_saved_after_analysis_failure(tmp_path: Path, monkeypatch):
    engine, factory = db_factory(tmp_path)
    with factory() as session:
        session.add(BrandTemplate(id="default-template", name="Default", is_default=True))
        session.add(Reel(id="analysis-test", original_url="https://youtube.com/shorts/abc", platform="YouTube", acquisition_status="Completed", video_path="clip.mp4", analysis_status="Analysis Failed"))
        session.commit()
        queued = []
        monkeypatch.setattr(reel_routes, "schedule_render", lambda reel_id, template_id=None: queued.append((reel_id, template_id)) or True)
        saved = save_headline("analysis-test", HeadlineUpdate(selected_headline="Why this rocket lands itself", template_id="default-template"), session)
        assert saved.selected_headline == "Why this rocket lands itself"
        assert queued == [("analysis-test", "default-template")]
    engine.dispose()


def test_analysis_api_rejects_missing_video_and_duplicate_jobs(tmp_path: Path, monkeypatch):
    engine, factory = db_factory(tmp_path)
    with factory() as session:
        session.add(Reel(id="analysis-test", original_url="https://youtube.com/shorts/abc", platform="YouTube", acquisition_status="Pending", analysis_status="Not Started"))
        session.commit()
        try:
            reel_routes.analyze_reel("analysis-test", session)
            raise AssertionError("analysis request without video must be rejected")
        except HTTPException as exc:
            assert exc.status_code == 409
        reel = session.get(Reel, "analysis-test")
        reel.acquisition_status = "Completed"
        reel.video_path = "missing.mp4"
        session.commit()
        try:
            reel_routes.analyze_reel("analysis-test", session)
            raise AssertionError("analysis request with missing file must be rejected")
        except HTTPException as exc:
            assert exc.status_code == 409

    uploads = tmp_path / "uploads"
    uploads.mkdir()
    (uploads / "clip.mp4").write_bytes(b"video")
    scheduled = []
    monkeypatch.setattr(reel_routes, "UPLOAD_DIR", uploads)
    monkeypatch.setattr(reel_routes, "schedule_analysis", lambda reel_id, force=False: scheduled.append((reel_id, force)) or True)
    with factory() as session:
        record = session.get(Reel, "analysis-test")
        record.video_path = "clip.mp4"
        session.commit()
        record = reel_routes.reanalyze_reel("analysis-test", session)
        assert record.analysis_status == "Not Started"
        assert scheduled == [("analysis-test", True)]
        record.analysis_status = "Analysis Queued"
        session.commit()
        try:
            reel_routes.analyze_reel("analysis-test", session)
            raise AssertionError("duplicate analysis request must be rejected")
        except HTTPException as exc:
            assert exc.status_code == 409
    engine.dispose()
