"""Meta Instagram API with Unified Login helpers."""
from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import logging
import os
import re
import secrets
import urllib.parse
from ctypes import wintypes
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import delete
from sqlalchemy.orm import Session

from ..models import InstagramCredential, InstagramOAuthState
from ..instagram_diagnostics import record_oauth_event

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MetaConfig:
    app_id: str
    app_secret: str
    redirect_uri: str
    config_id: str
    auth_base_url: str
    api_base_url: str
    api_version: str
    target_username: str | None


def get_config() -> MetaConfig:
    required = {key: os.getenv(key, "").strip() for key in ("META_APP_ID", "META_APP_SECRET", "META_REDIRECT_URI", "META_CONFIG_ID")}
    missing = [key for key, value in required.items() if not value]
    if missing:
        raise ValueError("Instagram connection is not configured. Set " + ", ".join(missing) + " in backend/.env.")
    redirect = required["META_REDIRECT_URI"]
    if urllib.parse.urlparse(redirect).scheme != "https":
        raise ValueError("META_REDIRECT_URI must be an HTTPS callback URL registered in your Meta configuration.")
    return MetaConfig(
        app_id=required["META_APP_ID"], app_secret=required["META_APP_SECRET"], redirect_uri=redirect,
        config_id=required["META_CONFIG_ID"], auth_base_url=os.getenv("META_AUTH_BASE_URL", "https://www.facebook.com").rstrip("/"),
        api_base_url=os.getenv("META_API_BASE_URL", "https://graph.facebook.com").rstrip("/"),
        api_version=os.getenv("META_API_VERSION", "v27.0").strip("/"),
        target_username=os.getenv("META_INSTAGRAM_USERNAME", "airoboticworld").strip().lstrip("@") or None,
    )


def authorization_url(config: MetaConfig, state: str) -> str:
    # Permissions are controlled by the selected Login for Business configuration.
    params = {"client_id": config.app_id, "config_id": config.config_id, "redirect_uri": config.redirect_uri,
              "response_type": "code", "display": "popup", "prompt": "login", "state": state}
    return f"{config.auth_base_url}/dialog/oauth?{urllib.parse.urlencode(params)}"


def generate_state(db: Session, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    db.execute(delete(InstagramOAuthState).where(InstagramOAuthState.expires_at < now))
    state = secrets.token_urlsafe(32)
    db.add(InstagramOAuthState(state_hash=hashlib.sha256(state.encode()).hexdigest(), expires_at=now + timedelta(minutes=10)))
    db.commit()
    return state


def consume_state(db: Session, state: str, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    digest = hashlib.sha256(state.encode()).hexdigest()
    record = db.get(InstagramOAuthState, digest)
    if record is None or record.expires_at.replace(tzinfo=timezone.utc) <= now:
        if record is not None:
            db.delete(record)
            db.commit()
        return False
    db.delete(record)
    db.commit()
    return True


def _api_url(config: MetaConfig, path: str) -> str:
    return f"{config.api_base_url}/{config.api_version}/{path.lstrip('/')}"


def exchange_code(config: MetaConfig, code: str) -> dict:
    response = httpx.get(_api_url(config, "/oauth/access_token"), params={"client_id": config.app_id, "client_secret": config.app_secret, "code": code}, timeout=20)
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as error:
        log_meta_token_exchange_failure(error)
        raise
    body = response.json()
    if not isinstance(body, dict) or not isinstance(body.get("access_token"), str) or not body["access_token"]:
        raise ValueError("Meta did not return an access token.")
    return body


def _safe_meta_error_identifier(value: object, *, numeric: bool = False) -> int | str | None:
    if numeric:
        if isinstance(value, int) and not isinstance(value, bool):
            return value
        if isinstance(value, str) and re.fullmatch(r"\d{1,20}", value):
            return int(value)
        return None
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,100}", value):
        return value
    return None


def meta_token_exchange_error_fields(error: httpx.HTTPStatusError) -> dict[str, int | str | None]:
    """Return only the small, non-secret Meta error identifiers safe for logs."""
    meta_error: dict = {}
    try:
        body = error.response.json()
        candidate = body.get("error") if isinstance(body, dict) else None
        if isinstance(candidate, dict):
            meta_error = candidate
    except (ValueError, json.JSONDecodeError):
        pass
    return {
        "http_status": int(error.response.status_code),
        "error_type": _safe_meta_error_identifier(meta_error.get("type")),
        "error_code": _safe_meta_error_identifier(meta_error.get("code"), numeric=True),
        "error_subcode": _safe_meta_error_identifier(meta_error.get("error_subcode"), numeric=True),
        "fbtrace_id": _safe_meta_error_identifier(meta_error.get("fbtrace_id")),
    }


def log_meta_token_exchange_failure(error: httpx.HTTPStatusError) -> None:
    fields = {"event": "meta_token_exchange_failed", **meta_token_exchange_error_fields(error)}
    logger.warning(json.dumps(fields, separators=(",", ":")))
    record_oauth_event("meta_token_exchange_failed", **meta_token_exchange_error_fields(error))


def assigned_instagram_accounts(config: MetaConfig, token: str) -> list[dict[str, str]]:
    response = httpx.get(_api_url(config, "/me/assigned_instagram_accounts"), params={"fields": "id,username", "access_token": token}, timeout=20)
    response.raise_for_status()
    data = response.json().get("data")
    if not isinstance(data, list):
        raise ValueError("Meta returned an unexpected Instagram account response.")
    return [{"id": str(item["id"]), "username": str(item["username"])} for item in data if isinstance(item, dict) and item.get("id") and item.get("username")]


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _blob(value: bytes) -> tuple[_DATA_BLOB, ctypes.Array]:
    buffer = ctypes.create_string_buffer(value)
    return _DATA_BLOB(len(value), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte))), buffer


