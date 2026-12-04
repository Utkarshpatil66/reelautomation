from datetime import datetime, timedelta, timezone
import math
from typing import Literal
from urllib.parse import urlparse, parse_qs

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Platform = Literal["Instagram", "YouTube"]
PublishingPlatform = Literal["Instagram", "Facebook"]
META_SCHEDULE_MIN_LEAD_MINUTES = 20
META_SCHEDULE_MAX_DAYS = 29


def validate_meta_schedule_window(value: datetime, *, now: datetime | None = None) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Schedule date and time must include a timezone. Enter scheduled times in the app using Asia/Kolkata.")
    scheduled_utc = value.astimezone(timezone.utc)
    current_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if scheduled_utc < current_utc + timedelta(minutes=META_SCHEDULE_MIN_LEAD_MINUTES):
        raise ValueError("Choose a schedule time at least 20 minutes from now (Asia/Kolkata).")
    if scheduled_utc > current_utc + timedelta(days=META_SCHEDULE_MAX_DAYS):
        raise ValueError("Meta scheduling is limited to 29 days from now (Asia/Kolkata).")
    return value
ReelStatus = Literal[
    "Submitted", "Retrieving Video", "AI Analysis", "Headline Generation",
    "Video Editing", "Ready for Approval", "Failed", "Downloading",
    "Ready for AI Analysis", "Manual Upload Required", "Rejected", "Approved",
]
ApprovalStatus = Literal["pending", "approved", "rejected"]
AcquisitionStatus = Literal["Pending", "Downloading", "Completed", "Failed", "Manual Upload Required"]
AnalysisStatus = Literal["Not Started", "Analysis Queued", "Analyzing", "Analysis Completed", "Analysis Failed"]
HeadlineStyle = Literal["curiosity", "informational", "bold", "educational", "emotional"]
EditingStatus = Literal["Ready for Editing", "Rendering Queued", "Rendering", "Rendering Completed", "Rendering Failed"]
TemplatePosition = Literal["top", "upper_center", "center", "lower_center", "bottom", "custom"]
LogoPosition = Literal["top_left", "top_right", "bottom_left", "bottom_right", "custom"]
TextAlignment = Literal["left", "center", "right"]


class HeadlineSettings(BaseModel):
    font_family: str = Field(default="", max_length=80)
    font_asset: str | None = Field(default=None, max_length=120, pattern=r"^[A-Za-z0-9_.-]+$")
    font_size: float = Field(default=4.3, ge=2, le=12, description="Percent of the video width")
    font_weight: Literal["normal", "bold"] = "normal"
    color: str = Field(default="#FFFFFF", pattern=r"^#[0-9A-Fa-f]{6}$")
    highlight_color: str = Field(default="#00D5FF", pattern=r"^#[0-9A-Fa-f]{6}$")
    alignment: TextAlignment = "left"
    position: TemplatePosition = "top"
    x: float = Field(default=0.0769, ge=0, le=1)
    y: float = Field(default=0.652, ge=0, le=1)
    line_spacing: float = Field(default=1.12, ge=0.8, le=2.5)
    letter_spacing: int = Field(default=0, ge=0, le=12)
    outline_enabled: bool = True
    outline_color: str = Field(default="#000000", pattern=r"^#[0-9A-Fa-f]{6}$")
    outline_width: int = Field(default=3, ge=0, le=12)
    shadow_enabled: bool = True
    shadow_color: str = Field(default="#000000", pattern=r"^#[0-9A-Fa-f]{6}$")
    shadow_offset: int = Field(default=3, ge=0, le=20)
    background_enabled: bool = False
    background_color: str = Field(default="#000000", pattern=r"^#[0-9A-Fa-f]{6}$")
    background_opacity: float = Field(default=0.55, ge=0, le=1)
    background_padding: int = Field(default=18, ge=0, le=100)
    margin_left_percent: float = Field(default=7.7, ge=0, le=25)
    margin_right_percent: float = Field(default=7.7, ge=0, le=25)


