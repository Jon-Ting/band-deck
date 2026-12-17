"""Tests for the donation appeal configuration and /api/support endpoint."""

from flask import Flask

from src.routes.api import api_bp
from src.utils.support import (
    DEFAULT_BUTTON_LABEL,
    DEFAULT_DONATE_URL,
    MAX_COST_NOTE_LENGTH,
    get_support_status,
)


def make_client() -> Flask:
    app = Flask(__name__)
    app.register_blueprint(api_bp, url_prefix="/api")
    return app


class TestSupportStatus:
    """Focused tests for get_support_status."""

    def test_default_appeal_uses_ko_fi_url(self, monkeypatch):
        monkeypatch.delenv("BAND_DECK_DONATE_URL", raising=False)
        monkeypatch.delenv("BAND_DECK_DONATE_LABEL", raising=False)
        monkeypatch.delenv("BAND_DECK_COST_NOTE", raising=False)

        status = get_support_status()

        assert status == {
            "enabled": True,
            "url": "https://ko-fi.com/jonting",
            "button_label": DEFAULT_BUTTON_LABEL,
            "cost_note": "",
        }
        assert DEFAULT_DONATE_URL == "https://ko-fi.com/jonting"

    def test_empty_url_disables_appeal(self, monkeypatch):
        monkeypatch.setenv("BAND_DECK_DONATE_URL", "")
        monkeypatch.delenv("BAND_DECK_DONATE_LABEL", raising=False)
        monkeypatch.delenv("BAND_DECK_COST_NOTE", raising=False)

        status = get_support_status()

        assert status["enabled"] is False
        assert status["url"] == ""

    def test_valid_https_url_enables_appeal(self, monkeypatch):
        monkeypatch.setenv("BAND_DECK_DONATE_URL", "https://ko-fi.com/banddeck")
        monkeypatch.setenv("BAND_DECK_DONATE_LABEL", "Buy us a coffee")
        monkeypatch.setenv("BAND_DECK_COST_NOTE", "about $5 per month for hosting")

        status = get_support_status()

        assert status["enabled"] is True
        assert status["url"] == "https://ko-fi.com/banddeck"
        assert status["button_label"] == "Buy us a coffee"
        assert status["cost_note"] == "about $5 per month for hosting"

    def test_unsafe_or_invalid_urls_disable_appeal(self, monkeypatch):
        bad_urls = (
            "javascript:alert(1)",
            "ftp://example.com/donate",
            "not a url",
            "https://",
            "http://[bad",
            "https://example.com:bad",
            "https://example.com:99999/donate",
            "https://user@:80",
        )
        for bad_url in bad_urls:
            monkeypatch.setenv("BAND_DECK_DONATE_URL", bad_url)

            status = get_support_status()

            assert status["enabled"] is False, bad_url
            assert status["url"] == "", bad_url

    def test_url_with_port_is_accepted(self, monkeypatch):
        monkeypatch.setenv("BAND_DECK_DONATE_URL", "https://example.com:8443/donate")
        monkeypatch.delenv("BAND_DECK_DONATE_LABEL", raising=False)
        monkeypatch.delenv("BAND_DECK_COST_NOTE", raising=False)

        status = get_support_status()

        assert status["enabled"] is True
        assert status["url"] == "https://example.com:8443/donate"

    def test_whitespace_is_trimmed_and_fields_are_capped(self, monkeypatch):
        monkeypatch.setenv("BAND_DECK_DONATE_URL", "  https://example.com/donate  ")
        monkeypatch.setenv("BAND_DECK_DONATE_LABEL", "  Give  ")
        monkeypatch.setenv("BAND_DECK_COST_NOTE", "x" * 400)

        status = get_support_status()

        assert status["enabled"] is True
        assert status["url"] == "https://example.com/donate"
        assert status["button_label"] == "Give"
        assert len(status["cost_note"]) == MAX_COST_NOTE_LENGTH


class TestSupportEndpoint:
    """Focused tests for GET /api/support."""

    def test_support_endpoint_returns_config(self, monkeypatch):
        monkeypatch.setenv("BAND_DECK_DONATE_URL", "https://example.com/support")
        monkeypatch.delenv("BAND_DECK_COST_NOTE", raising=False)

        response = make_client().test_client().get("/api/support")

        assert response.status_code == 200
        body = response.get_json()
        assert body["enabled"] is True
        assert body["url"] == "https://example.com/support"
        assert body["cost_note"] == ""

    def test_support_endpoint_uses_default_url(self, monkeypatch):
        monkeypatch.delenv("BAND_DECK_DONATE_URL", raising=False)
        monkeypatch.delenv("BAND_DECK_DONATE_LABEL", raising=False)
        monkeypatch.delenv("BAND_DECK_COST_NOTE", raising=False)

        response = make_client().test_client().get("/api/support")

        assert response.status_code == 200
        body = response.get_json()
        assert body["enabled"] is True
        assert body["url"] == "https://ko-fi.com/jonting"

    def test_support_endpoint_is_disabled_by_empty_url(self, monkeypatch):
        monkeypatch.setenv("BAND_DECK_DONATE_URL", "")

        response = make_client().test_client().get("/api/support")

        assert response.status_code == 200
        body = response.get_json()
        assert body["enabled"] is False
        assert body["url"] == ""
