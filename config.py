"""
Application configuration.

Values are read from environment variables (loaded from a local .env file),
so each teammate can use their own MySQL password without editing code.
Copy .env.example to .env and fill in your values.
"""
import os

from dotenv import load_dotenv

load_dotenv()


class Config:
    # Required for session cookies and Flask-Login
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")
    SESSION_COOKIE_SAMESITE = "Lax"

    # --- MySQL Config (flask-mysqldb) ---
    MYSQL_HOST = os.environ.get("MYSQL_HOST", "localhost")
    MYSQL_PORT = int(os.environ.get("MYSQL_PORT", 3306))
    MYSQL_USER = os.environ.get("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.environ.get("MYSQL_PASSWORD", "")
    MYSQL_DB = os.environ.get("MYSQL_DB", "tprm_db")
    # Return rows as dicts ({'name': ...}) instead of tuples
    MYSQL_CURSORCLASS = "DictCursor"


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False


config_by_name = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
}
