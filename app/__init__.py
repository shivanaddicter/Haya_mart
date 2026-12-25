"""Application factory for HAYA MART."""

import os
from flask import Flask, render_template
from flask_login import current_user
from sqlalchemy.exc import IntegrityError
from werkzeug.middleware.proxy_fix import ProxyFix
from config import config_by_name
from app.extensions import csrf, db, login_manager


def create_app(config_name: str | None = None, auto_seed: bool = False) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    env_name = config_name or os.getenv("FLASK_ENV", "default")
    app.config.from_object(config_by_name.get(env_name, config_by_name["default"]))
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    try:
        os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    except OSError:
        pass

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from app import models  # noqa: F401
    from app.ai import init_ai_services
    from app.routes.admin import admin_bp
    from app.routes.ai_chat import ai_chat_bp
    from app.routes.auth import auth_bp
    from app.routes.cart import cart_bp
    from app.routes.main import main_bp
    from app.routes.orders import orders_bp
    from app.routes.products import products_bp

    init_ai_services(app)

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(products_bp)
    app.register_blueprint(cart_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(ai_chat_bp)

    @app.context_processor
    def inject_storefront_globals():
        from app.models import Cart, Category, Wishlist
        from app.routes.cart import get_guest_cart_count

        try:
            nav_categories = (
                Category.query.filter_by(is_active=True)
                .order_by(Category.name.asc())
                .all()
            )
        except Exception:
            nav_categories = []

        nav_cart_count = 0
        wishlist_ids: set[int] = set()
        if current_user.is_authenticated and not getattr(current_user, "is_admin", False):
            cart = Cart.query.filter_by(user_id=current_user.id).first()
            nav_cart_count = cart.total_quantity if cart else 0
            wishlist_ids = {
                w.product_id
                for w in Wishlist.query.filter_by(user_id=current_user.id).all()
            }
        elif not current_user.is_authenticated:
            nav_cart_count = get_guest_cart_count()

        return {
            "nav_categories": nav_categories,
            "nav_cart_count": nav_cart_count,
            "wishlist_ids": wishlist_ids,
        }

    @app.errorhandler(403)
    def forbidden(_err):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_err):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(_err):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    @app.cli.command("init-db")
    def init_db_command():
        """Create all 13 database tables and seed initial HAYA MART data."""
        from app.seed import seed_database

        db.create_all()
        seed_database(app)
        print("HAYA MART database initialized and seeded successfully.")

    @app.cli.command("train-ai")
    def train_ai_command():
        """Train and index HAYA MART catalog, coupons, FAQs, and Q&A dataset for AI Assistant."""
        from app.ai import run_ai_training

        manifest = run_ai_training()
        print("HAYA MART AI model trained successfully:", manifest)

    if auto_seed or os.getenv("VERCEL") or os.getenv("VERCEL_ENV"):
        with app.app_context():
            try:
                from app.models import Admin, Product
                from app.seed import seed_database

                db.create_all()
                if Admin.query.first() is None or Product.query.count() == 0:
                    seed_database(app)
            except IntegrityError:
                db.session.rollback()
            except Exception as exc:
                db.session.rollback()
                app.logger.warning("Vercel DB bootstrap skipped: %s", exc)

    return app

