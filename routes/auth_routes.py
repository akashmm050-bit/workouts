"""Authentication routes: local login/register, logout, and Google OAuth 2.0 flow."""

from __future__ import annotations

import functools
import json
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from flask import (
    Blueprint,
    current_app,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import get_db

auth_bp = Blueprint("auth", __name__)

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


def _read_google_oauth_settings() -> tuple[str, str, str]:
    """Read Google OAuth credentials from config/env, reloading .env if newly added."""
    client_id = str(current_app.config.get("GOOGLE_CLIENT_ID") or "").strip()
    client_secret = str(current_app.config.get("GOOGLE_CLIENT_SECRET") or "").strip()
    redirect_uri = str(current_app.config.get("GOOGLE_REDIRECT_URI") or "").strip()

    if (not client_id or not client_secret) and not current_app.config.get("TESTING"):
        from config import BASE_DIR

        env_file = BASE_DIR / ".env"
        if env_file.exists():
            parsed: dict[str, str] = {}
            for raw_line in env_file.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                parsed[k.strip()] = v.strip().strip('"').strip("'")
            client_id = client_id or parsed.get("GOOGLE_CLIENT_ID", "").strip()
            client_secret = client_secret or parsed.get("GOOGLE_CLIENT_SECRET", "").strip()
            redirect_uri = redirect_uri or parsed.get("GOOGLE_REDIRECT_URI", "").strip()

    return client_id, client_secret, redirect_uri


def is_google_oauth_configured() -> bool:
    """Return True when real Google OAuth client credentials are configured."""
    client_id, client_secret, _ = _read_google_oauth_settings()
    return bool(client_id and client_secret)


def _google_origin() -> str:
    return request.host_url.rstrip("/")


def _google_redirect_uri() -> str:
    _, _, configured = _read_google_oauth_settings()
    if configured:
        return configured
    return url_for("auth.google_callback", _external=True)


def load_logged_in_user() -> None:
    """Attach the authenticated user row (if any) to flask.g."""
    user_id = session.get("user_id")
    if user_id is None:
        g.user = None
        return
    db = get_db()
    user = db.execute(
        """
        SELECT id, full_name, email, role, auth_provider, avatar_url, created_at
        FROM Users WHERE id = ?
        """,
        (user_id,),
    ).fetchone()
    g.user = dict(user) if user else None
    if g.user is None:
        session.clear()


def login_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Redirect anonymous users to login page (or return 401 for API requests)."""

    @functools.wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if g.user is None:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required. Please log in."}), 401
            flash("Please log in to access this page.", "info")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def _is_safe_next_url(target: str | None) -> bool:
    return bool(target) and target.startswith("/") and not target.startswith("//")


def _upsert_google_user(google_sub: str, email: str, full_name: str, avatar_url: str = "") -> tuple[int, bool]:
    """Find or create a Google-authenticated account. Returns (user_id, is_new)."""
    db = get_db()
    normalized_email = email.strip().lower()
    existing = db.execute(
        "SELECT id, auth_provider FROM Users WHERE google_sub = ? OR email = ?",
        (google_sub, normalized_email),
    ).fetchone()

    if existing is not None:
        db.execute(
            """
            UPDATE Users
            SET google_sub = ?, auth_provider = 'google', avatar_url = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (google_sub, avatar_url, existing["id"]),
        )
        db.commit()
        return int(existing["id"]), False

    random_pw = generate_password_hash(secrets.token_urlsafe(32))
    cur = db.execute(
        """
        INSERT INTO Users (full_name, email, password_hash, role, auth_provider, google_sub, avatar_url)
        VALUES (?, ?, ?, 'user', 'google', ?, ?)
        """,
        (full_name.strip() or normalized_email.split("@")[0], normalized_email, random_pw, google_sub, avatar_url),
    )
    db.commit()
    return int(cur.lastrowid), True


@auth_bp.route("/register", methods=["GET", "POST"])
def register() -> Any:
    if g.user is not None:
        return redirect(url_for("page.dashboard"))

    errors: list[str] = []
    form_data = {"full_name": "", "email": ""}
    next_url = request.args.get("next") or request.form.get("next") or ""

    if request.method == "POST":
        full_name = str(request.form.get("full_name", "")).strip()
        email = str(request.form.get("email", "")).strip().lower()
        password = str(request.form.get("password", ""))
        confirm_password = str(request.form.get("confirm_password", ""))
        form_data = {"full_name": full_name, "email": email}

        if len(full_name) < 2:
            errors.append("Full name must be at least 2 characters.")
        if not EMAIL_REGEX.match(email):
            errors.append("Please enter a valid email address.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters long.")
        if password != confirm_password:
            errors.append("Passwords do not match.")

        if not errors:
            db = get_db()
            existing = db.execute(
                "SELECT id FROM Users WHERE email = ?", (email,)
            ).fetchone()
            if existing is not None:
                errors.append("An account with this email already exists. Please log in.")
            else:
                cur = db.execute(
                    """
                    INSERT INTO Users (full_name, email, password_hash, role, auth_provider)
                    VALUES (?, ?, ?, 'user', 'local')
                    """,
                    (full_name, email, generate_password_hash(password)),
                )
                db.commit()
                session.clear()
                session["user_id"] = cur.lastrowid
                flash("Welcome to FitRule AI! Complete your fitness profile to generate your first AI workout plan.", "success")
                return redirect(url_for("page.profile"))

    return render_template(
        "auth/register.html",
        errors=errors,
        form_data=form_data,
        next_url=next_url,
        google_configured=is_google_oauth_configured(),
        google_origin=_google_origin(),
        google_redirect_uri=_google_redirect_uri(),
    )


