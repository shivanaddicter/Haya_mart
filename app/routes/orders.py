"""Checkout, Razorpay payment creation/verification, order history, tracking, cancellation, and invoice routes."""

import base64
import hashlib
import hmac
import io
import uuid
from decimal import Decimal
from urllib.parse import quote
import qrcode
from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user
from app.extensions import db
from app.forms import CheckoutForm
from app.models import Address, Cart, Order, OrderItem, Payment, Product, utcnow
from app.routes.cart import get_or_create_cart
from app.utils import customer_required, generate_order_number, verify_razorpay_signature

orders_bp = Blueprint("orders", __name__)


def _has_real_razorpay_keys() -> bool:
    key_id = current_app.config.get("RAZORPAY_KEY_ID", "")
    key_secret = current_app.config.get("RAZORPAY_KEY_SECRET", "")
    if not key_id or not key_secret:
        return False
    if "your_key_id" in key_id or "your_razorpay_key_secret" in key_secret:
        return False
    return key_id.startswith("rzp_")


def _create_razorpay_gateway_order(order: Order) -> tuple[str, bool]:
    """Create a Razorpay order via SDK when real keys exist, else create a traceable sandbox order ID."""
    amount_paise = int((order.total_amount * Decimal("100")).to_integral_value())
    if _has_real_razorpay_keys():
        import razorpay

        client = razorpay.Client(
            auth=(current_app.config["RAZORPAY_KEY_ID"], current_app.config["RAZORPAY_KEY_SECRET"])
        )
        rzp_order = client.order.create(
            {
                "amount": amount_paise,
                "currency": current_app.config.get("CURRENCY_CODE", "INR"),
                "receipt": order.order_number,
                "payment_capture": 1,
            }
        )
        return rzp_order["id"], True

    return f"order_rzp_{uuid.uuid4().hex[:14]}", False


def _finalize_order_inventory_and_cart(order: Order, cart: Cart | None) -> None:
    """Decrement product stock, update coupon usage count, and clear customer cart."""
    for item in order.items:
        product = db.session.get(Product, item.product_id)
        if product:
            product.stock = max(0, product.stock - item.quantity)

    if order.coupon_id and order.coupon:
        order.coupon.used_count += 1

    if cart:
        for ci in list(cart.items):
            db.session.delete(ci)
        cart.coupon = None


@orders_bp.route("/checkout", methods=["GET"])
@customer_required
def checkout():
    """Display checkout page with shipping addresses, cart summary, and payment options."""
    cart = get_or_create_cart(current_user.id)
    if not cart.items:
        flash("Your shopping cart is empty. Add items before checking out.", "warning")
        return redirect(url_for("products.shop"))

    # Validate stock before entering checkout
    for ci in cart.items:
        if not ci.product.is_active or ci.product.stock < ci.quantity:
            flash(
                f"Insufficient stock for {ci.product.name} (Available: {ci.product.stock}). Please update your cart.",
                "danger",
            )
            return redirect(url_for("cart.view_cart"))

    addresses = (
        Address.query.filter_by(user_id=current_user.id)
        .order_by(Address.is_default.desc(), Address.created_at.desc())
        .all()
    )
    form = CheckoutForm()
    form.address_id.choices = [(0, "-- Enter a new shipping address --")] + [
        (a.id, f"{a.label}: {a.full_name} — {a.address_line1}, {a.city} ({a.postal_code})")
        for a in addresses
    ]
    default_addr = next((a for a in addresses if a.is_default), addresses[0] if addresses else None)
    if default_addr:
        form.address_id.data = default_addr.id
    form.email.data = current_user.email
    form.full_name.data = current_user.full_name
    form.phone.data = current_user.phone

    summary = cart.summary(
        free_shipping_threshold=current_app.config["FREE_SHIPPING_THRESHOLD"],
        standard_shipping=current_app.config["STANDARD_SHIPPING_FEE"],
    )
    return render_template(
        "checkout.html",
        form=form,
        cart=cart,
        summary=summary,
        addresses=addresses,
    )


