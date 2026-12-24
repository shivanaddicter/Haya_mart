"""Product catalog, search, filtering, product details, reviews, and wishlist routes."""

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import or_
from app.extensions import db
from app.forms import ReviewForm
from app.models import Category, Order, OrderItem, Product, Review, Wishlist
from app.utils import customer_required

products_bp = Blueprint("products", __name__)


@products_bp.route("/products")
def shop():
    """Browse products with search, category filter, tag filter, stock filter, and price sorting."""
    q = (request.args.get("q") or "").strip()
    category_slug = (request.args.get("category") or "").strip()
    tag = (request.args.get("tag") or "").strip()
    sort = (request.args.get("sort") or "newest").strip()
    in_stock = request.args.get("in_stock") == "1"
    page = max(1, request.args.get("page", 1, type=int))

    query = Product.query.filter_by(is_active=True)

    active_category = None
    if category_slug:
        active_category = Category.query.filter_by(slug=category_slug, is_active=True).first()
        if active_category:
            query = query.filter(Product.category_id == active_category.id)

    if q:
        like_term = f"%{q}%"
        query = query.filter(
            or_(
                Product.name.ilike(like_term),
                Product.brand.ilike(like_term),
                Product.short_description.ilike(like_term),
                Product.description.ilike(like_term),
                Product.sku.ilike(like_term),
            )
        )

    if tag == "featured":
        query = query.filter(Product.is_featured.is_(True))
    elif tag == "trending":
        query = query.filter(Product.is_trending.is_(True))
    elif tag == "new":
        query = query.filter(Product.is_new_arrival.is_(True))

    if in_stock:
        query = query.filter(Product.stock > 0)

    effective_price = Product.price * (100 - Product.discount_percentage) / 100
    if sort == "price_asc":
        query = query.order_by(effective_price.asc())
    elif sort == "price_desc":
        query = query.order_by(effective_price.desc())
    elif sort == "rating":
        query = query.order_by(Product.rating_avg.desc(), Product.review_count.desc())
    elif sort == "discount":
        query = query.order_by(Product.discount_percentage.desc())
    else:
        query = query.order_by(Product.created_at.desc())

    pagination = query.paginate(page=page, per_page=12, error_out=False)
    categories = Category.query.filter_by(is_active=True).order_by(Category.name.asc()).all()

    return render_template(
        "shop.html",
        products=pagination.items,
        pagination=pagination,
        categories=categories,
        active_category=active_category,
        q=q,
        tag=tag,
        sort=sort,
        in_stock=in_stock,
    )


@products_bp.route("/product/<int:product_id>", methods=["GET", "POST"])
def product_details(product_id: int):
    """Display product details, stock status, ratings, reviews, and review submission."""
    product = Product.query.filter_by(id=product_id, is_active=True).first_or_404()
    review_form = ReviewForm()

    if review_form.validate_on_submit():
        if not current_user.is_authenticated or current_user.is_admin:
            flash("Please sign in with a customer account to submit a review.", "warning")
            return redirect(url_for("auth.login", next=url_for("products.product_details", product_id=product.id)))

        verified = (
            db.session.query(OrderItem.id)
            .join(Order, OrderItem.order_id == Order.id)
            .filter(
                Order.user_id == current_user.id,
                OrderItem.product_id == product.id,
                Order.status != "Cancelled",
            )
            .first()
            is not None
        )

        existing = Review.query.filter_by(product_id=product.id, user_id=current_user.id).first()
        if existing:
            existing.rating = int(review_form.rating.data)
            existing.title = review_form.title.data.strip()
            existing.comment = review_form.comment.data.strip()
            existing.is_verified_purchase = existing.is_verified_purchase or verified
            flash("Your review has been updated.", "success")
        else:
            db.session.add(
                Review(
                    product_id=product.id,
                    user_id=current_user.id,
                    rating=int(review_form.rating.data),
                    title=review_form.title.data.strip(),
                    comment=review_form.comment.data.strip(),
                    is_verified_purchase=verified,
                )
            )
            flash("Thank you! Your review has been published.", "success")

        db.session.flush()
        product.recalculate_rating()
        db.session.commit()
        return redirect(url_for("products.product_details", product_id=product.id))

    reviews = (
        Review.query.filter_by(product_id=product.id)
        .order_by(Review.created_at.desc())
        .all()
    )
    related_products = (
        Product.query.filter(
            Product.category_id == product.category_id,
            Product.id != product.id,
            Product.is_active.is_(True),
        )
        .limit(4)
        .all()
    )

    return render_template(
        "product_details.html",
        product=product,
        reviews=reviews,
        related_products=related_products,
        review_form=review_form,
    )


@products_bp.route("/wishlist/toggle/<int:product_id>", methods=["POST"])
def toggle_wishlist(product_id: int):
    """Toggle a product in the authenticated customer's wishlist."""
    if not current_user.is_authenticated or current_user.is_admin:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"success": False, "login_url": url_for("auth.login")}), 401
        return redirect(url_for("auth.login"))

    product = Product.query.filter_by(id=product_id, is_active=True).first_or_404()
    entry = Wishlist.query.filter_by(user_id=current_user.id, product_id=product.id).first()
    if entry:
        db.session.delete(entry)
        db.session.commit()
        in_wishlist = False
        msg = f"Removed {product.name} from your wishlist."
    else:
        db.session.add(Wishlist(user_id=current_user.id, product_id=product.id))
        db.session.commit()
        in_wishlist = True
        msg = f"Saved {product.name} to your wishlist!"

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"success": True, "in_wishlist": in_wishlist, "message": msg})
    flash(msg, "success")
    return redirect(request.referrer or url_for("products.product_details", product_id=product.id))

