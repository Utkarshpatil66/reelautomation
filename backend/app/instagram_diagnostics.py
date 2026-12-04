"""Persistent, allowlisted diagnostics for the Instagram OAuth flow."""

from __future__ import annotations

import json
import logging
import re
import threading
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
import os

_LOG_PATH = Path(os.getenv("REELAUTOMATION_DATA_DIR", str(Path(__file__).resolve().parents[1] / "data"))).resolve() / "instagram_oauth.log"
_LOGGER_NAME = "reelautomation.instagram_oauth_diagnostics"
_LOCK = threading.Lock()
_EVENT_PATTERN = re.compile(r"[a-z0-9_]{1,80}\Z")
_IDENTIFIER_PATTERN = re.compile(r"[A-Za-z0-9_.:-]{1,100}\Z")
_BOOL_FIELDS = {
    "config_ready", "state_cookie_set", "callback_code_present", "callback_state_present",
    "cookie_state_present", "state_matches_cookie", "state_consumed", "meta_error_present",
    "token_exchange_attempted", "token_exchange_succeeded", "account_lookup_succeeded",
    "target_account_found", "credential_saved", "credential_record_found",
    "encrypted_token_present", "account_id_present", "username_matches_target", "connected",
}
_INT_FIELDS = {"account_count", "http_status", "error_code", "error_subcode"}
_IDENTIFIER_FIELDS = {"error_type", "fbtrace_id", "error_stage"}


def _safe_fields(fields: dict[str, object]) -> dict[str, bool | int | str | None]:
    safe: dict[str, bool | int | str | None] = {}
    for key, value in fields.items():
        if key in _BOOL_FIELDS and isinstance(value, bool):
            safe[key] = value
        elif key in _INT_FIELDS and isinstance(value, int) and not isinstance(value, bool):
            safe[key] = value
        elif key in _IDENTIFIER_FIELDS and (value is None or isinstance(value, str) and _IDENTIFIER_PATTERN.fullmatch(value)):
            safe[key] = value
    return safe


def record_oauth_event(event: str, **fields: object) -> None:
    """Append one structured event containing only explicitly allowed fields."""
    if not isinstance(event, str) or not _EVENT_PATTERN.fullmatch(event):
        return
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "event": event,
        **_safe_fields(fields),
    }
    logger = logging.getLogger(_LOGGER_NAME)
    with _LOCK:
        _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        handler = next((item for item in logger.handlers if isinstance(item, RotatingFileHandler) and Path(item.baseFilename) == _LOG_PATH), None)
        if handler is None:
            handler = RotatingFileHandler(_LOG_PATH, maxBytes=1_048_576, backupCount=3, encoding="utf-8")
            logger.addHandler(handler)
            logger.setLevel(logging.INFO)
            logger.propagate = False
        logger.info("%s", json.dumps(payload, separators=(",", ":")))
