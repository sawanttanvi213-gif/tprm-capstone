"""
Entry point for the TPRM Flask app.

Run with:
    python run.py
Then open http://127.0.0.1:5000/
"""
import os

from app import create_app

app = create_app(os.environ.get("FLASK_ENV", "development"))

if __name__ == "__main__":
    app.run(debug=app.config["DEBUG"])
