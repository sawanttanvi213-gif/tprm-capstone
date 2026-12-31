from urllib.parse import urlparse

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.auth import authenticate

auth_bp = Blueprint("auth", __name__)


# --- Login page ---
@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    email = ""
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        user = authenticate(email, password)
        if user:
            login_user(user)
            return redirect(_safe_next(request.args.get("next")))

        flash("Invalid email or password.", "danger")

    return render_template("auth/login.html", email=email)


# --- Logout ---
@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))


def _safe_next(target):
    """Only follow ?next= links that stay on this site."""
    if (target and target.startswith("/") and not target.startswith(("//", "/\\"))
            and not urlparse(target).netloc):
        return target
    return url_for("main.dashboard")
