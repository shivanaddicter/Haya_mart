"""Storefront homepage and newsletter routes."""

import re
from flask import Blueprint, jsonify, render_template, request
from app.models import Category, Coupon, Product, Review, utcnow

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    """Render HAYA MART homepage with dynamic MySQL-backed collections."""
    categories = Category.query.filter_by(is_active=True).order_by(Category.name.asc()).all()
    hero_product = (
        Product.query.filter_by(is_active=True, is_featured=True)
        .order_by(Product.discount_percentage.desc())
        .first()
    )
    featured_products = (
        Product.query.filter_by(is_active=True, is_featured=True)
        .order_by(Product.created_at.desc())
        .limit(4)
        .all()
    )
    trending_products = (
        Product.query.filter_by(is_active=True, is_trending=True)
        .order_by(Product.rating_avg.desc())
        .limit(4)
        .all()
    )
    new_arrivals = (
        Product.query.filter_by(is_active=True, is_new_arrival=True)
        .order_by(Product.created_at.desc())
        .limit(4)
        .all()
    )
    active_coupons = (
        Coupon.query.filter(Coupon.is_active.is_(True), Coupon.expiry_date >= utcnow())
        .order_by(Coupon.discount_percentage.desc())
        .limit(3)
        .all()
    )
    top_reviews = (
        Review.query.order_by(Review.rating.desc(), Review.created_at.desc()).limit(3).all()
    )
    return render_template(
        "index.html",
        categories=categories,
        hero_product=hero_product,
        featured_products=featured_products,
        trending_products=trending_products,
        new_arrivals=new_arrivals,
        active_coupons=active_coupons,
        top_reviews=top_reviews,
    )


@main_bp.route("/newsletter/subscribe", methods=["POST"])
def subscribe_newsletter():
    """Validate and accept newsletter subscription."""
    data = request.get_json(silent=True) or request.form
    email = (data.get("email") or "").strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        return jsonify({"success": False, "message": "Please enter a valid email address."}), 400
    return jsonify(
        {
            "success": True,
            "message": f"Subscribed {email}! Watch your inbox for HAYA10 insider perks.",
        }
    )

