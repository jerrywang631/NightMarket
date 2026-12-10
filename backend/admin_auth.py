"""
Token check for the admin API (/api/admin/*).

Every admin request must send the shared token from the ADMIN_TOKEN environment
variable as

    Authorization: Bearer <token>

The game's own routes (/api/v1/*, /audio-clips, /health, ...) are not affected.

When no token is configured the admin API is closed (503), so a deployment that
forgets ADMIN_TOKEN does not expose it. Only a local run (python main.py) may
leave it open, and it says so at startup.
"""

import hmac
import os

from flask import jsonify, request

ADMIN_PREFIX = "/api/admin/"


def admin_token_from_env():
    return (os.environ.get("ADMIN_TOKEN") or "").strip() or None


def install_admin_auth(app, token=None, allow_open=False):
    """Register a before_request check on app. token overrides ADMIN_TOKEN."""
    token = token or admin_token_from_env()
    if token:
        print("[INFO] Admin API requires a token (ADMIN_TOKEN).")
    elif allow_open:
        print("[WARNING] ADMIN_TOKEN is not set: the admin API is open. Local use only.")
    else:
        print("[WARNING] ADMIN_TOKEN is not set: the admin API is disabled.")

    @app.before_request
    def check_admin_token():
        if not request.path.startswith(ADMIN_PREFIX):
            return None
        if request.method == "OPTIONS":
            return None  # CORS preflight carries no credentials
        if not token:
            if allow_open:
                return None
            return jsonify({
                "status": "error",
                "message": "Admin API is disabled: ADMIN_TOKEN is not set on the server.",
            }), 503

        sent = request.headers.get("Authorization", "")
        scheme, _, value = sent.partition(" ")
        if scheme.lower() != "bearer" or not hmac.compare_digest(
                value.strip().encode(), token.encode()):
            return jsonify({"status": "error", "message": "Admin token missing or wrong."}), 401
        return None
