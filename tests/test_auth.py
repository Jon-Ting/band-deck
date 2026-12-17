"""Focused tests for optional HTTP Basic password protection."""

import base64

import pytest
from flask import Flask, jsonify

from src.auth import init_auth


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
    for headers in bad_headers:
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
