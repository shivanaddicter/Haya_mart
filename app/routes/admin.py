"""Admin panel routes: authentication, Chart.js analytics, products, categories, orders, customers, coupons."""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_user, logout_user
from sqlalchemy import func, or_
from app.ai import remove_product_from_vector_store, sync_product_to_vector_store
from app.extensions import db
from app.forms import AdminLoginForm, CategoryForm, CouponForm, ProductForm
from app.models import Admin, Category, Coupon, Order, OrderItem, Product, User, utcnow
from app.utils import admin_required, save_uploaded_image, slugify

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated and current_user.is_admin:
        return redirect(url_for("admin.dashboard"))

    form = AdminLoginForm()
    if form.validate_on_submit():
        ident = form.username.data.strip()
        admin = Admin.query.filter(
            or_(Admin.username == ident, Admin.email == ident.lower())
        ).first()
        if not admin or not admin.check_password(form.password.data):
            flash("Invalid administrator credentials.", "danger")
            return render_template("admin/login.html", form=form)
        if not admin.is_active:
            flash("This administrator account is disabled.", "danger")
            return render_template("admin/login.html", form=form)

        admin.last_login = utcnow()
        db.session.commit()
        login_user(admin)
        flash(f"Welcome to HAYA MART Admin, {admin.full_name}.", "success")
        return redirect(url_for("admin.dashboard"))

    return render_template("admin/login.html", form=form)


@admin_bp.route("/logout", methods=["GET", "POST"])
@admin_required
def logout():
    logout_user()
    flash("Signed out of admin panel.", "info")
    return redirect(url_for("admin.login"))


@admin_bp.route("/")
@admin_required
def dashboard():
    """Render KPI metrics, monthly revenue chart, order status breakdown, and recent orders."""
    total_revenue = (
        db.session.query(func.coalesce(func.sum(Order.total_amount), 0))
        .filter(Order.status != "Cancelled")
        .scalar()
    )
    total_customers = User.query.count()
    total_products = Product.query.count()
    total_orders = Order.query.count()
    low_stock_products = Product.query.filter(Product.stock <= 10).order_by(Product.stock.asc()).limit(5).all()
    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(8).all()

    # Monthly sales aggregation (Python-side for full MySQL + SQLite compatibility)
    monthly_totals: dict[str, float] = defaultdict(float)
    status_counts: dict[str, int] = defaultdict(int)
    for order in Order.query.order_by(Order.created_at.asc()).all():
        status_counts[order.status] += 1
        if order.status != "Cancelled":
            month_key = order.created_at.strftime("%b %Y")
            monthly_totals[month_key] += float(order.total_amount)

    if not monthly_totals:
        monthly_totals[utcnow().strftime("%b %Y")] = 0.0

    chart_labels = list(monthly_totals.keys())[-6:]
    chart_values = [round(monthly_totals[k], 2) for k in chart_labels]

    status_labels = list(Order.VALID_STATUSES)
    status_values = [status_counts.get(s, 0) for s in status_labels]

    # Top selling categories
    category_sales_rows = (
        db.session.query(Category.name, func.coalesce(func.sum(OrderItem.line_total), 0))
        .join(Product, Product.category_id == Category.id)
        .join(OrderItem, OrderItem.product_id == Product.id)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.status != "Cancelled")
        .group_by(Category.name)
        .all()
    )
    cat_labels = [row[0] for row in category_sales_rows] or ["No Sales Yet"]
    cat_values = [float(row[1]) for row in category_sales_rows] or [0.0]

    return render_template(
        "admin/dashboard.html",
        total_revenue=Decimal(str(total_revenue or 0)),
        total_customers=total_customers,
        total_products=total_products,
        total_orders=total_orders,
        recent_orders=recent_orders,
        low_stock_products=low_stock_products,
        chart_labels=chart_labels,
        chart_values=chart_values,
        status_labels=status_labels,
        status_values=status_values,
        cat_labels=cat_labels,
        cat_values=cat_values,
    )


