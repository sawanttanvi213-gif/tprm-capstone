"""
User logins and role-based access.

Roles (see docs/user-roles.md):
    Admin           - adds/removes users, can view every page
    Risk Manager    - builds and assigns questionnaires
    Risk Submitter  - completes questionnaires about a third party
    Risk Reviewer   - reviews submitted questionnaires

Admin can open any page (GET) but only changes data on the Users page.
"""
from functools import wraps

from flask import abort, flash, jsonify, redirect, request, url_for
from flask_login import LoginManager, UserMixin, current_user
from werkzeug.security import check_password_hash, generate_password_hash

from app.db import query_one

ADMIN = "Admin"
RISK_MANAGER = "Risk Manager"
RISK_SUBMITTER = "Risk Submitter"
RISK_REVIEWER = "Risk Reviewer"

ROLES = [ADMIN, RISK_MANAGER, RISK_SUBMITTER, RISK_REVIEWER]

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please log in to continue."
login_manager.login_message_category = "warning"


class User(UserMixin):
    def __init__(self, row):
        self.id = row["user_id"]
        self.name = row["name"]
        self.email = row["email"]
        self.role = row["role"]

    def has_role(self, *roles):
        return self.role in roles


@login_manager.unauthorized_handler
def unauthorized():
    """Send pages to the login screen; give API calls a 401 instead of a redirect."""
    if request.is_json or "/api" in request.path:
        return jsonify(error="Please log in to continue"), 401
    flash(login_manager.login_message, login_manager.login_message_category)
    return redirect(url_for(login_manager.login_view, next=request.full_path.rstrip("?")))


@login_manager.user_loader
def load_user(user_id):
    row = query_one(
        "SELECT user_id, name, email, role FROM User "
        "WHERE user_id = %s AND status = 'Active'",
        (user_id,),
    )
    return User(row) if row else None


def authenticate(email, password):
    """Return a User if the email/password match an active account, else None."""
    row = query_one(
        "SELECT user_id, name, email, role, password_hash FROM User "
        "WHERE email = %s AND status = 'Active'",
        (email,),
    )
    if row and row["password_hash"] and check_password_hash(row["password_hash"], password):
        return User(row)
    return None


def hash_password(password):
    return generate_password_hash(password)


def _forbidden():
    """403 as JSON for API calls, as a page otherwise."""
    if request.is_json or "/api" in request.path:
        return jsonify(error="You do not have permission to do that"), 403
    abort(403)


def _check_roles(roles):
    """None if the current user may continue, otherwise the 403 response."""
    if current_user.has_role(*roles):
        return None
    if current_user.has_role(ADMIN) and request.method == "GET":
        return None
    return _forbidden()


def restrict_blueprint(blueprint, *roles):
    """Apply roles_required(*roles) to every route in a blueprint."""
    blueprint.before_request(lambda: _check_roles(roles))


def roles_required(*roles):
    """
    Allow only users with one of these roles.
    Admin may also view (GET) any page guarded by this decorator.
    """
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            return _check_roles(roles) or view(*args, **kwargs)
        return wrapped
    return decorator
