"""Redact OAuth material from application and HTTP access logs."""

import logging
import re


_SENSITIVE_QUERY = re.compile(
    r"(?i)([?&](?:client_secret|access_token|refresh_token|fb_exchange_token|"
    r"appsecret_proof|code|state)=)[^&\s\"'<>]+"
)
_SENSITIVE_FIELD = re.compile(
    r"(?i)([\"']?\b(?:client_secret|app_secret|access_token|refresh_token|"
    r"authorization_code|code|state|appsecret_proof)\b[\"']?\s*[:=]\s*[\"']?)"
    r"[^\"'\s,}&]+"
)
_AUTH_HEADER = re.compile(r"(?i)(authorization\s*:\s*bearer\s+)[^\s,\"']+")
_COOKIE_HEADER = re.compile(r"(?i)((?:cookie|set-cookie)\s*:\s*)[^\r\n]+")
_OAUTH_COOKIE = re.compile(r"(?i)(reelautomation_instagram_oauth_state=)[^;\s]+")


class SensitiveDataFilter(logging.Filter):
    """Remove OAuth credentials and protocol secrets from rendered log text."""

    @staticmethod
    def _sanitize(value):
        if isinstance(value, str):
            for pattern in (_SENSITIVE_QUERY, _SENSITIVE_FIELD, _AUTH_HEADER, _COOKIE_HEADER, _OAUTH_COOKIE):
                value = pattern.sub(r"\1[REDACTED]", value)
            return value
        if isinstance(value, tuple):
            return tuple(SensitiveDataFilter._sanitize(item) for item in value)
        if isinstance(value, list):
            return [SensitiveDataFilter._sanitize(item) for item in value]
        if isinstance(value, dict):
            return {key: SensitiveDataFilter._sanitize(item) for key, item in value.items()}
        return value

    def filter(self, record: logging.LogRecord) -> bool:
        # Preserve structured logging arguments: Uvicorn's AccessFormatter unpacks
        # a five-element tuple to build its request line.
        if record.name == "uvicorn.access" and isinstance(record.args, tuple) and len(record.args) == 5:
            record.args = self._sanitize(record.args)
        else:
            try:
                message = record.getMessage()
            except Exception:
                return True
            record.msg = self._sanitize(message)
            record.args = ()
        return True


def configure_safe_http_logging() -> None:
    """Suppress HTTPX URL summaries and redact access/error logs defensively."""
    redactor = SensitiveDataFilter()
    logger_names = ("", "httpx", "httpcore", "uvicorn.access", "uvicorn.error")
    for name in logger_names:
        logger = logging.getLogger(name)
        logger.addFilter(redactor)
        for handler in logger.handlers:
            handler.addFilter(redactor)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