def _dpapi(value: bytes, protect: bool) -> bytes:
    if os.name != "nt":
        raise RuntimeError("Instagram token encryption requires Windows DPAPI on this local installation.")
    source, source_buffer = _blob(value)
    target = _DATA_BLOB()
    crypt = ctypes.windll.crypt32
    blob_pointer = ctypes.POINTER(_DATA_BLOB)
    crypt.CryptProtectData.argtypes = [blob_pointer, wintypes.LPCWSTR, blob_pointer, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, blob_pointer]
    crypt.CryptProtectData.restype = wintypes.BOOL
    crypt.CryptUnprotectData.argtypes = [blob_pointer, ctypes.POINTER(wintypes.LPWSTR), blob_pointer, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, blob_pointer]
    crypt.CryptUnprotectData.restype = wintypes.BOOL
    ctypes.windll.kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    ctypes.windll.kernel32.LocalFree.restype = ctypes.c_void_p
    if protect:
        ok = crypt.CryptProtectData(ctypes.byref(source), "ReelAutomation Instagram credential", None, None, None, 0x1, ctypes.byref(target))
    else:
        ok = crypt.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 0x1, ctypes.byref(target))
    del source_buffer
    if not ok:
        raise OSError("Windows could not protect or unprotect the Instagram credential.")
    try:
        return ctypes.string_at(target.pbData, target.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(target.pbData)


def encrypt_token(token: str) -> bytes:
    return _dpapi(token.encode("utf-8"), True)


def decrypt_token(encrypted: bytes) -> str:
    return _dpapi(encrypted, False).decode("utf-8")


def safe_meta_error(error: Exception) -> str:
    if isinstance(error, httpx.HTTPStatusError):
        try:
            body = error.response.json()
            detail = body.get("error", {}).get("message")
            if isinstance(detail, str):
                return detail[:300]
        except (ValueError, json.JSONDecodeError, AttributeError):
            pass
        return f"Meta request failed with HTTP {error.response.status_code}."
    if isinstance(error, httpx.RequestError):
        return "Could not reach Meta. Check the backend internet connection and retry."
    return str(error)[:300]


def is_invalid_token_error(error: Exception) -> bool:
    if not isinstance(error, httpx.HTTPStatusError):
        return False
    try:
        details = error.response.json().get("error", {})
        return details.get("code") == 190 or details.get("type") == "OAuthException"
    except (ValueError, json.JSONDecodeError, AttributeError):
        return False