@admin_bp.route("/products")
@admin_required
def products():
    """List all products and categories for inventory management."""
    all_products = Product.query.order_by(Product.created_at.desc()).all()
    all_categories = Category.query.order_by(Category.name.asc()).all()
    category_form = CategoryForm()
    return render_template(
        "admin/products.html",
        products=all_products,
        categories=all_categories,
        category_form=category_form,
    )


@admin_bp.route("/products/add", methods=["GET", "POST"])
@admin_required
def add_product():
    form = ProductForm()
    categories = Category.query.order_by(Category.name.asc()).all()
    form.category_id.choices = [(c.id, c.name) for c in categories]

    if form.validate_on_submit():
        sku = form.sku.data.strip().upper()
        if Product.query.filter_by(sku=sku).first():
            flash(f"SKU '{sku}' already exists.", "danger")
            return render_template("admin/product_form.html", form=form, mode="Add")

        base_slug = slugify(form.name.data)
        slug = base_slug
        counter = 1
        while Product.query.filter_by(slug=slug).first():
            slug = f"{base_slug}-{counter}"
            counter += 1

        image_path = (form.image_url.data or "").strip()
        if form.image_file.data and form.image_file.data.filename:
            try:
                image_path = save_uploaded_image(form.image_file.data) or image_path
            except ValueError as exc:
                flash(str(exc), "danger")
                return render_template("admin/product_form.html", form=form, mode="Add")

        if not image_path:
            image_path = "images/products/hm-pulse-anc.jpg"

        product = Product(
            category_id=form.category_id.data,
            name=form.name.data.strip(),
            slug=slug,
            sku=sku,
            brand=form.brand.data.strip(),
            short_description=(form.short_description.data or "").strip() or None,
            description=form.description.data.strip(),
            price=form.price.data,
            discount_percentage=form.discount_percentage.data or Decimal("0.00"),
            stock=form.stock.data,
            image_url=image_path,
            is_featured=form.is_featured.data,
            is_trending=form.is_trending.data,
            is_new_arrival=form.is_new_arrival.data,
            is_active=form.is_active.data,
        )
        db.session.add(product)
        db.session.commit()
        sync_product_to_vector_store(product)
        flash(f"Product '{product.name}' added to catalog.", "success")
        return redirect(url_for("admin.products"))

    return render_template("admin/product_form.html", form=form, mode="Add")


@admin_bp.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_product(product_id: int):
    product = Product.query.get_or_404(product_id)
    form = ProductForm(obj=product)
    categories = Category.query.order_by(Category.name.asc()).all()
    form.category_id.choices = [(c.id, c.name) for c in categories]

    if form.validate_on_submit():
        sku = form.sku.data.strip().upper()
        duplicate = Product.query.filter(Product.sku == sku, Product.id != product.id).first()
        if duplicate:
            flash(f"SKU '{sku}' is already used by another product.", "danger")
            return render_template("admin/product_form.html", form=form, mode="Edit", product=product)

        image_path = (form.image_url.data or "").strip() or product.image_url
        if form.image_file.data and form.image_file.data.filename:
            try:
                image_path = save_uploaded_image(form.image_file.data) or image_path
            except ValueError as exc:
                flash(str(exc), "danger")
                return render_template("admin/product_form.html", form=form, mode="Edit", product=product)

        product.category_id = form.category_id.data
        product.name = form.name.data.strip()
        product.sku = sku
        product.brand = form.brand.data.strip()
        product.short_description = (form.short_description.data or "").strip() or None
        product.description = form.description.data.strip()
        product.price = form.price.data
        product.discount_percentage = form.discount_percentage.data or Decimal("0.00")
        product.stock = form.stock.data
        product.image_url = image_path
        product.is_featured = form.is_featured.data
        product.is_trending = form.is_trending.data
        product.is_new_arrival = form.is_new_arrival.data
        product.is_active = form.is_active.data

        db.session.commit()
        sync_product_to_vector_store(product)
        flash(f"Updated '{product.name}' successfully.", "success")
        return redirect(url_for("admin.products"))

    return render_template("admin/product_form.html", form=form, mode="Edit", product=product)