@orders_bp.route("/place-order", methods=["GET", "POST"])
@customer_required
def place_order():
    """Validate checkout input, persist Order + OrderItems + Payment, and route to confirmation or Razorpay."""
    if request.method == "GET":
        return redirect(url_for("orders.checkout"))
    cart = get_or_create_cart(current_user.id)
    if not cart.items:
        flash("Your cart is empty.", "warning")
        return redirect(url_for("products.shop"))

    addresses = Address.query.filter_by(user_id=current_user.id).all()
    form = CheckoutForm()
    form.address_id.choices = [(0, "-- Enter a new shipping address --")] + [
        (a.id, a.label) for a in addresses
    ]

    if not form.validate_on_submit():
        for field, errors in form.errors.items():
            for err in errors:
                flash(f"{field}: {err}", "danger")
        return redirect(url_for("orders.checkout"))

    selected_address = None
    if form.address_id.data and form.address_id.data > 0:
        selected_address = Address.query.filter_by(
            id=form.address_id.data, user_id=current_user.id
        ).first()
        if not selected_address:
            flash("Invalid shipping address selected.", "danger")
            return redirect(url_for("orders.checkout"))
        ship_name = selected_address.full_name
        ship_phone = selected_address.phone
        ship_addr = selected_address.formatted_address()
        ship_city = selected_address.city
        ship_state = selected_address.state
        ship_postal = selected_address.postal_code
        ship_country = selected_address.country
    else:
        required_fields = {
            "Recipient Name": form.full_name.data,
            "Phone": form.phone.data,
            "Address Line 1": form.address_line1.data,
            "City": form.city.data,
            "State": form.state.data,
            "Postal Code": form.postal_code.data,
        }
        missing = [k for k, v in required_fields.items() if not (v and v.strip())]
        if missing:
            flash(f"Please fill in required shipping fields: {', '.join(missing)}.", "danger")
            return redirect(url_for("orders.checkout"))

        ship_name = form.full_name.data.strip()
        ship_phone = form.phone.data.strip()
        line1 = form.address_line1.data.strip()
        line2 = (form.address_line2.data or "").strip()
        ship_addr = f"{line1}, {line2}" if line2 else line1
        ship_city = form.city.data.strip()
        ship_state = form.state.data.strip()
        ship_postal = form.postal_code.data.strip()
        ship_country = (form.country.data or "India").strip()

        if form.save_address.data:
            make_default = len(addresses) == 0
            selected_address = Address(
                user_id=current_user.id,
                label="Home",
                full_name=ship_name,
                phone=ship_phone,
                address_line1=line1,
                address_line2=line2 or None,
                city=ship_city,
                state=ship_state,
                postal_code=ship_postal,
                country=ship_country,
                is_default=make_default,
            )
            db.session.add(selected_address)
            db.session.flush()

    # Final stock lock check
    for ci in cart.items:
        if not ci.product.is_active or ci.product.stock < ci.quantity:
            flash(
                f"Only {ci.product.stock} unit(s) available for {ci.product.name}.",
                "danger",
            )
            return redirect(url_for("cart.view_cart"))

    summary = cart.summary(
        free_shipping_threshold=current_app.config["FREE_SHIPPING_THRESHOLD"],
        standard_shipping=current_app.config["STANDARD_SHIPPING_FEE"],
    )

    payment_method = form.payment_method.data
    order_number = generate_order_number()
    while Order.query.filter_by(order_number=order_number).first():
        order_number = generate_order_number()

    order = Order(
        order_number=order_number,
        user_id=current_user.id,
        address_id=selected_address.id if selected_address else None,
        coupon_id=cart.coupon.id if (cart.coupon and summary["coupon_valid"]) else None,
        shipping_name=ship_name,
        shipping_phone=ship_phone,
        shipping_email=form.email.data.strip(),
        shipping_address=ship_addr,
        shipping_city=ship_city,
        shipping_state=ship_state,
        shipping_postal_code=ship_postal,
        shipping_country=ship_country,
        subtotal=summary["subtotal"],
        discount_amount=summary["discount_amount"],
        shipping_fee=summary["shipping_fee"],
        tax_amount=summary["tax_amount"],
        total_amount=summary["total_amount"],
        status="Confirmed" if payment_method == "COD" else "Pending",
        payment_method=payment_method,
        payment_status="Pending",
        notes=(form.notes.data or "").strip() or None,
    )
    db.session.add(order)
    db.session.flush()

    for ci in cart.items:
        db.session.add(
            OrderItem(
                order_id=order.id,
                product_id=ci.product_id,
                product_name=ci.product.name,
                product_image=ci.product.image_url,
                unit_price=ci.product.price,
                discount_percentage=ci.product.discount_percentage,
                discounted_price=ci.product.final_price,
                quantity=ci.quantity,
                line_total=ci.line_total,
            )
        )

    if payment_method == "COD":
        db.session.add(
            Payment(
                order_id=order.id,
                user_id=current_user.id,
                payment_gateway="cod",
                amount=order.total_amount,
                currency=current_app.config.get("CURRENCY_CODE", "INR"),
                status="COD Pending",
            )
        )
        db.session.flush()
        _finalize_order_inventory_and_cart(order, cart)
        db.session.commit()
        flash(f"Order {order.order_number} confirmed! Pay on delivery.", "success")
        return redirect(url_for("orders.order_details", order_id=order.id))

    # Razorpay Online Payment flow
    try:
        rzp_order_id, is_live_gateway = _create_razorpay_gateway_order(order)
    except Exception as exc:
        db.session.rollback()
        flash(f"Payment gateway initialization failed: {exc}", "danger")
        return redirect(url_for("orders.checkout"))

    db.session.add(
        Payment(
            order_id=order.id,
            user_id=current_user.id,
            payment_gateway="razorpay",
            razorpay_order_id=rzp_order_id,
            amount=order.total_amount,
            currency=current_app.config.get("CURRENCY_CODE", "INR"),
            status="Created",
        )
    )
    db.session.commit()
    return redirect(url_for("orders.pay_order", order_id=order.id))


