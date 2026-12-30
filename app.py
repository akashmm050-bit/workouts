"""Application factory and entry point for FitRule AI — Workout Recommender."""

from __future__ import annotations

import os
from typing import Any

from flask import Flask, g, jsonify, render_template, request
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from database.db import init_app_db
from routes import api_bp, auth_bp, page_bp
from routes.auth_routes import init_google_oauth, load_logged_in_user


def create_app(config_class: type[Config] = Config, seed: bool = True) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    app.config.from_object(config_class)
    app.config["TEMPLATES_AUTO_RELOAD"] = True
    # Trust X-Forwarded-* headers behind cloud HTTPS reverse proxies (Render, Railway, etc.)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    init_google_oauth(app)
    init_app_db(app, seed=seed)

    @app.before_request
    def before_request() -> None:
        load_logged_in_user()

    @app.after_request
    def add_no_cache_headers(response: Any) -> Any:
        if response.mimetype == "text/html":
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
        return response

    @app.context_processor
    def inject_globals() -> dict[str, Any]:
        return {"current_user": g.get("user")}

    app.register_blueprint(auth_bp)
    app.register_blueprint(page_bp)
    app.register_blueprint(api_bp)

    @app.errorhandler(404)
    def not_found(_error: Any) -> Any:
        if request.path.startswith("/api/"):
            return jsonify({"error": "Endpoint not found."}), 404
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(_error: Any) -> Any:
        if request.path.startswith("/api/"):
            return jsonify({"error": "An unexpected server error occurred."}), 500
        return render_template("errors/500.html"), 500

    return app


app = create_app()

if __name__ == "__main__":
    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("PORT") or os.environ.get("FLASK_PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    print(f"Starting FitRule AI on http://{host}:{port}")
    app.run(host=host, port=port, debug=debug)
