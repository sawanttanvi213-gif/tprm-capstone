from flask import Blueprint, jsonify, render_template, request

from app.auth import RISK_MANAGER, restrict_blueprint
from app.db import execute, query_all

third_parties_bp = Blueprint("third_parties", __name__)
restrict_blueprint(third_parties_bp, RISK_MANAGER)


# --- Third Parties page ---
@third_parties_bp.route("/")
def list_third_parties():
    return render_template("third_parties/list.html")


# --- Read third parties (R in CRUD) ---
@third_parties_bp.route("/api", methods=["GET"])
def get_third_parties():
    rows = query_all(
        "SELECT third_party_id, name, category, contact_information, status "
        "FROM ThirdParty ORDER BY name"
    )
    return jsonify(rows)


# --- Create third party (C in CRUD) ---
@third_parties_bp.route("/api", methods=["POST"])
def add_third_party():
    if not request.is_json:
        return jsonify(error="Invalid submission"), 400

    data = request.get_json()
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify(error="name is required"), 400

    new_id = execute(
        "INSERT INTO ThirdParty (name, category, contact_information) VALUES (%s, %s, %s)",
        (name, data.get("category"), data.get("contact_information")),
    )
    return jsonify(message="Third party added", third_party_id=new_id), 201


# --- Delete third party (D in CRUD) ---
@third_parties_bp.route("/api/<int:third_party_id>", methods=["DELETE"])
def delete_third_party(third_party_id):
    execute("DELETE FROM ThirdParty WHERE third_party_id = %s", (third_party_id,))
    return jsonify(message="Third party deleted")
