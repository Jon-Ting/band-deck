"""Simple HTTP Basic password protection for public deployments."""

from __future__ import annotations

import base64
import binascii
import hmac
import math
import os
import threading
import time
from typing import Iterable

from flask import Flask, Response, jsonify, request

USERNAME_ENV_VAR = "BAND_DECK_USERNAME"
PASSWORD_ENV_VAR = "BAND_DECK_PASSWORD"
REQUIRE_AUTH_ENV_VAR = "BAND_DECK_REQUIRE_AUTH"
DEFAULT_USERNAME = "band"

MAX_FAILED_ATTEMPTS = 5
FAILURE_WINDOW_SECONDS = 300
LOCKOUT_SECONDS = 300
PRUNE_THRESHOLD = 128


def _env_flag(name: str) -> bool:
    """Return whether an environment variable holds a true-like value."""
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _now() -> float:
    """Return a monotonic timestamp in seconds."""
    return time.monotonic()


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


class LoginAttemptLimiter:
    """In-memory failed-login limiter for the single-worker deployment.

    State lives in this process and resets on restart. Each client key has a
    failure count inside a sliding window; reaching the limit locks the key
    for a fixed time.
    """

    def __init__(
        self,
        max_attempts: int = MAX_FAILED_ATTEMPTS,
        window_seconds: int = FAILURE_WINDOW_SECONDS,
        lockout_seconds: int = LOCKOUT_SECONDS,
    ) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.lockout_seconds = lockout_seconds
        self._lock = threading.Lock()
        self._entries: dict[str, dict[str, float]] = {}

    def retry_after(self, key: str) -> int:
        """Return seconds left in the lockout, or ``0`` when not locked out."""
        now = _now()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return 0
            remaining = entry["locked_until"] - now
            return max(0, math.ceil(remaining))

    def record_failure(self, key: str) -> int:
        """Record one failed attempt and return lockout seconds, or ``0``."""
        now = _now()
        with self._lock:
            if len(self._entries) >= PRUNE_THRESHOLD:
                self._prune(now)
            entry = self._entries.get(key)
            if entry is None or now - entry["window_start"] > self.window_seconds:
                entry = {"failures": 0.0, "window_start": now, "locked_until": 0.0}
                self._entries[key] = entry
            entry["failures"] += 1
            if entry["failures"] >= self.max_attempts:
                entry["locked_until"] = now + self.lockout_seconds
                entry["failures"] = 0.0
                entry["window_start"] = now
                return self.lockout_seconds
            return 0

    def reset(self, key: str) -> None:
        """Clear the failure state for a key after a successful login."""
        with self._lock:
            self._entries.pop(key, None)

    def _prune(self, now: float) -> None:
        stale = [
            key
            for key, entry in self._entries.items()
            if entry["locked_until"] <= now
            and now - entry["window_start"] > self.window_seconds
        ]
        for key in stale:
            del self._entries[key]


def _client_key() -> str:
    """Return a client identifier for lockout tracking.

    Behind a proxy such as Railway, use the rightmost ``X-Forwarded-For``
    entry: the proxy adds it after the client-supplied values.
    """
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        candidate = forwarded.split(",")[-1].strip()
        if candidate:
            return candidate
    return request.remote_addr or "unknown"


def _lockout_message(seconds: int) -> str:
    minutes = max(1, math.ceil(seconds / 60))
    unit = "minute" if minutes == 1 else "minutes"
    return f"Too many failed password attempts. Try again in {minutes} {unit}."


def _error_response(
    path: str, message: str, status: int, retry_after: int | None = None
) -> Response:
    if path.startswith("/api/"):
        response = jsonify({"error": message})
    else:
        response = Response(message, mimetype="text/plain")
    response.status_code = status
    if retry_after is not None:
        response.headers["Retry-After"] = str(retry_after)
    return response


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
    limiter = LoginAttemptLimiter()

    @app.before_request
    def _require_basic_auth():
        if request.path in public_path_set:
            return None
        client_key = _client_key()
        retry_after = limiter.retry_after(client_key)
        if retry_after:
            return _error_response(
                request.path,
                _lockout_message(retry_after),
                429,
                retry_after=retry_after,
            )
        if _is_authorized(request.headers.get("Authorization"), username, password):
            limiter.reset(client_key)
            return None
        locked_for = limiter.record_failure(client_key)
        if locked_for:
            return _error_response(
                request.path,
                _lockout_message(locked_for),
                429,
                retry_after=locked_for,
            )
        response = _error_response(request.path, "Authentication required", 401)
        response.headers["WWW-Authenticate"] = 'Basic realm="Band-Deck", charset="UTF-8"'
        return response
