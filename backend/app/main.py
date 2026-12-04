import os
import logging
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi import HTTPException
from sqlalchemy import text

_env_file = os.getenv("REELAUTOMATION_ENV_FILE")
load_dotenv(dotenv_path=_env_file if _env_file else None)

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper(), format="%(asctime)s %(levelname)s %(name)s %(message)s")

from .logging_safety import configure_safe_http_logging

configure_safe_http_logging()

from sqlalchemy import inspect

from .database import Base, engine
from . import models  # noqa: F401 - registers mapped models before create_all
from .routes.reels import router as reels_router
from .routes.templates import router as templates_router
from .routes.approval import router as approval_router
from .routes.instagram import router as instagram_router
from .routes.publishing import router as publishing_router
from .routes.storage import router as storage_router
from .services.publishing_jobs import recover_publishing_jobs


def ensure_schema() -> None:
    Base.metadata.create_all(bind=engine)
    if "reels" not in inspect(engine).get_table_names():
        return
    columns = {column["name"] for column in inspect(engine).get_columns("reels")}
    additions = {
        "acquisition_status": "VARCHAR(40) NOT NULL DEFAULT 'Pending'",
        "download_progress": "FLOAT NOT NULL DEFAULT 0",
        "video_path": "TEXT",
        "download_authorized": "BOOLEAN NOT NULL DEFAULT 0",
        "video_size_bytes": "BIGINT",
        "analysis_status": "VARCHAR(32) NOT NULL DEFAULT 'Not Started'",
        "video_summary": "TEXT",
        "main_subject": "TEXT",
        "main_activity": "TEXT",
        "visual_setting": "TEXT",
        "mood": "TEXT",
        "key_observations": "JSON NOT NULL DEFAULT '[]'",
        "uncertainties": "JSON NOT NULL DEFAULT '[]'",
        "headline_options": "JSON NOT NULL DEFAULT '[]'",
        "recommended_headline": "TEXT",
        "selected_headline": "TEXT",
        "highlighted_phrase": "VARCHAR(100)",
        "recommendation_reason": "TEXT",
        "analysis_error": "TEXT",
        "analyzed_at": "DATETIME",
        "editing_status": "VARCHAR(32) NOT NULL DEFAULT 'Ready for Editing'",
        "edited_video_path": "TEXT",
        "edited_video_size": "BIGINT",
        "editing_error": "TEXT",
        "edited_at": "DATETIME",
        "selected_template_id": "VARCHAR(80)",
        "editing_progress": "FLOAT NOT NULL DEFAULT 0",
        "approval_status": "VARCHAR(16) NOT NULL DEFAULT 'pending'",
        "approved_at": "DATETIME",
        "rejected_at": "DATETIME",
        "rejection_reason": "TEXT",
    }
    acquisition_schema_added = "acquisition_status" not in columns
    with engine.begin() as connection:
        for name, definition in additions.items():
            if name not in columns:
                connection.exec_driver_sql(f"ALTER TABLE reels ADD COLUMN {name} {definition}")
        if acquisition_schema_added:
            connection.exec_driver_sql(
                "UPDATE reels SET acquisition_status = 'Manual Upload Required', "
                "status = 'Manual Upload Required', "
                "error_message = 'This submission predates video acquisition. Confirm permission and retry, or upload the video manually.' "
                "WHERE video_path IS NULL"
            )
    if "brand_templates" in inspect(engine).get_table_names():
        template_columns = {column["name"] for column in inspect(engine).get_columns("brand_templates")}
        with engine.begin() as connection:
            if "branding_settings" not in template_columns:
                connection.exec_driver_sql("ALTER TABLE brand_templates ADD COLUMN branding_settings JSON NOT NULL DEFAULT '{}'")
            if "original_header_settings" not in template_columns:
                connection.exec_driver_sql("ALTER TABLE brand_templates ADD COLUMN original_header_settings JSON NOT NULL DEFAULT '{}'")
    if "publishing_jobs" in inspect(engine).get_table_names():
        job_columns = {column["name"] for column in inspect(engine).get_columns("publishing_jobs")}
        if "log_output" not in job_columns or "dry_run" not in job_columns:
            with engine.begin() as connection:
                if "log_output" not in job_columns:
                    connection.exec_driver_sql("ALTER TABLE publishing_jobs ADD COLUMN log_output TEXT")
                if "dry_run" not in job_columns:
                    connection.exec_driver_sql("ALTER TABLE publishing_jobs ADD COLUMN dry_run BOOLEAN NOT NULL DEFAULT 0")

origins = [origin.strip() for origin in os.getenv("FRONTEND_ORIGINS", "http://localhost:3000").split(",") if origin.strip()]


@asynccontextmanager
async def lifespan(_: FastAPI):
    if engine.url.get_backend_name() == "sqlite":
        from pathlib import Path

        database_path = Path(engine.url.database or "")
        if str(database_path) != ":memory:":
            database_path.parent.mkdir(parents=True, exist_ok=True)
    ensure_schema()
    from .services.brand_templates import ensure_default_template
    from .services.video_acquisition import mark_stale_downloads
    from .services.analysis_jobs import mark_stale_analysis, queue_unstarted_analyses
    from .services.video_edit_jobs import mark_stale_renders, queue_unrendered_completed_analysis
    from .services.storage_cleanup import start_cleanup_worker, stop_cleanup_worker

    ensure_default_template()
    mark_stale_downloads()
    mark_stale_analysis()
    mark_stale_renders()
    queue_unstarted_analyses()
    queue_unrendered_completed_analysis()
    recover_publishing_jobs()
    start_cleanup_worker()
    try:
        yield
    finally:
        stop_cleanup_worker()


app = FastAPI(title="ReelAutomation API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)
app.include_router(reels_router, prefix="/api")
app.include_router(templates_router, prefix="/api")
app.include_router(approval_router, prefix="/api")
app.include_router(instagram_router, prefix="/api")
app.include_router(publishing_router, prefix="/api")
app.include_router(storage_router, prefix="/api")


@app.get("/api/health", tags=["health"])
def health() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as error:
        raise HTTPException(status_code=503, detail="Database is unavailable.") from error
    return {"status": "ok"}


@app.get("/api/ai/status", tags=["ai"])
def ai_status() -> dict[str, object]:
    from .services.ai_analysis import ollama_status

    return ollama_status()