@auth_bp.route("/login", methods=["GET", "POST"])
def login() -> Any:
    if g.user is not None:
        return redirect(url_for("page.dashboard"))

    error: str | None = None
    email = ""
    next_url = request.args.get("next") or request.form.get("next") or ""

    if request.method == "POST":
        email = str(request.form.get("email", "")).strip().lower()
        password = str(request.form.get("password", ""))

        db = get_db()
        user = db.execute(
            "SELECT * FROM Users WHERE email = ?", (email,)
        ).fetchone()

        if user is None or not check_password_hash(user["password_hash"], password):
            error = "Invalid email or password. Please try again."
        else:
            session.clear()
            session["user_id"] = user["id"]
            flash(f"Welcome back, {user['full_name'].split()[0]}!", "success")
            if _is_safe_next_url(next_url):
                return redirect(next_url)
            return redirect(url_for("page.dashboard"))

    return render_template(
        "auth/login.html",
        error=error,
        email=email,
        next_url=next_url,
        google_configured=is_google_oauth_configured(),
        google_origin=_google_origin(),
        google_redirect_uri=_google_redirect_uri(),
    )


@auth_bp.route("/auth/google", methods=["GET"])
def google_login() -> Any:
    """Start real Google OAuth 2.0 flow when configured; otherwise redirect to setup notice."""
    next_url = request.args.get("next") or ""
    intent = request.args.get("intent", "login")
    if _is_safe_next_url(next_url):
        session["oauth_next"] = next_url
    session["oauth_intent"] = "register" if intent == "register" else "login"

    client_id, client_secret, _ = _read_google_oauth_settings()
    if not client_id or not client_secret:
        flash(
            "Real Google Sign-In requires your GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env.",
            "warning",
        )
        target = "auth.register" if intent == "register" else "auth.login"
        return redirect(url_for(target, google_setup="1"))

    state = secrets.token_urlsafe(24)
    session["oauth_state"] = state
    params = {
        "client_id": client_id,
        "redirect_uri": _google_redirect_uri(),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    }
    return redirect(f"{GOOGLE_AUTH_URL}?{urllib.parse.urlencode(params)}")


@auth_bp.route("/auth/google/callback", methods=["GET"])
def google_callback() -> Any:
    """Complete Google OAuth 2.0 authorization code exchange and sign in/register user."""
    error = request.args.get("error")
    if error:
        flash(f"Google sign-in was cancelled or denied ({error}).", "warning")
        return redirect(url_for("auth.login"))

    code = request.args.get("code", "")
    state = request.args.get("state", "")
    expected_state = session.pop("oauth_state", None)
    if not expected_state or state != expected_state or not code:
        flash("Invalid Google OAuth session state. Please try again.", "danger")
        return redirect(url_for("auth.login"))

    client_id, client_secret, _ = _read_google_oauth_settings()
    token_payload = urllib.parse.urlencode(
        {
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": _google_redirect_uri(),
            "grant_type": "authorization_code",
        }
    ).encode("utf-8")

    try:
        req = urllib.request.Request(
            GOOGLE_TOKEN_URL,
            data=token_payload,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            tokens = json.loads(resp.read().decode("utf-8"))

        access_token = tokens.get("access_token", "")
        if not access_token:
            raise ValueError("Missing access token in Google response.")

        user_req = urllib.request.Request(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        with urllib.request.urlopen(user_req, timeout=12) as resp:
            userinfo = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, ValueError, KeyError, json.JSONDecodeError) as exc:
        flash(f"Could not complete Google authentication: {exc}", "danger")
        return redirect(url_for("auth.login"))

    if not userinfo.get("email") or not userinfo.get("sub"):
        flash("Google did not return a verified email profile.", "danger")
        return redirect(url_for("auth.login"))
    if userinfo.get("email_verified") is False:
        flash("Your Google email address must be verified before signing in.", "danger")
        return redirect(url_for("auth.login"))

    user_id, is_new = _upsert_google_user(
        google_sub=str(userinfo["sub"]),
        email=str(userinfo["email"]),
        full_name=str(userinfo.get("name") or userinfo["email"].split("@")[0]),
        avatar_url=str(userinfo.get("picture") or ""),
    )
    next_url = session.pop("oauth_next", None)
    session.pop("oauth_intent", None)
    session.clear()
    session["user_id"] = user_id

    if is_new:
        flash("Google account connected! Complete your fitness profile to auto-build your workout plan.", "success")
        return redirect(url_for("page.profile"))
    flash("Signed in with Google successfully!", "success")
    if _is_safe_next_url(next_url):
        return redirect(next_url)
    return redirect(url_for("page.dashboard"))


@auth_bp.route("/logout", methods=["GET", "POST"])
def logout() -> Any:
    session.clear()
    flash("You have been signed out safely.", "info")
    return redirect(url_for("page.home"))
