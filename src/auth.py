"""Simple HTTP Basic password protection for public deployments."""

from __future__ import annotations

import base64
import binascii
import hmac
import os
from typing import Iterable

from flask import Flask, Response, jsonify, request

USERNAME_ENV_VAR = "BAND_DECK_USERNAME"
PASSWORD_ENV_VAR = "BAND_DECK_PASSWORD"
REQUIRE_AUTH_ENV_VAR = "BAND_DECK_REQUIRE_AUTH"
DEFAULT_USERNAME = "band"


def _env_flag(name: str) -> bool:
    """Return whether an environment variable holds a true-like value."""
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _auth_settings() -> tuple[str, str] | None:
    """Return the configured username and password, or ``None`` if unset."""
    password = os.environ.get(PASSWORD_ENV_VAR, "")
    if not password.strip():
        return None
    username = os.environ.get(USERNAME_ENV_VAR, "").strip() or DEFAULT_USERNAME
    return username, password


def _is_authorized(
    authorization_header: str | None, username: str, password: str
) -> bool:
    """Check an ``Authorization`` header with constant-time comparisons."""
    if not authorization_header:
        return False
    scheme, _, encoded = authorization_header.partition(" ")
    if scheme.lower() != "basic" or not encoded.strip():
        return False
    try:
        decoded = base64.b64decode(encoded.strip(), validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return False
    supplied_username, separator, supplied_password = decoded.partition(":")
    if not separator:
        return False
    username_ok = hmac.compare_digest(
        supplied_username.encode("utf-8"), username.encode("utf-8")
    )
    password_ok = hmac.compare_digest(
        supplied_password.encode("utf-8"), password.encode("utf-8")
    )
    return username_ok and password_ok


def init_auth(app: Flask, public_paths: Iterable[str] = ()) -> None:
    """Protect every route except ``public_paths`` with HTTP Basic auth.

    Auth is enabled when ``BAND_DECK_PASSWORD`` is set. If it is missing and
    ``BAND_DECK_REQUIRE_AUTH`` is true (the Docker default), startup fails so
    a public deployment cannot run without a password.
    """
    public_path_set = frozenset(public_paths)
    settings = _auth_settings()
    if settings is None:
        if _env_flag(REQUIRE_AUTH_ENV_VAR):
            raise RuntimeError(
                f"{PASSWORD_ENV_VAR} must be set when {REQUIRE_AUTH_ENV_VAR} is on."
            )
        app.logger.warning(
            "%s is not set; password protection is off.", PASSWORD_ENV_VAR
        )
        return

    username, password = settings

    @app.before_request
    def _require_basic_auth():
        if request.path in public_path_set:
            return None
        if _is_authorized(request.headers.get("Authorization"), username, password):
            return None
        if request.path.startswith("/api/"):
            response = jsonify({"error": "Authentication required"})
        else:
            response = Response("Authentication required", mimetype="text/plain")
        response.status_code = 401
        response.headers["WWW-Authenticate"] = 'Basic realm="Band-Deck", charset="UTF-8"'
        return response
