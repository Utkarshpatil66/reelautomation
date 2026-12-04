from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
import httpx
from fastapi import Request
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base, InstagramCredential, InstagramOAuthState
from app.routes import instagram as routes
from app.services import instagram_oauth as oauth


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    with sessions() as session:
        yield session
    engine.dispose()


@pytest.fixture(autouse=True)
def config(monkeypatch):
    monkeypatch.setattr(oauth, "get_config", lambda: oauth.MetaConfig("app-id", "app-secret", "https://example.test/api/instagram/callback", "config-id", "https://www.facebook.com", "https://graph.facebook.com", "v27.0", "airoboticworld"))
    monkeypatch.setattr(routes, "record_oauth_event", lambda *args, **kwargs: None)
    monkeypatch.setattr(oauth, "record_oauth_event", lambda *args, **kwargs: None)


def request_with_state(state: str | None) -> Request:
    headers = [] if state is None else [(b"cookie", f"{routes.COOKIE}={state}".encode())]
    return Request({"type": "http", "method": "GET", "path": "/api/instagram/callback", "headers": headers, "query_string": b""})


def test_state_secure_hash_one_time_and_invalid_state(db):
    state = oauth.generate_state(db)
    import hashlib
    saved = db.get(InstagramOAuthState, hashlib.sha256(state.encode()).hexdigest())
    assert saved is not None and saved.state_hash != state
    assert oauth.consume_state(db, "wrong-state") is False
    assert oauth.consume_state(db, state) is True
    assert oauth.consume_state(db, state) is False


def test_connect_uses_unified_login_config_without_scopes(db):
    response = routes.connect(db)
    params = parse_qs(urlparse(response.headers["location"]).query)
    assert response.status_code == 302
    assert params["config_id"] == ["config-id"]
    assert "scope" not in params
    assert routes.COOKIE in response.headers["set-cookie"]


def test_callback_rejects_bad_state(db):
    response = routes.callback(request_with_state("different"), code="secret", state="bad", error=None, error_description=None, db=db)
    assert parse_qs(urlparse(response.headers["location"]).query)["reason"][0].startswith("OAuth state validation failed")


def test_authorization_cancellation(db):
    state = oauth.generate_state(db)
    response = routes.callback(request_with_state(state), code=None, state=state, error="access_denied", error_description=None, db=db)
    assert "instagram=cancelled" in response.headers["location"]


def test_success_callback_stores_encrypted_token_and_status(db, monkeypatch, caplog):
    state = oauth.generate_state(db)
    monkeypatch.setattr(oauth, "exchange_code", lambda config, code: {"access_token": "very-secret-token", "expires_in": 3600})
    monkeypatch.setattr(oauth, "assigned_instagram_accounts", lambda config, token: [{"id": "1789", "username": "airoboticworld"}])
    monkeypatch.setattr(oauth, "encrypt_token", lambda token: b"encrypted:" + token.encode())
    with caplog.at_level("INFO", logger="app.routes.instagram"):
        response = routes.callback(request_with_state(state), code="one-time-code", state=state, error=None, error_description=None, db=db)
    assert "instagram=connected" in response.headers["location"]
    credential = db.get(InstagramCredential, "default")
    assert credential.encrypted_access_token == b"encrypted:very-secret-token"
    status = routes.status(db)
    assert status["connected"] and status["username"] == "airoboticworld"
    assert "very-secret-token" not in str(status)
    trace = " ".join(record.getMessage() for record in caplog.records)
    assert '"event":"callback_received"' in trace
    assert '"event":"callback_state_checked"' in trace
    assert '"event":"credential_saved"' in trace
    assert all(value not in trace for value in ("one-time-code", state, "very-secret-token"))


def test_exchange_failure_does_not_store_token(db, monkeypatch):
    state = oauth.generate_state(db)
    monkeypatch.setattr(oauth, "exchange_code", lambda config, code: (_ for _ in ()).throw(RuntimeError("exchange rejected")))
    response = routes.callback(request_with_state(state), code="x", state=state, error=None, error_description=None, db=db)
    assert "instagram=error" in response.headers["location"]
    assert db.get(InstagramCredential, "default") is None


def test_expired_status_and_disconnect(db):
    db.add(InstagramCredential(id="default", encrypted_access_token=b"sealed", instagram_account_id="1789", username="airoboticworld", token_expires_at=datetime.now(timezone.utc) - timedelta(seconds=5)))
    db.commit()
    expired = routes.status(db)
    assert not expired["connected"] and expired["needs_reconnect"]
    assert routes.disconnect(db) == {"connected": False}
    assert routes.status(db)["connected"] is False


def test_revoked_token_offers_reconnect(db, monkeypatch):
    db.add(InstagramCredential(id="default", encrypted_access_token=b"sealed", instagram_account_id="1789", username="airoboticworld"))
    db.commit()
    monkeypatch.setattr(oauth, "decrypt_token", lambda encrypted: "mock-token")
    response = httpx.Response(400, json={"error": {"type": "OAuthException", "code": 190, "message": "Invalid OAuth access token."}})
    error = httpx.HTTPStatusError("bad token", request=httpx.Request("GET", "https://graph.facebook.com"), response=response)
    monkeypatch.setattr(oauth, "assigned_instagram_accounts", lambda config, token: (_ for _ in ()).throw(error))
    status = routes.status(db)
    assert status["needs_reconnect"] is True and status["connected"] is False


def test_token_exchange_logs_only_whitelisted_meta_error_fields(monkeypatch, caplog):
    from app.services import instagram_oauth as oauth
    monkeypatch.setattr(oauth, "record_oauth_event", lambda *args, **kwargs: None)

    raw_response = {
        "error": {
            "type": "OAuthException",
            "code": 100,
            "error_subcode": 36008,
            "fbtrace_id": "trace-abc-123",
            "message": "private message must never be logged",
            "access_token": "private-access-token",
        }
    }
    request = httpx.Request(
        "GET",
        "https://graph.facebook.com/v27.0/oauth/access_token?client_secret=private-secret&code=private-code",
    )
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: httpx.Response(400, json=raw_response, request=request))
    config = oauth.MetaConfig("private-app-id", "private-secret", "https://example.test/callback", "config-id", "https://www.facebook.com", "https://graph.facebook.com", "v27.0", None)

    with caplog.at_level("WARNING", logger="app.services.instagram_oauth"), pytest.raises(httpx.HTTPStatusError):
        oauth.exchange_code(config, "private-code")

    import json
    payload = json.loads(caplog.records[-1].getMessage())
    assert payload == {
        "event": "meta_token_exchange_failed",
        "http_status": 400,
        "error_type": "OAuthException",
        "error_code": 100,
        "error_subcode": 36008,
        "fbtrace_id": "trace-abc-123",
    }
    assert set(payload) == {"event", "http_status", "error_type", "error_code", "error_subcode", "fbtrace_id"}
    for secret in ("private message", "private-access-token", "private-secret", "private-code", "graph.facebook.com"):
        assert secret not in caplog.text
