"""Authentication routes: local login/register, logout, and Google OAuth 2.0 flow."""

from __future__ import annotations

import functools
import re
import secrets
from typing import Any, Callable

import requests
from authlib.integrations.base_client.errors import OAuthError
from authlib.integrations.flask_client import OAuth
from flask import (
    Blueprint,
    Flask,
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
GOOGLE_API_BASE_URL = "https://openidconnect.googleapis.com/v1/"
GOOGLE_DISCOVERY_URL = "https://accounts.google.com/.well-known/openid-configuration"


class GoogleAccountConflict(Exception):
    """Raised when a verified Google email is already linked to another Google ID."""


def init_google_oauth(app: Flask) -> None:
    """Register an app-scoped Authlib client for Google's OAuth 2.0 endpoints."""
    oauth = OAuth()
    oauth.init_app(app)
    oauth.register(
        name="google",
        client_id=app.config.get("GOOGLE_CLIENT_ID", ""),
        client_secret=app.config.get("GOOGLE_CLIENT_SECRET", ""),
        authorize_url=GOOGLE_AUTH_URL,
        access_token_url=GOOGLE_TOKEN_URL,
        api_base_url=GOOGLE_API_BASE_URL,
        server_metadata_url=GOOGLE_DISCOVERY_URL,
        client_kwargs={"scope": "openid email profile"},
    )
    app.extensions["google_oauth"] = oauth


def _read_google_oauth_settings() -> tuple[str, str, str]:
    """Return OAuth credentials loaded from the environment or local .env file."""
    client_id = str(current_app.config.get("GOOGLE_CLIENT_ID") or "").strip()
    client_secret = str(current_app.config.get("GOOGLE_CLIENT_SECRET") or "").strip()
    redirect_uri = str(current_app.config.get("GOOGLE_REDIRECT_URI") or "").strip()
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
    return bool(target) and target.startswith("/") and not target.startswith("//") and "\\" not in target


def _upsert_google_user(google_sub: str, email: str, full_name: str, avatar_url: str = "") -> tuple[int, bool]:
    """Find or create a Google user without replacing an existing password."""
    db = get_db()
    normalized_email = email.strip().lower()
    existing_google_user = db.execute(
        "SELECT id FROM Users WHERE google_sub = ?", (google_sub,)
    ).fetchone()
    if existing_google_user is not None:
        db.execute(
            """
            UPDATE Users
            SET avatar_url = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (avatar_url, existing_google_user["id"]),
        )
        db.commit()
        return int(existing_google_user["id"]), False

    existing_email_user = db.execute(
        "SELECT id, google_sub FROM Users WHERE email = ?", (normalized_email,)
    ).fetchone()
    if existing_email_user is not None:
        if existing_email_user["google_sub"] not in (None, google_sub):
            raise GoogleAccountConflict
        db.execute(
            """
            UPDATE Users
            SET google_sub = ?, auth_provider = 'google', avatar_url = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (google_sub, avatar_url, existing_email_user["id"]),
        )
        db.commit()
        return int(existing_email_user["id"]), False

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
    """Start Google OAuth when configured; otherwise show the setup instructions."""
    next_url = request.args.get("next") or ""
    intent = request.args.get("intent", "login")
    session.pop("oauth_next", None)
    if _is_safe_next_url(next_url):
        session["oauth_next"] = next_url

    client_id, client_secret, _ = _read_google_oauth_settings()
    if not client_id or not client_secret:
        session.pop("oauth_next", None)
        flash(
            "Real Google Sign-In requires your GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env.",
            "warning",
        )
        target = "auth.register" if intent == "register" else "auth.login"
        return redirect(url_for(target, google_setup="1"))

    google = current_app.extensions["google_oauth"].create_client("google")
    return google.authorize_redirect(_google_redirect_uri(), prompt="select_account")


@auth_bp.route("/auth/google/callback", methods=["GET"])
def google_callback() -> Any:
    """Exchange Google's authorization code, fetch its profile, and sign in."""
    next_url = session.pop("oauth_next", None)
    google = current_app.extensions["google_oauth"].create_client("google")
    try:
        google.authorize_access_token(timeout=10)
        response = google.get("userinfo", timeout=10)
        response.raise_for_status()
        userinfo = response.json()
    except OAuthError as exc:
        if exc.error == "invalid_client":
            current_app.logger.warning("Google OAuth rejected the configured client credentials.")
            flash(
                "Google rejected these OAuth credentials. Confirm the Client ID and Client Secret belong to the same Web application client.",
                "danger",
            )
        elif exc.error == "invalid_grant":
            current_app.logger.warning("Google OAuth rejected the authorization code.")
            flash(
                "Google rejected the authorization code. Try again and confirm the callback URL exactly matches the Google client settings.",
                "danger",
            )
        else:
            current_app.logger.info("Google OAuth authorization was rejected or cancelled.")
            flash("Google sign-in could not be completed. Please try again.", "warning")
        return redirect(url_for("auth.login"))
    except requests.RequestException:
        current_app.logger.exception("Google user profile request failed.")
        flash("Could not retrieve your Google profile. Please try again.", "danger")
        return redirect(url_for("auth.login"))
    except ValueError:
        current_app.logger.warning("Google returned an invalid user profile response.")
        flash("Google returned an invalid profile. Please try again.", "danger")
        return redirect(url_for("auth.login"))

    if not isinstance(userinfo, dict):
        flash("Google returned an invalid profile. Please try again.", "danger")
        return redirect(url_for("auth.login"))
    email = userinfo.get("email")
    google_sub = userinfo.get("sub")
    if not isinstance(email, str) or not email.strip() or not isinstance(google_sub, str) or not google_sub:
        flash("Google did not return a verified email profile.", "danger")
        return redirect(url_for("auth.login"))
    if userinfo.get("email_verified") is not True:
        flash("Your Google email address must be verified before signing in.", "danger")
        return redirect(url_for("auth.login"))

    full_name = userinfo.get("name")
    avatar_url = userinfo.get("picture")
    try:
        user_id, is_new = _upsert_google_user(
            google_sub=google_sub,
            email=email,
            full_name=full_name.strip() if isinstance(full_name, str) and full_name.strip() else email.split("@")[0],
            avatar_url=avatar_url if isinstance(avatar_url, str) else "",
        )
    except GoogleAccountConflict:
        flash(
            "This email is already linked to a different Google account. Sign in with the linked account or your password.",
            "danger",
        )
        return redirect(url_for("auth.login"))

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
