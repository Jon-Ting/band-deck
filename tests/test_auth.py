"""Focused tests for optional HTTP Basic password protection."""

import base64

import pytest
from flask import Flask, jsonify

import src.auth as auth_module
from src.auth import MAX_FAILED_ATTEMPTS, init_auth


def _basic(username: str, password: str) -> str:
    token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
    return f"Basic {token}"


def _make_app(
    monkeypatch,
    *,
    password: str | None = None,
    username: str | None = None,
    require_auth: str | None = None,
) -> Flask:
    for name in ("BAND_DECK_PASSWORD", "BAND_DECK_USERNAME", "BAND_DECK_REQUIRE_AUTH"):
        monkeypatch.delenv(name, raising=False)
    if password is not None:
        monkeypatch.setenv("BAND_DECK_PASSWORD", password)
    if username is not None:
        monkeypatch.setenv("BAND_DECK_USERNAME", username)
    if require_auth is not None:
        monkeypatch.setenv("BAND_DECK_REQUIRE_AUTH", require_auth)

    app = Flask(__name__)

    @app.route("/")
    def index():
        return "home"

    @app.route("/healthz")
    def healthz():
        return jsonify({"status": "ok"})

    @app.route("/api/data")
    def api_data():
        return jsonify({"ok": True})

    init_auth(app, public_paths={"/healthz"})
    return app


def test_without_password_local_requests_stay_open(monkeypatch):
    client = _make_app(monkeypatch).test_client()

    assert client.get("/").status_code == 200
    assert client.get("/api/data").status_code == 200


def test_password_protects_pages_api_and_static_paths(monkeypatch):
    client = _make_app(monkeypatch, password="secret").test_client()

    for path in ("/", "/api/data", "/static/css/style.css"):
        response = client.get(path)
        assert response.status_code == 401
        assert "Basic realm=" in response.headers["WWW-Authenticate"]

    assert client.get("/api/data").get_json() == {"error": "Authentication required"}
    assert client.get("/healthz").status_code == 200


def test_valid_credentials_pass_and_bad_ones_fail(monkeypatch):
    client = _make_app(monkeypatch, password="secret").test_client()

    good = {"Authorization": _basic("band", "secret")}
    assert client.get("/", headers=good).status_code == 200
    assert client.get("/api/data", headers=good).status_code == 200

    bad_headers = [
        {"Authorization": _basic("band", "wrong")},
        {"Authorization": _basic("other", "secret")},
        {"Authorization": "Basic !!!not-base64"},
        {"Authorization": "Basic " + base64.b64encode(b"band").decode("ascii")},
        {"Authorization": "Bearer some-token"},
    ]
    for index, headers in enumerate(bad_headers):
        headers = {**headers, "X-Forwarded-For": f"203.0.113.{index + 1}"}
        assert client.get("/", headers=headers).status_code == 401


def test_custom_username_and_colon_in_password(monkeypatch):
    client = _make_app(
        monkeypatch, username="choir", password="part:two"
    ).test_client()

    good = {"Authorization": _basic("choir", "part:two")}
    assert client.get("/api/data", headers=good).status_code == 200
    assert client.get(
        "/api/data", headers={"Authorization": _basic("band", "part:two")}
    ).status_code == 401


def test_require_auth_without_password_stops_startup(monkeypatch):
    with pytest.raises(RuntimeError, match="BAND_DECK_PASSWORD"):
        _make_app(monkeypatch, require_auth="1")


def test_failed_attempts_lock_out_client_with_clear_message(monkeypatch):
    client = _make_app(monkeypatch, password="secret").test_client()
    bad = {"Authorization": _basic("band", "wrong")}

    for _ in range(MAX_FAILED_ATTEMPTS - 1):
        assert client.get("/", headers=bad).status_code == 401

    locked = client.get("/", headers=bad)
    assert locked.status_code == 429
    assert locked.headers["Retry-After"] == "300"
    assert b"Too many failed password attempts" in locked.data
    assert b"Try again in 5 minutes" in locked.data

    # Even the right password waits until the lockout ends.
    good = {"Authorization": _basic("band", "secret")}
    assert client.get("/", headers=good).status_code == 429


def test_api_lockout_returns_json_error(monkeypatch):
    client = _make_app(monkeypatch, password="secret").test_client()
    bad = {"Authorization": _basic("band", "wrong")}

    for _ in range(MAX_FAILED_ATTEMPTS):
        response = client.get("/api/data", headers=bad)

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "300"
    assert response.get_json() == {
        "error": "Too many failed password attempts. Try again in 5 minutes."
    }


def test_lockout_ends_and_success_resets_failures(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(auth_module, "_now", lambda: now[0])
    client = _make_app(monkeypatch, password="secret").test_client()
    bad = {"Authorization": _basic("band", "wrong")}
    good = {"Authorization": _basic("band", "secret")}

    for _ in range(MAX_FAILED_ATTEMPTS - 1):
        assert client.get("/", headers=bad).status_code == 401
    assert client.get("/", headers=bad).status_code == 429
    assert client.get("/", headers=good).status_code == 429

    now[0] += auth_module.LOCKOUT_SECONDS
    assert client.get("/", headers=good).status_code == 200

    for _ in range(MAX_FAILED_ATTEMPTS - 1):
        assert client.get("/", headers=bad).status_code == 401
    assert client.get("/", headers=good).status_code == 200
    assert client.get("/", headers=bad).status_code == 401


def test_lockout_is_tracked_per_client_ip(monkeypatch):
    client = _make_app(monkeypatch, password="secret").test_client()
    bad = {"Authorization": _basic("band", "wrong")}
    good = {"Authorization": _basic("band", "secret")}

    for _ in range(MAX_FAILED_ATTEMPTS):
        client.get("/", headers={**bad, "X-Forwarded-For": "203.0.113.5"})

    locked = client.get(
        "/", headers={**good, "X-Forwarded-For": "203.0.113.5"}
    )
    assert locked.status_code == 429

    other = client.get("/", headers={**good, "X-Forwarded-For": "198.51.100.7"})
    assert other.status_code == 200