@admin_bp.route("/products/<int:product_id>/stock", methods=["POST"])
@admin_required
def update_stock(product_id: int):
    product = Product.query.get_or_404(product_id)
    try:
        new_stock = max(0, int(request.form.get("stock", product.stock)))
    except (TypeError, ValueError):
        flash("Invalid stock quantity.", "danger")
        return redirect(url_for("admin.products"))

    product.stock = new_stock
    db.session.commit()
    sync_product_to_vector_store(product)
    flash(f"Stock updated for {product.name}: {new_stock} unit(s).", "success")
    return redirect(url_for("admin.products"))


@admin_bp.route("/products/<int:product_id>/delete", methods=["POST"])
@admin_required
def delete_product(product_id: int):
    product = Product.query.get_or_404(product_id)
    if OrderItem.query.filter_by(product_id=product.id).first():
        # Preserve historical order integrity by archiving instead of hard-deleting referenced rows
        product.is_active = False
        db.session.commit()
        remove_product_from_vector_store(product.id)
        flash(f"'{product.name}' has past orders, so it was archived (hidden from storefront).", "warning")
    else:
        pid = product.id
        db.session.delete(product)
        db.session.commit()
        remove_product_from_vector_store(pid)
        flash(f"Product '{product.name}' deleted.", "info")
    return redirect(url_for("admin.products"))


@admin_bp.route("/categories/add", methods=["POST"])
@admin_required
def add_category():
    form = CategoryForm()
    if form.validate_on_submit():
        name = form.name.data.strip()
        slug = slugify(name)
        if Category.query.filter(or_(Category.name == name, Category.slug == slug)).first():
            flash("A category with that name already exists.", "warning")
        else:
            db.session.add(
                Category(
                    name=name,
                    slug=slug,
                    description=(form.description.data or "").strip() or None,
                    icon=form.icon.data.strip() or "bi-grid",
                    is_active=form.is_active.data,
                )
            )
            db.session.commit()
            flash(f"Category '{name}' created.", "success")
    else:
        flash("Please provide a valid category name.", "danger")
    return redirect(url_for("admin.products"))


@admin_bp.route("/categories/<int:category_id>/delete", methods=["POST"])
@admin_required
def delete_category(category_id: int):
    category = Category.query.get_or_404(category_id)
    if category.products.count() > 0:
        flash("Cannot delete a category that still contains products.", "warning")
        return redirect(url_for("admin.products"))
    db.session.delete(category)
    db.session.commit()
    flash(f"Category '{category.name}' deleted.", "info")
    return redirect(url_for("admin.products"))


@admin_bp.route("/orders")
@admin_required
def orders():
    status_filter = (request.args.get("status") or "").strip()
    query = Order.query.order_by(Order.created_at.desc())
    if status_filter and status_filter in Order.VALID_STATUSES:
        query = query.filter_by(status=status_filter)
    all_orders = query.all()
    return render_template(
        "admin/orders.html",
        orders=all_orders,
        status_filter=status_filter,
        valid_statuses=Order.VALID_STATUSES,
    )


@admin_bp.route("/orders/<int:order_id>/status", methods=["POST"])
@admin_required
def update_order_status(order_id: int):
    order = Order.query.get_or_404(order_id)
    new_status = (request.form.get("status") or "").strip()
    if new_status not in Order.VALID_STATUSES:
        flash("Invalid order status.", "danger")
        return redirect(url_for("admin.orders"))

    prev_status = order.status
    if new_status == "Cancelled" and prev_status != "Cancelled":
        was_stock_deducted = order.payment_method == "COD" or order.payment_status == "Paid"
        if was_stock_deducted:
            for item in order.items:
                product = db.session.get(Product, item.product_id)
                if product:
                    product.stock += item.quantity
        if order.payment_status == "Paid":
            order.payment_status = "Refunded"
        order.cancelled_reason = (request.form.get("reason") or "Cancelled by Admin").strip()
    elif new_status == "Delivered" and order.payment_method == "COD":
        order.payment_status = "Paid"

    order.status = new_status
    db.session.commit()
    flash(f"Order {order.order_number} updated to '{new_status}'.", "success")
    return redirect(url_for("admin.orders"))


