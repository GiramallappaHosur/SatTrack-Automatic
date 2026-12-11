"""SatTrack - Satellite Component Inventory & Quality Management.

Run:  python app.py      then open  http://127.0.0.1:5001
"""
import os
import secrets
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from automation import start_automation
from database import close_db, init_db
from helpers import ApiError
from routes import alerts, auth, dispatch, inventory, quality

BASE_DIR = Path(__file__).parent


def load_secret_key():
    """Create a random secret key once and reuse it."""
    key_file = BASE_DIR / ".secret_key"
    if not key_file.exists():
        key_file.write_text(secrets.token_hex(32))
    return key_file.read_text().strip()


def create_app(database=None, demo=True):
    app = Flask(__name__)
    app.config.update(
        DATABASE=str(database or BASE_DIR / "sattrack.db"),
        SECRET_KEY=load_secret_key(),
        SESSION_COOKIE_SAMESITE="Strict",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_NAME="sattrack_auto",
        MAX_CONTENT_LENGTH=100_000,
    )
    init_db(app.config["DATABASE"], demo)
    app.teardown_appcontext(close_db)
    for module in (auth, inventory, quality, dispatch, alerts):
        app.register_blueprint(module.bp)

    @app.before_request
    def require_json_for_changes():
        # Blocks cross-site HTML form submissions
        if request.method == "POST" and not request.is_json:
            return jsonify(error="Requests must be JSON"), 415

    @app.errorhandler(ApiError)
    def handle_api_error(error):
        return jsonify(error=error.message), error.status

    @app.get("/")
    def home():
        return render_template("index.html")

    return app


if __name__ == "__main__":
    application = create_app()
    start_automation(application)
    application.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5001)), debug=False)
