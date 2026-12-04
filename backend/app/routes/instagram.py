from __future__ import annotations

import logging
import json
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..instagram_diagnostics import record_oauth_event
from ..models import InstagramCredential
from ..services import instagram_oauth as oauth

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/instagram", tags=["instagram"])
COOKIE = "reelautomation_instagram_oauth_state"
_TRACE_FIELDS = {
    "config_ready", "state_cookie_set", "callback_code_present", "callback_state_present",
    "cookie_state_present", "state_matches_cookie", "state_consumed", "meta_error_present",
    "token_exchange_attempted", "token_exchange_succeeded", "account_lookup_succeeded",
    "account_count", "target_account_found", "credential_saved", "credential_record_found",
    "encrypted_token_present", "account_id_present", "username_matches_target", "connected",
    "error_type", "error_stage",
}


def _trace(event: str, **fields: object) -> None:
    """Log only allowlisted OAuth diagnostics; never log values from the OAuth protocol."""
    safe = {key: value for key, value in fields.items() if key in _TRACE_FIELDS and isinstance(value, (bool, int, str, type(None)))}
    logger.info("instagram_oauth_trace %s", json.dumps({"event": event, **safe}, separators=(",", ":")))
    record_oauth_event(event, **safe)


def _settings_url(result: str, reason: str | None = None) -> str:
    base = os.getenv("FRONTEND_BASE_URL", "http://localhost:3000").rstrip("/") + "/settings"
    values = {"instagram": result}
    if reason:
        values["reason"] = reason[:200]
    return base + "?" + urlencode(values)


@router.get("/connect")
def connect(db: Session = Depends(get_db)):
    try:
        config = oauth.get_config()
        state = oauth.generate_state(db)
    except ValueError as error:
        _trace("connect_configuration_failed", config_ready=False, error_type=type(error).__name__)
        return JSONResponse(status_code=503, content={"detail": str(error)})
    response = RedirectResponse(oauth.authorization_url(config, state), status_code=302)
    response.set_cookie(COOKIE, state, httponly=True, secure=True, samesite="lax", max_age=600, path="/api/instagram/callback")
    _trace("connect_redirect_created", config_ready=True, state_cookie_set=True)
    return response


@router.get("/callback")
def callback(request: Request, code: str | None = Query(default=None), state: str | None = Query(default=None), error: str | None = Query(default=None), error_description: str | None = Query(default=None), db: Session = Depends(get_db)):
    cookie_state = request.cookies.get(COOKIE)
    _trace("callback_received", callback_code_present=bool(code), callback_state_present=bool(state), cookie_state_present=bool(cookie_state), meta_error_present=bool(error))
    response: RedirectResponse
    state_matches_cookie = bool(state and cookie_state and __import__("hmac").compare_digest(state, cookie_state))
    state_consumed = bool(state_matches_cookie and oauth.consume_state(db, state))
    _trace("callback_state_checked", state_matches_cookie=state_matches_cookie, state_consumed=state_consumed)
    if not state_matches_cookie or not state_consumed:
        response = RedirectResponse(_settings_url("error", "OAuth state validation failed. Start connection again."), status_code=303)
    elif error:
        # Authorization cancellation is expected and never treated as a server failure.
        response = RedirectResponse(_settings_url("cancelled" if error == "access_denied" else "error", error_description or "Instagram authorization was not completed."), status_code=303)
    elif not code:
        response = RedirectResponse(_settings_url("error", "Meta did not return an authorization code."), status_code=303)
    else:
        stage = "token_exchange"
        try:
            config = oauth.get_config()
            _trace("token_exchange_started", token_exchange_attempted=True)
            token_data = oauth.exchange_code(config, code)
            _trace("token_exchange_succeeded", token_exchange_succeeded=True)
            stage = "account_lookup"
            _trace("instagram_account_lookup_started")
            accounts = oauth.assigned_instagram_accounts(config, token_data["access_token"])
            target = config.target_username
            matches = [item for item in accounts if item["username"].lstrip("@").casefold() == target.casefold()] if target else accounts
            _trace("instagram_accounts_retrieved", account_lookup_succeeded=True, account_count=len(accounts), target_account_found=len(matches) == 1)
            if len(matches) != 1:
                stage = "account_selection"
                message = "The configured Instagram account was not found in this Meta business portfolio." if target and not matches else "Meta returned multiple Instagram accounts; set META_INSTAGRAM_USERNAME to select one."
                raise ValueError(message)
            account = matches[0]
            stage = "credential_persistence"
            expires = token_data.get("expires_in")
            expiry = datetime.now(timezone.utc) + timedelta(seconds=int(expires)) if expires else None
            credential = db.get(InstagramCredential, "default") or InstagramCredential(id="default")
            credential.encrypted_access_token = oauth.encrypt_token(token_data["access_token"])
            credential.instagram_account_id = account["id"]
            credential.username = account["username"].lstrip("@")
            credential.token_expires_at = expiry
            credential.connected_at = datetime.now(timezone.utc)
            credential.needs_reconnect = False
            db.add(credential)
            db.commit()
            _trace("credential_saved", credential_saved=True, encrypted_token_present=bool(credential.encrypted_access_token), account_id_present=bool(credential.instagram_account_id), username_matches_target=bool(target and credential.username.casefold() == target.casefold()))
            response = RedirectResponse(_settings_url("connected"), status_code=303)
        except Exception as exc:
            db.rollback()
            _trace("callback_processing_failed", error_stage=stage, error_type=type(exc).__name__)
            response = RedirectResponse(_settings_url("error", oauth.safe_meta_error(exc)), status_code=303)
    response.delete_cookie(COOKIE, path="/api/instagram/callback")
    return response


@router.get("/status")
def status(db: Session = Depends(get_db)) -> dict:
    record = db.get(InstagramCredential, "default")
    if record is None:
        _trace("status_read", credential_record_found=False, connected=False)
        return {"connected": False, "username": None, "instagram_account_id": None, "connected_at": None, "token_expires_at": None, "needs_reconnect": False, "error": None}
    expired = record.token_expires_at is not None and record.token_expires_at.replace(tzinfo=timezone.utc) <= datetime.now(timezone.utc)
    if expired:
        record.needs_reconnect = True
        db.commit()
    elif not record.needs_reconnect:
        try:
            config = oauth.get_config()
            token = oauth.decrypt_token(record.encrypted_access_token)
            oauth.assigned_instagram_accounts(config, token)
        except Exception as exc:
            if oauth.is_invalid_token_error(exc):
                record.needs_reconnect = True
                db.commit()
            else:
                logger.info("Could not verify Instagram connection status (error_type=%s).", type(exc).__name__)
    _trace("status_read", credential_record_found=True, encrypted_token_present=bool(record.encrypted_access_token), account_id_present=bool(record.instagram_account_id), username_matches_target=record.username.casefold() == os.getenv("META_INSTAGRAM_USERNAME", "airoboticworld").strip().lstrip("@").casefold(), connected=not record.needs_reconnect)
    return {"connected": not record.needs_reconnect, "username": record.username, "instagram_account_id": record.instagram_account_id,
            "connected_at": record.connected_at, "token_expires_at": record.token_expires_at, "needs_reconnect": record.needs_reconnect,
            "error": "Authorization expired. Reconnect your Instagram account." if record.needs_reconnect else None}


@router.post("/disconnect")
def disconnect(db: Session = Depends(get_db)) -> dict[str, bool]:
    record = db.get(InstagramCredential, "default")
    if record is not None:
        db.delete(record)
        db.commit()
    return {"connected": False}
