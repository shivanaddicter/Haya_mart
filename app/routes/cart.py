"""Database-backed and guest-session shopping cart and coupon application routes."""

from decimal import Decimal, ROUND_HALF_UP
from types import SimpleNamespace
from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for
from flask_login import current_user
from app.extensions import db
from app.models import Cart, CartItem, Coupon, Product

cart_bp = Blueprint("cart", __name__)

_GUEST_CART_KEY = "guest_cart"
_GUEST_COUPON_KEY = "guest_coupon_code"


def _is_customer_session() -> bool:
    return current_user.is_authenticated and not getattr(current_user, "is_admin", False)


def _is_admin_session() -> bool:
    return current_user.is_authenticated and getattr(current_user, "is_admin", False)


def _get_guest_cart_dict() -> dict[str, int]:
    raw = session.get(_GUEST_CART_KEY)
    if not isinstance(raw, dict):
        return {}
    cleaned: dict[str, int] = {}
    for k, v in raw.items():
        if str(k).isdigit():
            try:
                qty = int(v)
                if qty > 0:
                    cleaned[str(int(k))] = qty
            except (TypeError, ValueError):
                continue
    return cleaned


def _save_guest_cart_dict(data: dict[str, int]) -> None:
    session[_GUEST_CART_KEY] = data
    session.modified = True


def get_guest_cart_count() -> int:
    """Return total item quantity currently stored in a guest visitor's session cart."""
    return sum(_get_guest_cart_dict().values())


def get_or_create_cart(user_id: int) -> Cart:
    cart = Cart.query.filter_by(user_id=user_id).first()
    if not cart:
        cart = Cart(user_id=user_id)
        db.session.add(cart)
        db.session.commit()
    return cart


def merge_guest_cart_into_user(user_id: int) -> None:
    """Merge any guest session cart items and coupon into the customer's persisted DB cart."""
    guest_items = _get_guest_cart_dict()
    guest_coupon_code = session.pop(_GUEST_COUPON_KEY, None)
    session.pop(_GUEST_CART_KEY, None)
    session.modified = True

    if not guest_items and not guest_coupon_code:
        return

    cart = get_or_create_cart(user_id)
    for pid_str, qty in guest_items.items():
        product = Product.query.filter_by(id=int(pid_str), is_active=True).first()
        if not product or product.stock <= 0:
            continue
        existing = CartItem.query.filter_by(cart_id=cart.id, product_id=product.id).first()
        target_qty = min(product.stock, (existing.quantity if existing else 0) + qty)
        if existing:
            existing.quantity = target_qty
        else:
            db.session.add(CartItem(cart_id=cart.id, product_id=product.id, quantity=target_qty))

    if guest_coupon_code and not cart.coupon:
        coupon = Coupon.query.filter_by(code=guest_coupon_code).first()
        if coupon:
            cart.coupon = coupon

    db.session.commit()


def _build_guest_cart_view() -> tuple[SimpleNamespace, dict]:
    """Construct template-compatible cart & summary objects for guest visitors."""
    guest_items = _get_guest_cart_dict()
    items = []
    subtotal = Decimal("0.00")
    total_qty = 0

    for pid_str, qty in list(guest_items.items()):
        product = Product.query.filter_by(id=int(pid_str), is_active=True).first()
        if not product or product.stock <= 0:
            guest_items.pop(pid_str, None)
            continue
        clamped_qty = min(qty, product.stock)
        line_total = (product.final_price * clamped_qty).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        items.append(
            SimpleNamespace(
                id=product.id,
                product=product,
                quantity=clamped_qty,
                line_total=line_total,
            )
        )
        subtotal += line_total
        total_qty += clamped_qty

    if guest_items != _get_guest_cart_dict():
        _save_guest_cart_dict(guest_items)

    coupon = None
    coupon_code = session.get(_GUEST_COUPON_KEY)
    if coupon_code:
        coupon = Coupon.query.filter_by(code=coupon_code).first()

    summary = Cart.compute_summary(
        subtotal=subtotal,
        item_count=total_qty,
        coupon=coupon,
        free_shipping_threshold=current_app.config["FREE_SHIPPING_THRESHOLD"],
        standard_shipping=current_app.config["STANDARD_SHIPPING_FEE"],
    )
    cart_view = SimpleNamespace(items=items, coupon=coupon)
    return cart_view, summary


@cart_bp.route("/cart")
def view_cart():
    """Render shopping cart for both logged-in customers and guest visitors."""
    if _is_admin_session():
        flash("Please sign in with a customer account to shop or manage orders.", "info")
        return redirect(url_for("admin.dashboard"))

    if _is_customer_session():
        cart = get_or_create_cart(current_user.id)
        summary = cart.summary(
            free_shipping_threshold=current_app.config["FREE_SHIPPING_THRESHOLD"],
            standard_shipping=current_app.config["STANDARD_SHIPPING_FEE"],
        )
        return render_template("cart.html", cart=cart, summary=summary)

    cart_view, summary = _build_guest_cart_view()
    return render_template("cart.html", cart=cart_view, summary=summary)


