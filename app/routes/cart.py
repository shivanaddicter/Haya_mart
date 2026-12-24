"""Database-backed shopping cart and coupon application routes."""

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user
from app.extensions import db
from app.models import Cart, CartItem, Coupon, Product
from app.utils import customer_required

cart_bp = Blueprint("cart", __name__)


def get_or_create_cart(user_id: int) -> Cart:
    cart = Cart.query.filter_by(user_id=user_id).first()
    if not cart:
        cart = Cart(user_id=user_id)
        db.session.add(cart)
        db.session.commit()
    return cart


@cart_bp.route("/cart")
@customer_required
def view_cart():
    """Render customer cart with live subtotal, coupon discount, shipping, and tax."""
    cart = get_or_create_cart(current_user.id)
    summary = cart.summary(
        free_shipping_threshold=current_app.config["FREE_SHIPPING_THRESHOLD"],
        standard_shipping=current_app.config["STANDARD_SHIPPING_FEE"],
    )
    return render_template("cart.html", cart=cart, summary=summary)


@cart_bp.route("/add-to-cart/<int:product_id>", methods=["POST"])
def add_to_cart(product_id: int):
    """Add a product to the database cart (supports both AJAX JSON and form POST)."""
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json
    if not current_user.is_authenticated or current_user.is_admin:
        login_url = url_for("auth.login", next=url_for("products.product_details", product_id=product_id))
        if is_ajax:
            return jsonify({"success": False, "message": "Please sign in to add items.", "login_url": login_url}), 401
        flash("Please sign in to add items to your cart.", "warning")
        return redirect(login_url)

    product = Product.query.filter_by(id=product_id, is_active=True).first_or_404()
    payload = request.get_json(silent=True) or request.form
    try:
        quantity = max(1, int(payload.get("quantity", 1)))
    except (TypeError, ValueError):
        quantity = 1

    if product.stock <= 0:
        msg = f"{product.name} is currently out of stock."
        if is_ajax:
            return jsonify({"success": False, "message": msg}), 400
        flash(msg, "warning")
        return redirect(request.referrer or url_for("products.product_details", product_id=product.id))

    cart = get_or_create_cart(current_user.id)
    item = CartItem.query.filter_by(cart_id=cart.id, product_id=product.id).first()
    new_qty = (item.quantity if item else 0) + quantity
    if new_qty > product.stock:
        new_qty = product.stock
        msg = f"Adjusted {product.name} quantity to available stock ({product.stock})."
    else:
        msg = f"Added {product.name} to your cart."

    if item:
        item.quantity = new_qty
    else:
        db.session.add(CartItem(cart_id=cart.id, product_id=product.id, quantity=new_qty))
    db.session.commit()

    if is_ajax:
        return jsonify({"success": True, "message": msg, "cart_count": cart.total_quantity})

    flash(msg, "success")
    return redirect(request.referrer or url_for("cart.view_cart"))


@cart_bp.route("/update-cart/<int:item_id>", methods=["POST"])
@customer_required
def update_cart(item_id: int):
    """Update quantity of a cart item (looks up by CartItem.id, falling back to product_id)."""
    cart = get_or_create_cart(current_user.id)
    item = CartItem.query.filter_by(id=item_id, cart_id=cart.id).first()
    if not item:
        item = CartItem.query.filter_by(product_id=item_id, cart_id=cart.id).first_or_404()

    try:
        quantity = int(request.form.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 1

    if quantity <= 0:
        db.session.delete(item)
        db.session.commit()
        flash("Item removed from cart.", "info")
        return redirect(url_for("cart.view_cart"))

    if quantity > item.product.stock:
        quantity = item.product.stock
        flash(f"Only {item.product.stock} unit(s) available for {item.product.name}.", "warning")
    else:
        flash("Cart quantity updated.", "success")

    item.quantity = quantity
    db.session.commit()
    return redirect(url_for("cart.view_cart"))


@cart_bp.route("/remove-from-cart/<int:item_id>", methods=["POST"])
@customer_required
def remove_from_cart(item_id: int):
    """Remove an item from the customer's cart."""
    cart = get_or_create_cart(current_user.id)
    item = CartItem.query.filter_by(id=item_id, cart_id=cart.id).first()
    if not item:
        item = CartItem.query.filter_by(product_id=item_id, cart_id=cart.id).first_or_404()

    db.session.delete(item)
    db.session.commit()
    flash("Item removed from your cart.", "info")
    return redirect(url_for("cart.view_cart"))


@cart_bp.route("/cart/apply-coupon", methods=["POST"])
@customer_required
def apply_coupon():
    """Validate and attach a promotional coupon code to the customer's cart."""
    cart = get_or_create_cart(current_user.id)
    code = (request.form.get("coupon_code") or "").strip().upper()
    if not code:
        flash("Please enter a coupon code.", "warning")
        return redirect(url_for("cart.view_cart"))

    coupon = Coupon.query.filter_by(code=code).first()
    if not coupon:
        flash(f"Coupon '{code}' was not found.", "danger")
        return redirect(url_for("cart.view_cart"))

    ok, msg = coupon.is_valid_for_subtotal(cart.subtotal)
    if not ok:
        flash(msg, "warning")
        return redirect(url_for("cart.view_cart"))

    cart.coupon = coupon
    db.session.commit()
    flash(f"Coupon {coupon.code} applied ({coupon.discount_percentage:g}% OFF)!", "success")
    return redirect(url_for("cart.view_cart"))


@cart_bp.route("/cart/remove-coupon", methods=["POST"])
@customer_required
def remove_coupon():
    """Detach currently applied coupon from cart."""
    cart = get_or_create_cart(current_user.id)
    cart.coupon = None
    db.session.commit()
    flash("Coupon removed.", "info")
    return redirect(url_for("cart.view_cart"))