@admin_bp.route("/customers")
@admin_required
def customers():
    users = User.query.order_by(User.created_at.desc()).all()
    return render_template("admin/customers.html", customers=users)


@admin_bp.route("/customers/<int:user_id>")
@admin_required
def customer_detail(user_id: int):
    customer = User.query.get_or_404(user_id)
    customer_orders = customer.orders.order_by(Order.created_at.desc()).all()
    customer_addresses = customer.addresses.all()
    return render_template(
        "admin/customer_detail.html",
        customer=customer,
        orders=customer_orders,
        addresses=customer_addresses,
    )


@admin_bp.route("/customers/<int:user_id>/toggle-status", methods=["POST"])
@admin_required
def toggle_customer_status(user_id: int):
    customer = User.query.get_or_404(user_id)
    customer.is_active = not customer.is_active
    db.session.commit()
    state = "activated" if customer.is_active else "suspended"
    flash(f"Customer account {customer.email} has been {state}.", "info")
    return redirect(request.referrer or url_for("admin.customers"))


@admin_bp.route("/coupons", methods=["GET", "POST"])
@admin_required
def coupons():
    form = CouponForm()
    if form.validate_on_submit():
        code = form.code.data.strip().upper()
        if Coupon.query.filter_by(code=code).first():
            flash(f"Coupon code '{code}' already exists.", "danger")
        else:
            try:
                expiry_dt = datetime.strptime(form.expiry_date.data.strip(), "%Y-%m-%d").replace(
                    hour=23, minute=59, second=59
                )
            except ValueError:
                flash("Expiry date must use YYYY-MM-DD format.", "danger")
                return redirect(url_for("admin.coupons"))

            db.session.add(
                Coupon(
                    code=code,
                    description=(form.description.data or "").strip() or None,
                    discount_percentage=form.discount_percentage.data,
                    min_order_amount=form.min_order_amount.data or Decimal("0.00"),
                    max_discount_amount=form.max_discount_amount.data,
                    expiry_date=expiry_dt,
                    usage_limit=form.usage_limit.data,
                    is_active=form.is_active.data,
                )
            )
            db.session.commit()
            flash(f"Coupon '{code}' created!", "success")
            return redirect(url_for("admin.coupons"))

    all_coupons = Coupon.query.order_by(Coupon.created_at.desc()).all()
    return render_template("admin/coupons.html", coupons=all_coupons, form=form)


@admin_bp.route("/coupons/<int:coupon_id>/edit", methods=["POST"])
@admin_required
def edit_coupon(coupon_id: int):
    coupon = Coupon.query.get_or_404(coupon_id)
    try:
        coupon.discount_percentage = Decimal(request.form.get("discount_percentage", coupon.discount_percentage))
        coupon.min_order_amount = Decimal(request.form.get("min_order_amount", coupon.min_order_amount))
        coupon.usage_limit = int(request.form.get("usage_limit", coupon.usage_limit))
        expiry_raw = (request.form.get("expiry_date") or "").strip()
        if expiry_raw:
            coupon.expiry_date = datetime.strptime(expiry_raw, "%Y-%m-%d").replace(
                hour=23, minute=59, second=59
            )
        coupon.is_active = request.form.get("is_active") == "on"
        db.session.commit()
        flash(f"Coupon '{coupon.code}' updated.", "success")
    except Exception as exc:
        db.session.rollback()
        flash(f"Could not update coupon: {exc}", "danger")
    return redirect(url_for("admin.coupons"))


@admin_bp.route("/coupons/<int:coupon_id>/delete", methods=["POST"])
@admin_required
def delete_coupon(coupon_id: int):
    coupon = Coupon.query.get_or_404(coupon_id)
    db.session.delete(coupon)
    db.session.commit()
    flash(f"Coupon '{coupon.code}' deleted.", "info")
    return redirect(url_for("admin.coupons"))

