from flask import Blueprint, jsonify

from app.db import query_one

api_bp = Blueprint("api", __name__)


# --- Health check: confirms the app is up and can reach MySQL ---
@api_bp.route("/health")
def health():
    try:
        query_one("SELECT 1 AS ok")
        return jsonify(status="ok", database="connected")
    except Exception as e:
        return jsonify(status="degraded", database="unreachable", error=str(e)), 503