@orders_bp.route("/order/<int:order_id>/pay", methods=["GET"])
@customer_required
def pay_order(order_id: int):
    """Render Razorpay payment completion screen for an unpaid Razorpay order."""
    order = Order.query.filter_by(id=order_id, user_id=current_user.id).first_or_404()
    if order.payment_status == "Paid":
        flash("This order is already paid.", "info")
        return redirect(url_for("orders.order_details", order_id=order.id))

    payment = (
        Payment.query.filter_by(order_id=order.id, payment_gateway="razorpay")
        .order_by(Payment.created_at.desc())
        .first_or_404()
    )
    is_live_gateway = _has_real_razorpay_keys()
    amount_paise = int((order.total_amount * Decimal("100")).to_integral_value())

    # Generate scannable UPI/Online Payment QR Code PNG as base64 data URI
    upi_id = "hayamart@razorpay"
    upi_uri = (
        f"upi://pay?pa={upi_id}"
        f"&pn={quote('HAYA MART')}"
        f"&tr={quote(order.order_number)}"
        f"&tn={quote(f'Payment for {order.order_number}')}"
        f"&am={order.total_amount:.2f}"
        f"&cu=INR"
    )
    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(upi_uri)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF")
    buf = io.BytesIO()
    qr_img.save(buf, format="PNG")
    qr_data_uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    # In sandbox/QR mode (when real Razorpay keys are not set), generate a verifiable HMAC token
    demo_payment_id = None
    demo_signature = None
    if not is_live_gateway:
        secret = current_app.config["SECRET_KEY"]
        demo_payment_id = f"pay_qr_{uuid.uuid4().hex[:12]}"
        payload = f"{payment.razorpay_order_id}|{demo_payment_id}".encode("utf-8")
        demo_signature = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()

    return render_template(
        "payment_razorpay.html",
        order=order,
        payment=payment,
        razorpay_key_id=current_app.config.get("RAZORPAY_KEY_ID", ""),
        amount_paise=amount_paise,
        is_live_gateway=is_live_gateway,
        demo_payment_id=demo_payment_id,
        demo_signature=demo_signature,
        qr_data_uri=qr_data_uri,
        upi_id=upi_id,
    )


