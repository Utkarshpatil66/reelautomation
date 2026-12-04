from pathlib import Path
import shutil
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import BrandTemplate, Reel, utc_now
from ..schemas import BrandTemplateCreate, BrandTemplatePatch, BrandTemplateRead
from ..services.brand_templates import (
    asset_directory,
    available_fonts,
    make_default,
)

router = APIRouter(prefix="/templates", tags=["templates"])
MAX_LOGO_BYTES = 5 * 1024 * 1024
MAX_FONT_BYTES = 16 * 1024 * 1024


def _get_template(template_id: str, db: Session) -> BrandTemplate:
    template = db.get(BrandTemplate, template_id)
    if template is None:
        raise HTTPException(status_code=404, detail="Brand template not found.")
    return template


@router.get("/fonts", response_model=list[dict[str, str]])
def list_fonts() -> list[dict[str, str]]:
    return available_fonts()


@router.get("", response_model=list[BrandTemplateRead])
def list_templates(db: Session = Depends(get_db)) -> list[BrandTemplate]:
    return list(db.scalars(select(BrandTemplate).order_by(BrandTemplate.is_default.desc(), BrandTemplate.name.asc())).all())


@router.post("", response_model=BrandTemplateRead, status_code=status.HTTP_201_CREATED)
def create_template(payload: BrandTemplateCreate, db: Session = Depends(get_db)) -> BrandTemplate:
    template = BrandTemplate(
        id=f"template-{uuid4().hex}",
        name=payload.name.strip(),
        branding_settings=payload.branding_settings.model_dump(),
        original_header_settings=payload.original_header_settings.model_dump(),
        headline_settings=payload.headline_settings.model_dump(),
        logo_settings=payload.logo_settings.model_dump(),
        username_settings=payload.username_settings.model_dump(),
        video_settings=payload.video_settings.model_dump(),
        is_default=payload.is_default,
        created_at=utc_now().replace(tzinfo=None),
        updated_at=utc_now().replace(tzinfo=None),
    )
    if payload.is_default or db.scalar(select(BrandTemplate.id).limit(1)) is None:
        make_default(db, template)
    db.add(template)
    db.commit()
    db.refresh(template)
    asset_directory(template.id)
    return template


@router.get("/{template_id}", response_model=BrandTemplateRead)
def get_template(template_id: str, db: Session = Depends(get_db)) -> BrandTemplate:
    return _get_template(template_id, db)


@router.patch("/{template_id}", response_model=BrandTemplateRead)
def update_template(template_id: str, payload: BrandTemplatePatch, db: Session = Depends(get_db)) -> BrandTemplate:
    template = _get_template(template_id, db)
    values = payload.model_dump(exclude_unset=True)
    if values.get("is_default") is False and template.is_default:
        raise HTTPException(status_code=409, detail="Choose another default template before removing the current default.")
    for key, value in values.items():
        if key.endswith("_settings") and value is not None:
            setattr(template, key, value)
        elif key == "name" and value is not None:
            template.name = value.strip()
    if values.get("is_default") is True:
        make_default(db, template)
    else:
        template.updated_at = utc_now().replace(tzinfo=None)
    db.commit()
    db.refresh(template)
    return template


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(template_id: str, db: Session = Depends(get_db)) -> None:
    template = _get_template(template_id, db)
    references = db.scalar(select(Reel.id).where(Reel.selected_template_id == template_id).limit(1))
    if references:
        raise HTTPException(status_code=409, detail="This template is used by a reel and cannot be deleted.")
    if template.is_default:
        replacement = db.scalar(select(BrandTemplate).where(BrandTemplate.id != template_id).order_by(BrandTemplate.created_at.asc()))
        if replacement is None:
            raise HTTPException(status_code=409, detail="The only template cannot be deleted. Reset it or create another template first.")
        make_default(db, replacement)
    directory = asset_directory(template_id)
    db.delete(template)
    db.commit()
    shutil.rmtree(directory, ignore_errors=True)


async def _read_upload(file: UploadFile, maximum: int) -> bytes:
    chunks = bytearray()
    while chunk := await file.read(min(1024 * 1024, maximum + 1 - len(chunks))):
        chunks.extend(chunk)
        if len(chunks) > maximum:
            raise HTTPException(status_code=413, detail=f"Uploaded asset must be {maximum // (1024 * 1024)} MB or smaller.")
    return bytes(chunks)


