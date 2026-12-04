from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Reel(Base):
    __tablename__ = "reels"
    __table_args__ = (UniqueConstraint("original_url", name="uq_reels_original_url"),)

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    original_url: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Submitted", index=True)
    acquisition_status: Mapped[str] = mapped_column(String(40), nullable=False, default="Pending", index=True)
    download_progress: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    video_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    video_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    analysis_status: Mapped[str] = mapped_column(String(32), nullable=False, default="Not Started", index=True)
    video_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    main_subject: Mapped[str | None] = mapped_column(Text, nullable=True)
    main_activity: Mapped[str | None] = mapped_column(Text, nullable=True)
    visual_setting: Mapped[str | None] = mapped_column(Text, nullable=True)
    mood: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_observations: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    uncertainties: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    headline_options: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    recommended_headline: Mapped[str | None] = mapped_column(Text, nullable=True)
    selected_headline: Mapped[str | None] = mapped_column(Text, nullable=True)
    highlighted_phrase: Mapped[str | None] = mapped_column(String(100), nullable=True)
    recommendation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    analysis_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    editing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="Ready for Editing", index=True)
    edited_video_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    edited_video_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    editing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    selected_template_id: Mapped[str | None] = mapped_column(String(80), ForeignKey("brand_templates.id"), nullable=True)
    editing_progress: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    approval_status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", index=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    download_authorized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    @property
    def video_url(self) -> str | None:
        return f"/api/reels/{self.id}/video" if self.video_path else None

    @property
    def public_download_progress(self) -> float | None:
        return self.download_progress if self.download_progress >= 0 else None

    @property
    def edited_video_url(self) -> str | None:
        return f"/api/reels/{self.id}/edited-video" if self.edited_video_path else None


class PublishingJob(Base):
    __tablename__ = "publishing_jobs"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    reel_id: Mapped[str] = mapped_column(ForeignKey("reels.id", ondelete="CASCADE"), nullable=False, index=True)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    caption: Mapped[str] = mapped_column(Text, nullable=False)
    platforms: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued", index=True)
    dry_run: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    errors: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    log_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class StorageSettings(Base):
    __tablename__ = "storage_settings"

    id: Mapped[str] = mapped_column(String(16), primary_key=True, default="default")
    auto_cleanup: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_cleanup_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class BrandTemplate(Base):
    __tablename__ = "brand_templates"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    branding_settings: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    original_header_settings: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    headline_settings: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    logo_settings: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    username_settings: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    video_settings: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class InstagramOAuthState(Base):
    __tablename__ = "instagram_oauth_states"

    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class InstagramCredential(Base):
    __tablename__ = "instagram_credentials"

    id: Mapped[str] = mapped_column(String(16), primary_key=True, default="default")
    encrypted_access_token: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    instagram_account_id: Mapped[str] = mapped_column(String(80), nullable=False)
    username: Mapped[str] = mapped_column(String(120), nullable=False)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    needs_reconnect: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
