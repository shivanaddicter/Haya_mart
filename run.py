"""Entry point to launch HAYA MART."""

import os
from app import create_app
from app.extensions import db
from app.seed import seed_database

app = create_app(os.getenv("FLASK_ENV", "development"))


def bootstrap_database() -> None:
    """Ensure tables exist and seed sample data on first run."""
    with app.app_context():
        db.create_all()
        seed_database(app)


if __name__ == "__main__":
    bootstrap_database()
    app.run(
        host=os.getenv("FLASK_RUN_HOST", "127.0.0.1"),
        port=int(os.getenv("FLASK_RUN_PORT", "5000")),
        debug=app.config.get("DEBUG", True),
    )