@router.post("/{template_id}/logo", response_model=BrandTemplateRead)
async def upload_logo(template_id: str, file: UploadFile = File(...), db: Session = Depends(get_db)) -> BrandTemplate:
    template = _get_template(template_id, db)
    if Path(file.filename or "").suffix.lower() != ".png":
        raise HTTPException(status_code=415, detail="Upload a transparent PNG logo.")
    content = await _read_upload(file, MAX_LOGO_BYTES)
    if len(content) < 24 or content[:8] != b"\x89PNG\r\n\x1a\n" or content[12:16] != b"IHDR":
        raise HTTPException(status_code=415, detail="The uploaded file is not a valid PNG image.")
    width = int.from_bytes(content[16:20], "big")
    height = int.from_bytes(content[20:24], "big")
    if width < 1 or height < 1 or width * height > 16_000_000:
        raise HTTPException(status_code=413, detail="Logo dimensions are invalid or too large.")
    filename = f"logo-{uuid4().hex}.png"
    directory = asset_directory(template_id)
    (directory / filename).write_bytes(content)
    branding = dict(template.branding_settings or {})
    branding["logo_asset_filename"] = filename
    template.branding_settings = branding
    settings = dict(template.logo_settings or {})
    settings["asset_filename"] = filename
    template.logo_settings = settings
    template.updated_at = utc_now().replace(tzinfo=None)
    db.commit()
    db.refresh(template)
    return template


@router.post("/{template_id}/verified-badge", response_model=BrandTemplateRead)
async def upload_verified_badge(template_id: str, file: UploadFile = File(...), db: Session = Depends(get_db)) -> BrandTemplate:
    template = _get_template(template_id, db)
    if Path(file.filename or "").suffix.lower() != ".png":
        raise HTTPException(status_code=415, detail="Upload the verified badge as a PNG image.")
    content = await _read_upload(file, MAX_LOGO_BYTES)
    if len(content) < 24 or content[:8] != b"\x89PNG\r\n\x1a\n" or content[12:16] != b"IHDR":
        raise HTTPException(status_code=415, detail="The uploaded file is not a valid PNG image.")
    width = int.from_bytes(content[16:20], "big")
    height = int.from_bytes(content[20:24], "big")
    if width < 1 or height < 1 or width * height > 16_000_000:
        raise HTTPException(status_code=413, detail="Badge dimensions are invalid or too large.")
    filename = f"verified-{uuid4().hex}.png"
    (asset_directory(template_id) / filename).write_bytes(content)
    branding = dict(template.branding_settings or {})
    branding["verified_badge_filename"] = filename
    branding["verified_badge_enabled"] = True
    template.branding_settings = branding
    template.updated_at = utc_now().replace(tzinfo=None)
    db.commit()
    db.refresh(template)
    return template


@router.post("/{template_id}/font", response_model=BrandTemplateRead)
async def upload_font(
    template_id: str,
    file: UploadFile = File(...),
    target: str = Form("headline"),
    db: Session = Depends(get_db),
) -> BrandTemplate:
    template = _get_template(template_id, db)
    if target not in {"headline", "username"}:
        raise HTTPException(status_code=422, detail="Font target must be headline or username.")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".ttf", ".otf", ".ttc"}:
        raise HTTPException(status_code=415, detail="Upload a TTF, OTF, or TTC font file.")
    content = await _read_upload(file, MAX_FONT_BYTES)
    if not (content.startswith(b"\x00\x01\x00\x00") or content.startswith(b"OTTO") or content.startswith(b"ttcf")):
        raise HTTPException(status_code=415, detail="The uploaded file is not a supported font.")
    filename = f"font-{uuid4().hex}{suffix}"
    (asset_directory(template_id) / filename).write_bytes(content)
    settings_key = "headline_settings" if target == "headline" else "username_settings"
    settings = dict(getattr(template, settings_key) or {})
    settings["font_asset"] = filename
    setattr(template, settings_key, settings)
    template.updated_at = utc_now().replace(tzinfo=None)
    db.commit()
    db.refresh(template)
    return template