@cart_bp.route("/add-to-cart/<int:product_id>", methods=["POST"])
def add_to_cart(product_id: int):
    """Add a product to the customer's DB cart or guest session cart without forcing login."""
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json
    if _is_admin_session():
        msg = "Please sign in with a customer account to shop."
        if is_ajax:
            return jsonify({"success": False, "message": msg}), 403
        flash(msg, "info")
        return redirect(url_for("admin.dashboard"))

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

    if _is_customer_session():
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
        cart_count = cart.total_quantity
    else:
        guest_items = _get_guest_cart_dict()
        pid_key = str(product.id)
        new_qty = guest_items.get(pid_key, 0) + quantity
        if new_qty > product.stock:
            new_qty = product.stock
            msg = f"Adjusted {product.name} quantity to available stock ({product.stock})."
        else:
            msg = f"Added {product.name} to your cart."
        guest_items[pid_key] = new_qty
        _save_guest_cart_dict(guest_items)
        cart_count = sum(guest_items.values())

    if is_ajax:
        return jsonify({"success": True, "message": msg, "cart_count": cart_count})

    flash(msg, "success")
    return redirect(request.referrer or url_for("cart.view_cart"))


@cart_bp.route("/update-cart/<int:item_id>", methods=["POST"])
def update_cart(item_id: int):
    """Update quantity of a cart item for either customer DB cart or guest session cart."""
    if _is_admin_session():
        return redirect(url_for("admin.dashboard"))

    try:
        quantity = int(request.form.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 1

    if _is_customer_session():
        cart = get_or_create_cart(current_user.id)
        item = CartItem.query.filter_by(id=item_id, cart_id=cart.id).first()
        if not item:
            item = CartItem.query.filter_by(product_id=item_id, cart_id=cart.id).first_or_404()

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

    product = Product.query.filter_by(id=item_id, is_active=True).first_or_404()
    guest_items = _get_guest_cart_dict()
    pid_key = str(product.id)
    if pid_key not in guest_items:
        flash("Item not found in cart.", "warning")
        return redirect(url_for("cart.view_cart"))

    if quantity <= 0:
        guest_items.pop(pid_key, None)
        _save_guest_cart_dict(guest_items)
        flash("Item removed from cart.", "info")
        return redirect(url_for("cart.view_cart"))

    if quantity > product.stock:
        quantity = product.stock
        flash(f"Only {product.stock} unit(s) available for {product.name}.", "warning")
    else:
        flash("Cart quantity updated.", "success")

    guest_items[pid_key] = quantity
    _save_guest_cart_dict(guest_items)
    return redirect(url_for("cart.view_cart"))


@cart_bp.route("/remove-from-cart/<int:item_id>", methods=["POST"])
def remove_from_cart(item_id: int):
    """Remove an item from either customer DB cart or guest session cart."""
    if _is_admin_session():
        return redirect(url_for("admin.dashboard"))

    if _is_customer_session():
        cart = get_or_create_cart(current_user.id)
        item = CartItem.query.filter_by(id=item_id, cart_id=cart.id).first()
        if not item:
            item = CartItem.query.filter_by(product_id=item_id, cart_id=cart.id).first_or_404()

        db.session.delete(item)
        db.session.commit()
        flash("Item removed from your cart.", "info")
        return redirect(url_for("cart.view_cart"))

    guest_items = _get_guest_cart_dict()
    guest_items.pop(str(item_id), None)
    _save_guest_cart_dict(guest_items)
    flash("Item removed from your cart.", "info")
    return redirect(url_for("cart.view_cart"))


@cart_bp.route("/cart/apply-coupon", methods=["POST"])
def apply_coupon():
    """Validate and attach a promotional coupon code to customer or guest cart."""
    if _is_admin_session():
        return redirect(url_for("admin.dashboard"))

    code = (request.form.get("coupon_code") or "").strip().upper()
    if not code:
        flash("Please enter a coupon code.", "warning")
        return redirect(url_for("cart.view_cart"))

    coupon = Coupon.query.filter_by(code=code).first()
    if not coupon:
        flash(f"Coupon '{code}' was not found.", "danger")
        return redirect(url_for("cart.view_cart"))

    if _is_customer_session():
        cart = get_or_create_cart(current_user.id)
        ok, msg = coupon.is_valid_for_subtotal(cart.subtotal)
        if not ok:
            flash(msg, "warning")
            return redirect(url_for("cart.view_cart"))
        cart.coupon = coupon
        db.session.commit()
    else:
        _, summary = _build_guest_cart_view()
        ok, msg = coupon.is_valid_for_subtotal(summary["subtotal"])
        if not ok:
            flash(msg, "warning")
            return redirect(url_for("cart.view_cart"))
        session[_GUEST_COUPON_KEY] = coupon.code
        session.modified = True

    flash(f"Coupon {coupon.code} applied ({coupon.discount_percentage:g}% OFF)!", "success")
    return redirect(url_for("cart.view_cart"))


@cart_bp.route("/cart/remove-coupon", methods=["POST"])
def remove_coupon():
    """Detach currently applied coupon from customer or guest cart."""
    if _is_admin_session():
        return redirect(url_for("admin.dashboard"))

    if _is_customer_session():
        cart = get_or_create_cart(current_user.id)
        cart.coupon = None
        db.session.commit()
    else:
        session.pop(_GUEST_COUPON_KEY, None)
        session.modified = True

    flash("Coupon removed.", "info")
    return redirect(url_for("cart.view_cart"))