class BrandingSettings(BaseModel):
    page_name: str = Field(default="Airoboticworld", min_length=1, max_length=80)
    username: str = Field(default="@airoboticworld", min_length=1, max_length=80)
    logo_asset_filename: str | None = Field(default=None, max_length=120, pattern=r"^[A-Za-z0-9_.-]+$")
    verified_badge_enabled: bool = True
    verified_badge_filename: str | None = Field(default=None, max_length=120, pattern=r"^[A-Za-z0-9_.-]+$")
    logo_size_percent: float = Field(default=16.67, ge=5, le=35, description="Percent of the configured header height")
    logo_opacity: float = Field(default=1, ge=0, le=1)
    horizontal_margin_percent: float = Field(default=7.7, ge=2, le=25)
    vertical_position_percent: float = Field(default=35.6, ge=0, le=70, description="Percent of header height")
    name_font_size_percent: float = Field(default=5.45, ge=2, le=10, description="Percent of header height")
    username_font_size_percent: float = Field(default=4.1, ge=1.5, le=8, description="Percent of header height")
    badge_size_percent: float = Field(default=5.45, ge=2, le=10, description="Percent of header height")
    badge_x_percent: float = Field(default=43.8, ge=5, le=90, description="Horizontal offset for the supplied page-name lockup")
    page_name_color: str = Field(default="#FFFFFF", pattern=r"^#[0-9A-Fa-f]{6}$")
    username_color: str = Field(default="#AEB4BE", pattern=r"^#[0-9A-Fa-f]{6}$")


class OriginalHeaderSettings(BaseModel):
    unit: Literal["percentage", "pixels"] = "percentage"
    height_pixels: int = Field(default=660, ge=1, le=10000)
    height_percent: float = Field(default=34.375, ge=5, le=75)


class LogoSettings(BaseModel):
    asset_filename: str | None = Field(default=None, max_length=120, pattern=r"^[A-Za-z0-9_.-]+$")
    size_percent: float = Field(default=14, ge=3, le=35)
    opacity: float = Field(default=0.9, ge=0, le=1)
    position: LogoPosition = "top_right"
    x: float = Field(default=0.9, ge=0, le=1)
    y: float = Field(default=0.08, ge=0, le=1)


class UsernameSettings(BaseModel):
    text: str = Field(default="", max_length=80)
    font_family: str = Field(default="", max_length=80)
    font_asset: str | None = Field(default=None, max_length=120, pattern=r"^[A-Za-z0-9_.-]+$")
    font_size: float = Field(default=2.8, ge=1, le=8, description="Percent of the video width")
    color: str = Field(default="#FFFFFF", pattern=r"^#[0-9A-Fa-f]{6}$")
    position: TemplatePosition = "bottom"
    alignment: TextAlignment = "center"
    x: float = Field(default=0.5, ge=0, le=1)
    y: float = Field(default=0.94, ge=0, le=1)
    background_enabled: bool = True
    background_color: str = Field(default="#000000", pattern=r"^#[0-9A-Fa-f]{6}$")
    background_opacity: float = Field(default=0.45, ge=0, le=1)
    include_logo_icon: bool = False


class VideoSettings(BaseModel):
    codec: Literal["libx264"] = "libx264"
    output_format: Literal["mp4"] = "mp4"
    quality: Literal["high", "balanced", "small"] = "high"
    preserve_aspect_ratio: bool = True


class TemplateSettings(BaseModel):
    branding_settings: BrandingSettings = Field(default_factory=BrandingSettings)
    original_header_settings: OriginalHeaderSettings = Field(default_factory=OriginalHeaderSettings)
    headline_settings: HeadlineSettings = Field(default_factory=HeadlineSettings)
    logo_settings: LogoSettings = Field(default_factory=LogoSettings)
    username_settings: UsernameSettings = Field(default_factory=UsernameSettings)
    video_settings: VideoSettings = Field(default_factory=VideoSettings)


class BrandTemplateCreate(TemplateSettings):
    name: str = Field(default="My Brand", min_length=1, max_length=120)
    is_default: bool = False


class BrandTemplatePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    branding_settings: BrandingSettings | None = None
    original_header_settings: OriginalHeaderSettings | None = None
    headline_settings: HeadlineSettings | None = None
    logo_settings: LogoSettings | None = None
    username_settings: UsernameSettings | None = None
    video_settings: VideoSettings | None = None
    is_default: bool | None = None

    @model_validator(mode="after")
    def require_change(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one template field to update.")
        return self


class RenderRequest(BaseModel):
    template_id: str | None = Field(default=None, max_length=80)


class RejectionRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class RejectionReasonUpdate(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class PublishingJobCreate(BaseModel):
    reel_id: str = Field(min_length=1, max_length=80)
    scheduled_at: datetime
    caption: str = Field(min_length=1, max_length=2200)
    platforms: list[PublishingPlatform] = Field(min_length=1, max_length=2)
    dry_run: bool = False

    @field_validator("scheduled_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        return validate_meta_schedule_window(value)

    @field_validator("caption")
    @classmethod
    def trim_caption(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("caption cannot be empty.")
        return value

    @field_validator("platforms")
    @classmethod
    def unique_platforms(cls, value: list[PublishingPlatform]) -> list[PublishingPlatform]:
        if len(set(value)) != len(value):
            raise ValueError("platforms must not contain duplicates.")
        return value


class PublishingJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    reel_id: str
    scheduled_at: datetime
    caption: str
    platforms: list[PublishingPlatform]
    status: Literal["queued", "running", "scheduled", "needs_verification", "dry_run_completed", "failed", "cancelled"]
    dry_run: bool
    attempts: int
    errors: list[dict]
    last_error: str | None
    log_output: str | None
    created_at: datetime
    updated_at: datetime

    @field_validator("scheduled_at", "created_at", "updated_at", mode="before")
    @classmethod
    def mark_naive_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class PreviewRequest(TemplateSettings):
    template_id: str | None = Field(default=None, max_length=80)
    headline: str | None = Field(default=None, max_length=300)
    highlighted_phrase: str | None = Field(default=None, max_length=100)


class HeadlineOption(BaseModel):
    text: str = Field(min_length=3, max_length=180)
    style: HeadlineStyle
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("text", "reason")
    @classmethod
    def trim_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Headline text and explanation cannot be empty.")
        return value


class VideoAnalysisResult(BaseModel):
    video_summary: str = Field(min_length=1, max_length=3000)
    main_subject: str = Field(min_length=1, max_length=1000)
    main_activity: str = Field(min_length=1, max_length=1000)
    visual_setting: str = Field(min_length=1, max_length=1000)
    mood: str = Field(min_length=1, max_length=500)
    key_observations: list[str] = Field(min_length=1, max_length=20)
    uncertainties: list[str] = Field(default_factory=list, max_length=20)
    headline_options: list[HeadlineOption] = Field(min_length=2, max_length=2)
    recommended_headline: str = Field(min_length=3, max_length=180)
    recommendation_reason: str = Field(min_length=3, max_length=500)

    @model_validator(mode="after")
    def validate_headlines(self):
        expected = {"curiosity", "informational"}
        styles = {option.style for option in self.headline_options}
        texts = [option.text.strip().casefold() for option in self.headline_options]
        if styles != expected or len(set(texts)) != 2:
            raise ValueError("Return exactly two distinct headlines: one curiosity and one informational.")
        if self.recommended_headline not in {option.text for option in self.headline_options}:
            raise ValueError("The recommended headline must match one of the options.")
        return self


class HeadlineUpdate(BaseModel):
    selected_headline: str = Field(min_length=1, max_length=300)
    highlighted_phrase: str | None = Field(default=None, max_length=100)
    template_id: str | None = Field(default=None, max_length=80)

    @field_validator("selected_headline")
    @classmethod
    def trim_headline(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Headline cannot be empty.")
        return value

    @field_validator("highlighted_phrase")
    @classmethod
    def trim_highlighted_phrase(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = " ".join(value.split())
        if len(value.split()) > 4:
            raise ValueError("Highlight up to four words.")
        return value or None

    @model_validator(mode="after")
    def highlight_must_be_in_headline(self):
        if self.highlighted_phrase and self.highlighted_phrase.casefold() not in self.selected_headline.casefold():
            raise ValueError("The highlighted phrase must appear in the selected headline.")
        return self


def detect_platform(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Enter a valid http or https video URL.")
    host = parsed.hostname.lower().removeprefix("www.")
    if host in {"instagram.com", "m.instagram.com"}:
        if any(parsed.path.lower().startswith(f"/{prefix}/") for prefix in ("reel", "reels", "p", "tv")):
            return "Instagram"
        raise ValueError("Use an Instagram Reel URL, such as instagram.com/reel/…")
    if host == "youtu.be" and parsed.path.strip("/"):
        return "YouTube"
    if host in {"youtube.com", "m.youtube.com"}:
        if parsed.path.startswith(("/shorts/", "/live/")) or (parsed.path == "/watch" and parse_qs(parsed.query).get("v")):
            return "YouTube"
        raise ValueError("Use a YouTube video or Shorts URL.")
    raise ValueError("Only Instagram Reel and YouTube video URLs are supported.")


class ReelCreate(BaseModel):
    id: str | None = Field(default=None, min_length=1, max_length=80)
    original_url: str = Field(min_length=1, max_length=2048)
    platform: Platform
    title: str | None = Field(default=None, max_length=500)
    status: ReelStatus = "Submitted"
    created_at: datetime | None = None
    permission_confirmed: bool = False

    @field_validator("original_url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        value = value.strip()
        detect_platform(value)
        return value

    @model_validator(mode="after")
    def platform_matches_url(self):
        if detect_platform(self.original_url) != self.platform:
            raise ValueError("Platform does not match the submitted URL.")
        return self


class ReelUpdate(BaseModel):
    status: ReelStatus | None = None
    title: str | None = Field(default=None, max_length=500)
    error_message: str | None = Field(default=None, max_length=4000)

    @field_validator("status")
    @classmethod
    def status_cannot_be_null(cls, value: ReelStatus | None) -> ReelStatus | None:
        if value is None:
            raise ValueError("Status cannot be null.")
        return value

    @model_validator(mode="after")
    def require_change(self):
        if not self.model_fields_set:
            raise ValueError("At least one permitted field must be provided.")
        return self


class ReelRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    original_url: str
    platform: Platform
    title: str | None
    status: ReelStatus
    acquisition_status: AcquisitionStatus
    download_progress: float | None = Field(validation_alias="public_download_progress")
    video_size_bytes: int | None
    analysis_status: AnalysisStatus
    video_summary: str | None
    main_subject: str | None
    main_activity: str | None
    visual_setting: str | None
    mood: str | None
    key_observations: list[str]
    uncertainties: list[str]
    headline_options: list[HeadlineOption]
    recommended_headline: str | None
    selected_headline: str | None
    highlighted_phrase: str | None
    recommendation_reason: str | None
    analysis_error: str | None
    analyzed_at: datetime | None
    editing_status: EditingStatus
    edited_video_size: int | None
    editing_progress: float
    approval_status: ApprovalStatus
    approved_at: datetime | None
    rejected_at: datetime | None
    rejection_reason: str | None
    editing_error: str | None
    edited_at: datetime | None
    selected_template_id: str | None
    edited_video_url: str | None = None
    download_authorized: bool
    video_url: str | None = None
    error_message: str | None
    created_at: datetime
    updated_at: datetime

    @field_validator("analyzed_at", "approved_at", "rejected_at", "edited_at", "created_at", "updated_at", mode="before")
    @classmethod
    def mark_naive_timestamps_utc(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    @field_validator("download_progress", mode="before")
    @classmethod
    def normalize_progress(cls, value: object) -> float | None:
        if value is None:
            return None
        try:
            progress = float(value)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(progress) or progress < 0:
            return None
        return min(progress, 100.0)

    @field_validator("editing_progress", mode="before")
    @classmethod
    def normalize_editing_progress(cls, value: object) -> float:
        try:
            progress = float(value)
        except (TypeError, ValueError):
            return 0.0
        if not math.isfinite(progress):
            return 0.0
        return min(max(progress, 0.0), 100.0)


class BrandTemplateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    branding_settings: BrandingSettings
    original_header_settings: OriginalHeaderSettings
    headline_settings: HeadlineSettings
    logo_settings: LogoSettings
    username_settings: UsernameSettings
    video_settings: VideoSettings
    is_default: bool
    created_at: datetime
    updated_at: datetime


class PermissionConfirmation(BaseModel):
    permission_confirmed: bool
