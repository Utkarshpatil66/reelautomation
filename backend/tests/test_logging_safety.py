import logging

from backend.app.logging_safety import SensitiveDataFilter, configure_safe_http_logging
from backend.app import instagram_diagnostics
from uvicorn.logging import AccessFormatter


def test_sensitive_oauth_values_are_redacted_from_log_message():
    record = logging.LogRecord(
        "httpx", logging.INFO, "test", 1,
        "GET https://graph.facebook.com/oauth/access_token?client_secret=%s&code=%s&state=%s",
        ("private-secret", "one-time-code", "csrf-state"), None,
    )
    assert SensitiveDataFilter().filter(record)
    message = record.getMessage()
    assert "private-secret" not in message
    assert "one-time-code" not in message
    assert "csrf-state" not in message
    assert message.count("[REDACTED]") == 3


def test_cookie_and_bearer_values_are_redacted():
    messages = (
        "Cookie: session=private-cookie",
        "Authorization: Bearer private-token",
        "GET /api/reels?access_token=query-token",
    )
    for message in messages:
        record = logging.LogRecord("uvicorn.access", logging.INFO, "test", 1, message, (), None)
        SensitiveDataFilter().filter(record)
        rendered = record.getMessage()
        assert all(secret not in rendered for secret in ("private-cookie", "private-token", "query-token"))
        assert "[REDACTED]" in rendered


def test_safe_meta_error_identifiers_are_preserved_while_oauth_fields_are_redacted():
    record = logging.LogRecord(
        "app.services.instagram_oauth", logging.WARNING, "test", 1,
        '{"error_code":100,"error_subcode":36008,"code":"private-code","state":"private-state"}',
        (), None,
    )
    SensitiveDataFilter().filter(record)
    message = record.getMessage()
    assert '"error_code":100' in message
    assert '"error_subcode":36008' in message
    assert "private-code" not in message
    assert "private-state" not in message


def test_httpx_url_logging_is_suppressed():
    configure_safe_http_logging()
    assert logging.getLogger("httpx").level >= logging.WARNING
    assert logging.getLogger("httpcore").level >= logging.WARNING


def test_uvicorn_access_arguments_keep_formatter_shape_and_redact_query():
    args = ("127.0.0.1", "GET", "/api/instagram/callback?code=private-code&state=private-state", "1.1", 303)
    record = logging.LogRecord("uvicorn.access", logging.INFO, "test", 1, '%s %s "%s HTTP/%s" %s', args, None)
    SensitiveDataFilter().filter(record)
    assert isinstance(record.args, tuple) and len(record.args) == 5
    assert "private-code" not in record.args[2]
    assert "private-state" not in record.args[2]
    rendered = AccessFormatter('%(client_addr)s - "%(request_line)s" %(status_code)s').format(record)
    assert "[REDACTED]" in rendered
    assert "private-code" not in rendered and "private-state" not in rendered


def test_persistent_oauth_diagnostics_only_write_allowlisted_fields(tmp_path, monkeypatch):
    log_path = tmp_path / "instagram_oauth.log"
    monkeypatch.setattr(instagram_diagnostics, "_LOG_PATH", log_path)
    instagram_diagnostics.record_oauth_event(
        "callback_received",
        callback_code_present=True,
        callback_state_present=True,
        code="private-code",
        state="private-state",
        access_token="private-token",
    )
    entry = log_path.read_text(encoding="utf-8")
    assert '"event":"callback_received"' in entry
    assert '"callback_code_present":true' in entry
    assert all(secret not in entry for secret in ("private-code", "private-state", "private-token"))
