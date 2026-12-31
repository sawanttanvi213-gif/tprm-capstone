from flask import Blueprint, jsonify, render_template, request
from flask_login import current_user

from app.auth import ADMIN, ROLES, hash_password, roles_required
from app.db import execute, query_all, query_one

users_bp = Blueprint("users", __name__)

MIN_PASSWORD_LENGTH = 8


# --- User Management page (Admin only) ---
@users_bp.route("/")
@roles_required(ADMIN)
def list_users():
    return render_template("users/list.html", roles=ROLES)


# --- Read users (R in CRUD) ---
@users_bp.route("/api", methods=["GET"])
@roles_required(ADMIN)
def get_users():
    rows = query_all(
        "SELECT user_id, name, email, role, status FROM User "
        "ORDER BY status, name"
    )
    return jsonify(rows)


# --- Add user (C in CRUD) ---
@users_bp.route("/api", methods=["POST"])
@roles_required(ADMIN)
def add_user():
    if not request.is_json:
        return jsonify(error="Invalid submission"), 400

    data = request.get_json()
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    role = (data.get("role") or "").strip()
    password = data.get("password") or ""

    if not name:
        return jsonify(error="Name is required"), 400
    if not email or "@" not in email:
        return jsonify(error="A valid email is required"), 400
    if role not in ROLES:
        return jsonify(error="Please select a role"), 400
    if len(password) < MIN_PASSWORD_LENGTH:
        return jsonify(error=f"Password must be at least {MIN_PASSWORD_LENGTH} characters"), 400
    if query_one("SELECT user_id FROM User WHERE email = %s", (email,)):
        return jsonify(error="A user with that email already exists"), 400

    new_id = execute(
        "INSERT INTO User (name, email, role, password_hash) VALUES (%s, %s, %s, %s)",
        (name, email, role, hash_password(password)),
    )
    return jsonify(message="User added", user_id=new_id), 201


# --- Remove / restore a user (U in CRUD) ---
# Users are deactivated rather than deleted, so their past responses,
# reviews, and comments keep pointing at a real person.
@users_bp.route("/api/<int:user_id>/status", methods=["POST"])
@roles_required(ADMIN)
def set_user_status(user_id):
    if not request.is_json:
        return jsonify(error="Invalid submission"), 400

    status = (request.get_json().get("status") or "").strip()
    if status not in ("Active", "Inactive"):
        return jsonify(error="Status must be Active or Inactive"), 400
    if user_id == current_user.id and status == "Inactive":
        return jsonify(error="You cannot remove your own account"), 400
    if not query_one("SELECT user_id FROM User WHERE user_id = %s", (user_id,)):
        return jsonify(error="User not found"), 404

    execute("UPDATE User SET status = %s WHERE user_id = %s", (status, user_id))
    return jsonify(message="User removed" if status == "Inactive" else "User restored")
