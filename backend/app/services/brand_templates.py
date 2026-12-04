from pathlib import Path
import re
import shutil
from functools import lru_cache
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..database import DATA_DIR, SessionLocal
from ..models import BrandTemplate, utc_now
from ..schemas import (
    BrandingSettings,
    HeadlineSettings,
    LogoSettings,
    OriginalHeaderSettings,
    UsernameSettings,
    VideoSettings,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]
BRANDING_DIR = DATA_DIR / "branding"
DEFAULT_BRAND_ASSETS = BRANDING_DIR / "default-assets"


def template_defaults() -> dict[str, dict]:
    fonts = available_fonts()
    default_font = next((entry["family"] for entry in fonts if entry["family"].casefold() == "arial"), fonts[0]["family"] if fonts else "")
    return {
        "branding_settings": BrandingSettings().model_dump(),
        "original_header_settings": OriginalHeaderSettings().model_dump(),
        "headline_settings": HeadlineSettings(font_family=default_font).model_dump(),
        "logo_settings": LogoSettings(opacity=0).model_dump(),
        "username_settings": UsernameSettings(font_family=default_font).model_dump(),
        "video_settings": VideoSettings().model_dump(),
    }


def ensure_default_template(*, session_factory: sessionmaker = SessionLocal) -> BrandTemplate:
    with session_factory() as session:
        template = session.scalar(select(BrandTemplate).where(BrandTemplate.is_default.is_(True)))
        if template is not None:
            defaults = template_defaults()
            if not template.branding_settings or not template.original_header_settings:
                template.branding_settings = {**defaults["branding_settings"], **(template.branding_settings or {})}
                template.original_header_settings = {**defaults["original_header_settings"], **(template.original_header_settings or {})}
            # Existing Brick 7 templates predate the approved Airoboticworld layout.
            # Migrate those old defaults once while leaving any subsequently edited template intact.
            if "highlight_color" not in (template.headline_settings or {}):
                template.headline_settings = defaults["headline_settings"]
            branding = dict(template.branding_settings or {})
            if not branding.get("logo_asset_filename") and (DEFAULT_BRAND_ASSETS / "brand-logo.png").is_file():
                target_dir = asset_directory(template.id)
                logo_name = "brand-logo.png"
                badge_name = "verified-badge.png"
                shutil.copy2(DEFAULT_BRAND_ASSETS / logo_name, target_dir / logo_name)
                if (DEFAULT_BRAND_ASSETS / badge_name).is_file():
                    shutil.copy2(DEFAULT_BRAND_ASSETS / badge_name, target_dir / badge_name)
                    branding["verified_badge_filename"] = badge_name
                branding["logo_asset_filename"] = logo_name
                branding["verified_badge_enabled"] = True
                template.branding_settings = branding
                template.logo_settings = {**(template.logo_settings or {}), "asset_filename": logo_name, "opacity": 0}
            template.name = "Airoboticworld — Reference Format" if template.name == "Default Brand Template" else template.name
            session.commit()
            BRANDING_DIR.joinpath(template.id).mkdir(parents=True, exist_ok=True)
            session.refresh(template)
            return template
        template = session.scalar(select(BrandTemplate).order_by(BrandTemplate.created_at.asc()))
        if template is None:
            template = BrandTemplate(
                id=f"template-{uuid4().hex}",
                name="Default Brand Template",
                **template_defaults(),
                is_default=True,
                created_at=utc_now().replace(tzinfo=None),
                updated_at=utc_now().replace(tzinfo=None),
            )
            session.add(template)
        else:
            template.is_default = True
            if not template.branding_settings or not template.original_header_settings:
                defaults = template_defaults()
                if not template.branding_settings:
                    template.branding_settings = defaults["branding_settings"]
                if not template.original_header_settings:
                    template.original_header_settings = defaults["original_header_settings"]
            template.updated_at = utc_now().replace(tzinfo=None)
        session.commit()
        session.refresh(template)
        target_dir = asset_directory(template.id)
        if (DEFAULT_BRAND_ASSETS / "brand-logo.png").is_file():
            shutil.copy2(DEFAULT_BRAND_ASSETS / "brand-logo.png", target_dir / "brand-logo.png")
            branding = dict(template.branding_settings or {})
            branding["logo_asset_filename"] = "brand-logo.png"
            if (DEFAULT_BRAND_ASSETS / "verified-badge.png").is_file():
                shutil.copy2(DEFAULT_BRAND_ASSETS / "verified-badge.png", target_dir / "verified-badge.png")
                branding["verified_badge_filename"] = "verified-badge.png"
            branding["verified_badge_enabled"] = True
            template.branding_settings = branding
            template.logo_settings = {**(template.logo_settings or {}), "asset_filename": "brand-logo.png", "opacity": 0}
            template.name = "Airoboticworld — Reference Format"
            session.commit()
            session.refresh(template)
        return template


