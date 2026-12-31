import click
from flask import Flask, render_template, request
from flask_login import current_user
from app.routes.reviews import reviews_bp
from config import config_by_name
from app.extensions import mysql
from app.routes.mitigations import mitigations_bp

# Pages anyone can open without logging in
PUBLIC_ENDPOINTS = {"auth.login", "static", "api.health"}


def create_app(config_name="development"):
    """Application factory: builds and configures the Flask app."""
    app = Flask(__name__)
    app.config.from_object(config_by_name[config_name])

    mysql.init_app(app)

    from app.auth import login_manager
    login_manager.init_app(app)

    # --- Register route blueprints ---
    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.users import users_bp
    from app.routes.questionnaires import questionnaires_bp
    from app.routes.third_parties import third_parties_bp
    from app.routes.api import api_bp
    from app.routes.assignments import assignments_bp
    from app.routes.responses import responses_bp
    from app.routes.workflow import workflow_bp
    from app.routes.reassessments import reassessments_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(users_bp, url_prefix="/users")
    app.register_blueprint(questionnaires_bp, url_prefix="/questionnaires")
    app.register_blueprint(third_parties_bp, url_prefix="/third-parties")
    app.register_blueprint(api_bp, url_prefix="/api")
    app.register_blueprint(assignments_bp, url_prefix="/assignments")
    app.register_blueprint(responses_bp, url_prefix="/responses")
    app.register_blueprint(reviews_bp, url_prefix="/reviews")
    app.register_blueprint(workflow_bp, url_prefix="/workflow")
    app.register_blueprint(reassessments_bp, url_prefix="/reassessments")
    app.register_blueprint(mitigations_bp, url_prefix="/mitigations")
    
    # Every page requires a login except the public ones above
    @app.before_request
    def require_login():
        if request.endpoint in PUBLIC_ENDPOINTS or current_user.is_authenticated:
            return None
        return login_manager.unauthorized()

    # Lets templates ask "can the submitter still edit?" (Issue #5)
    from app.workflow import can_respond
    app.jinja_env.globals["can_respond"] = can_respond

    # Role names for templates, e.g. current_user.has_role(auth.ADMIN)
    from app import auth
    app.jinja_env.globals["auth"] = auth

    # Navbar alert badge: overdue + due-soon reassessments (Issue #58)
    @app.context_processor
    def reassessment_alerts():
        if not (current_user.is_authenticated
                and current_user.has_role(auth.ADMIN, auth.RISK_MANAGER)):
            return {}
        try:
            from app import reassessment
            return {"reassessment_alerts": reassessment.alert_counts()}
        except Exception:
            app.logger.exception("Unable to load reassessment alerts")
            return {}

    # --- Error pages ---
    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    # --- CLI: create the first Admin account ---
    #   flask --app run create-admin
    @app.cli.command("create-admin")
    @click.option("--name", prompt=True)
    @click.option("--email", prompt=True)
    @click.password_option()
    def create_admin(name, email, password):
        from app.db import execute, query_one
        email = email.strip().lower()
        if query_one("SELECT user_id FROM User WHERE email = %s", (email,)):
            click.echo(f"A user with email {email} already exists.")
            return
        execute(
            "INSERT INTO User (name, email, role, password_hash) VALUES (%s, %s, %s, %s)",
            (name.strip(), email, auth.ADMIN, auth.hash_password(password)),
        )
        click.echo(f"Admin {email} created.")

    return app
