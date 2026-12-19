"""Shared-password login (§5.8, W-CFG-4).

Every request without a valid session cookie is sent to ``/login``. The cookie
is Flask's signed session; the secret key is generated at start-up, so a restart
logs everyone out. The connection is plain HTTP inside the VPN (accepted, see
§5.8).
"""

from __future__ import annotations

import hmac
import secrets
from datetime import timedelta
from urllib.parse import urlsplit

from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.wrappers import Response

DEFAULT_PASSWORD = "gmos"
COOKIE_LIFETIME = timedelta(days=7)
_OPEN_ENDPOINTS = {"login", "static"}


def _safe_next(target: str | None) -> str:
    """Only allow local redirects after login."""
    if not target:
        return "/"
    parts = urlsplit(target)
    if (
        parts.scheme
        or parts.netloc
        or not target.startswith("/")
        or target.startswith("//")
    ):
        return "/"
    return target


def init_auth(app: Flask, password: str) -> None:
    app.secret_key = secrets.token_bytes(32)
    app.permanent_session_lifetime = COOKIE_LIFETIME
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_NAME"] = "gmos_webview"
    expected = password.encode("utf-8")

    @app.before_request
    def _require_login() -> Response | None:
        if request.endpoint in _OPEN_ENDPOINTS:
            return None
        if session.get("auth") is True:
            return None
        if request.path.startswith("/api/"):
            return Response("login required", status=401)
        return redirect(url_for("login", next=request.full_path.rstrip("?")))

    @app.route("/login", methods=["GET", "POST"])
    def login() -> Response | str:
        error = None
        next_url = _safe_next(request.values.get("next"))
        if request.method == "POST":
            given = request.form.get("password", "").encode("utf-8")
            if hmac.compare_digest(given, expected):
                session.clear()
                session.permanent = True
                session["auth"] = True
                return redirect(next_url)
            error = "Wrong password."
        return render_template("login.html", error=error, next_url=next_url)

    @app.route("/logout")
    def logout() -> Response:
        session.clear()
        return redirect(url_for("login"))