def make_default(session: Session, template: BrandTemplate) -> None:
    for current in session.scalars(select(BrandTemplate).where(BrandTemplate.is_default.is_(True))).all():
        current.is_default = False
    template.is_default = True
    template.updated_at = utc_now().replace(tzinfo=None)


def asset_directory(template_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", template_id):
        raise ValueError("Invalid template ID.")
    base = BRANDING_DIR.resolve()
    directory = (BRANDING_DIR / template_id).resolve()
    if base not in directory.parents:
        raise ValueError("Invalid branding asset directory.")
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def resolve_asset(template_id: str, filename: str | None) -> Path | None:
    if not filename:
        return None
    if Path(filename).name != filename or not re.fullmatch(r"[A-Za-z0-9_.-]{1,120}", filename):
        raise ValueError("Invalid branding asset name.")
    directory = asset_directory(template_id)
    path = (directory / filename).resolve()
    if directory.resolve() not in path.parents or not path.is_file():
        raise FileNotFoundError("The selected branding asset is missing.")
    return path


@lru_cache(maxsize=1)
def available_fonts() -> list[dict[str, str]]:
    candidates: list[Path] = []
    if __import__("os").name == "nt":
        candidates.extend([Path(__import__("os").environ.get("WINDIR", r"C:\Windows")) / "Fonts"])
        candidates.append(Path.home() / "AppData" / "Local" / "Microsoft" / "Windows" / "Fonts")
    else:
        candidates.extend([Path("/usr/share/fonts"), Path.home() / ".local" / "share" / "fonts"])
    result: dict[str, Path] = {}
    for directory in candidates:
        if not directory.is_dir():
            continue
        for path in directory.rglob("*"):
            if path.suffix.lower() not in {".ttf", ".otf", ".ttc"}:
                continue
            if path.stem.startswith("."):
                continue
            result.setdefault(path.stem, path)
    return [{"family": name, "file": path.name} for name, path in sorted(result.items(), key=lambda item: item[0].casefold())]


def resolve_font(template_id: str, family: str, custom_filename: str | None = None, weight: str = "normal") -> Path:
    if custom_filename:
        try:
            path = resolve_asset(template_id, custom_filename)
        except FileNotFoundError as exc:
            raise ValueError("The uploaded template font is missing.") from exc
        if path is None or path.suffix.lower() not in {".ttf", ".otf", ".ttc"}:
            raise ValueError("The uploaded font format is unsupported.")
        return path
    safe_family = family.strip().casefold()
    fonts = available_fonts()
    match = next((entry for entry in fonts if entry["family"].casefold() == safe_family), None)
    if match and weight == "bold":
        variants = [entry for entry in fonts if entry["family"].casefold().startswith(safe_family) and entry["family"].casefold() != safe_family]
        match = next((entry for entry in variants if any(mark in entry["family"].casefold()[len(safe_family):] for mark in ("bold", "bd", "demi", "heavy"))), match)
    if match:
        for directory in _font_directories():
            path = directory / match["file"]
            if path.is_file():
                return path
    raise ValueError("Choose an installed font or upload a TTF, OTF, or TTC font file.")


def _font_directories() -> list[Path]:
    import os

    if os.name == "nt":
        return [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts", Path.home() / "AppData" / "Local" / "Microsoft" / "Windows" / "Fonts"]
    return [Path("/usr/share/fonts"), Path.home() / ".local" / "share" / "fonts"]