@orders_bp.route("/payment/verify", methods=["GET", "POST"])
@customer_required
def verify_payment():
    """Verify Razorpay HMAC-SHA256 signature and confirm order."""
    if request.method == "GET":
        return redirect(url_for("orders.my_orders"))
    data = request.get_json(silent=True) or request.form
    order_id = data.get("order_id")
    rzp_order_id = (data.get("razorpay_order_id") or "").strip()
    rzp_payment_id = (data.get("razorpay_payment_id") or "").strip()
    rzp_signature = (data.get("razorpay_signature") or "").strip()

    order = Order.query.filter_by(id=order_id, user_id=current_user.id).first()
    if not order:
        abort(404)

    payment = Payment.query.filter_by(
        order_id=order.id, razorpay_order_id=rzp_order_id
    ).first()
    if not payment:
        if request.is_json:
            return jsonify({"success": False, "message": "Matching payment record not found."}), 400
        flash("Matching payment record not found.", "danger")
        return redirect(url_for("orders.order_details", order_id=order.id))

    if _has_real_razorpay_keys():
        secret = current_app.config.get("RAZORPAY_KEY_SECRET")
    else:
        secret = current_app.config["SECRET_KEY"]

    if not verify_razorpay_signature(rzp_order_id, rzp_payment_id, rzp_signature, secret):
        payment.status = "Failed"
        order.payment_status = "Failed"
        db.session.commit()
        if request.is_json:
            return jsonify({"success": False, "message": "Invalid Razorpay payment signature."}), 400
        flash("Payment signature verification failed. Please retry.", "danger")
        return redirect(url_for("orders.pay_order", order_id=order.id))

    payment.razorpay_payment_id = rzp_payment_id
    payment.razorpay_signature = rzp_signature
    payment.status = "Captured"
    payment.paid_at = utcnow()

    order.payment_status = "Paid"
    order.status = "Confirmed"

    cart = Cart.query.filter_by(user_id=current_user.id).first()
    _finalize_order_inventory_and_cart(order, cart)
    db.session.commit()

    if request.is_json:
        return jsonify(
            {
                "success": True,
                "redirect_url": url_for("orders.order_details", order_id=order.id),
            }
        )
    flash(f"Payment verified! Order {order.order_number} is confirmed.", "success")
    return redirect(url_for("orders.order_details", order_id=order.id))


@orders_bp.route("/my-orders")
@customer_required
def my_orders():
    """List authenticated customer's order history."""
    orders = (
        Order.query.filter_by(user_id=current_user.id)
        .order_by(Order.created_at.desc())
        .all()
    )
    return render_template("my_orders.html", orders=orders)


@orders_bp.route("/order/<int:order_id>")
@customer_required
def order_details(order_id: int):
    """Display full order details, tracking progress, and payment breakdown (owner-only)."""
    order = Order.query.filter_by(id=order_id).first_or_404()
    if order.user_id != current_user.id:
        abort(403)
    return render_template("order_details.html", order=order)


@orders_bp.route("/order/<int:order_id>/cancel", methods=["POST"])
@customer_required
def cancel_order(order_id: int):
    """Cancel an eligible order and restock inventory."""
    order = Order.query.filter_by(id=order_id).first_or_404()
    if order.user_id != current_user.id:
        abort(403)

    if not order.is_cancellable:
        flash(f"Order {order.order_number} cannot be cancelled in '{order.status}' status.", "warning")
        return redirect(url_for("orders.order_details", order_id=order.id))

    reason = (request.form.get("reason") or "Cancelled by customer").strip()
    was_stock_deducted = order.payment_method == "COD" or order.payment_status == "Paid"

    order.status = "Cancelled"
    order.cancelled_reason = reason
    if order.payment_status == "Paid":
        order.payment_status = "Refunded"

    if was_stock_deducted:
        for item in order.items:
            product = db.session.get(Product, item.product_id)
            if product:
                product.stock += item.quantity

    db.session.commit()
    flash(f"Order {order.order_number} has been cancelled.", "info")
    return redirect(url_for("orders.order_details", order_id=order.id))


@orders_bp.route("/order/<int:order_id>/invoice")
@customer_required
def order_invoice(order_id: int):
    """Render printable invoice or download HTML invoice file."""
    order = Order.query.filter_by(id=order_id).first_or_404()
    if order.user_id != current_user.id:
        abort(403)

    html = render_template("invoice.html", order=order)
    if request.args.get("download") == "1":
        return Response(
            html,
            mimetype="text/html",
            headers={
                "Content-Disposition": f'attachment; filename="HAYA_MART_Invoice_{order.order_number}.html"'
            },
        )
    return html

