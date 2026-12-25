"""Comprehensive end-to-end tests for HAYA MART storefront, checkout, Razorpay, and admin."""

import hashlib
import hmac
import os
import re
import pytest
from sqlalchemy import inspect
from app import create_app
from app.extensions import db
from app.models import Order, Product, User


def _extract_csrf(html_bytes: bytes) -> str:
    html = html_bytes.decode("utf-8", errors="ignore")
    match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html)
    if not match:
        match = re.search(r'meta name="csrf-token" content="([^"]+)"', html)
    assert match, "CSRF token not found in HTML response"
    return match.group(1)


@pytest.fixture()
def app_ctx(tmp_path):
    db_file = tmp_path / "test_hm.db"
    os.environ["TEST_DATABASE_URI"] = f"sqlite:///{db_file}"
    app = create_app("testing", auto_seed=True)
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app_ctx):
    return app_ctx.test_client()


def test_all_13_tables_and_seed_assets_exist(app_ctx):
    expected_tables = {
        "users",
        "admin",
        "products",
        "categories",
        "cart",
        "cart_items",
        "orders",
        "order_items",
        "payments",
        "addresses",
        "coupons",
        "reviews",
        "wishlist",
    }
    with app_ctx.app_context():
        actual_tables = set(inspect(db.engine).get_table_names())
        assert actual_tables.issuperset(expected_tables) if False else expected_tables.issubset(actual_tables)
        assert Product.query.count() == 40
        for product in Product.query.all():
            asset_path = os.path.join(app_ctx.static_folder, product.image_url)
            assert os.path.exists(asset_path), f"Missing asset {asset_path}"


def test_homepage_catalog_details_reviews_wishlist_and_newsletter(client, app_ctx):
    res = client.get("/")
    assert res.status_code == 200
    assert b"HAYA" in res.data
    assert b"Customer Login" in res.data
    assert b"Admin Login" in res.data
    assert b"Featured Products" in res.data
    assert b"Trending Products" in res.data
    assert b"New Arrivals" in res.data

    res_shop = client.get("/products?q=Chronos&sort=price_asc")
    assert res_shop.status_code == 200
    assert b"Chronos X1" in res_shop.data

    # Login customer
    login_page = client.get("/login")
    csrf = _extract_csrf(login_page.data)
    client.post(
        "/login",
        data={"csrf_token": csrf, "email": "customer@hayamart.com", "password": "Customer@123"},
    )

    with app_ctx.app_context():
        product = Product.query.filter_by(sku="HM-WRK-003").first()
        prod_id = product.id

    # Product details + review submission + wishlist toggle
    detail_page = client.get(f"/product/{prod_id}")
    assert detail_page.status_code == 200
    csrf = _extract_csrf(detail_page.data)

    res_rev = client.post(
        f"/product/{prod_id}",
        data={
            "csrf_token": csrf,
            "rating": "5",
            "title": "Crisp gasket typing sound",
            "comment": "Zero metallic ping and solid battery endurance.",
        },
        follow_redirects=True,
    )
    assert b"Crisp gasket typing sound" in res_rev.data

    res_wish = client.post(
        f"/wishlist/toggle/{prod_id}",
        headers={"X-CSRFToken": csrf, "X-Requested-With": "XMLHttpRequest"},
    )
    assert res_wish.status_code == 200
    assert res_wish.get_json()["in_wishlist"] is True

    # Newsletter subscription
    res_news = client.post(
        "/newsletter/subscribe",
        json={"email": "subscriber@example.com"},
        headers={"X-CSRFToken": csrf, "X-Requested-With": "XMLHttpRequest"},
    )
    assert res_news.status_code == 200
    assert res_news.get_json()["success"] is True


def test_customer_registration_login_profile_and_password_reset(client, app_ctx):
    reg_page = client.get("/register")
    csrf = _extract_csrf(reg_page.data)
    res = client.post(
        "/register",
        data={
            "csrf_token": csrf,
            "full_name": "Riya Kapoor",
            "email": "riya@example.com",
            "phone": "+91 9811122233",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Welcome to HAYA MART" in res.data

    # Add shipping address in profile
    prof_page = client.get("/profile")
    csrf = _extract_csrf(prof_page.data)
    res_addr = client.post(
        "/profile/addresses/add",
        data={
            "csrf_token": csrf,
            "label": "Office",
            "full_name": "Riya Kapoor",
            "phone": "+91 9811122233",
            "address_line1": "21 Cyber Hub",
            "city": "Gurugram",
            "state": "Haryana",
            "postal_code": "122002",
            "country": "India",
            "is_default": "y",
        },
        follow_redirects=True,
    )
    assert b"Shipping address added successfully" in res_addr.data

    client.get("/logout", follow_redirects=True)

    # Forgot password & Reset password
    fp_page = client.get("/forgot-password")
    csrf = _extract_csrf(fp_page.data)
    client.post(
        "/forgot-password",
        data={"csrf_token": csrf, "email": "riya@example.com"},
        follow_redirects=True,
    )

    with app_ctx.app_context():
        user = User.query.filter_by(email="riya@example.com").first()
        assert user.reset_token is not None
        token = user.reset_token

    rp_page = client.get(f"/reset-password/{token}")
    csrf = _extract_csrf(rp_page.data)
    res_rp = client.post(
        f"/reset-password/{token}",
        data={
            "csrf_token": csrf,
            "password": "NewPassword@123",
            "confirm_password": "NewPassword@123",
        },
        follow_redirects=True,
    )
    assert b"Password updated successfully" in res_rp.data


def test_cart_coupon_razorpay_checkout_order_invoice_and_authorization(client, app_ctx):
    # Login seeded customer
    login_page = client.get("/login")
    csrf = _extract_csrf(login_page.data)
    client.post(
        "/login",
        data={"csrf_token": csrf, "email": "customer@hayamart.com", "password": "Customer@123"},
        follow_redirects=True,
    )

    with app_ctx.app_context():
        product = Product.query.filter_by(sku="HM-AUD-001").first()
        prod_id = product.id
        initial_stock = product.stock

    cart_page = client.get("/cart")
    csrf = _extract_csrf(cart_page.data)
    res_add = client.post(
        f"/add-to-cart/{prod_id}",
        json={"quantity": 2},
        headers={"X-CSRFToken": csrf, "X-Requested-With": "XMLHttpRequest"},
    )
    assert res_add.status_code == 200
    assert res_add.get_json()["cart_count"] == 2

    # Update cart quantity to 1 then back to 2
    res_upd = client.post(
        f"/update-cart/{prod_id}",
        data={"csrf_token": csrf, "quantity": "1"},
        follow_redirects=True,
    )
    assert b"Cart quantity updated" in res_upd.data
    client.post(
        f"/update-cart/{prod_id}",
        data={"csrf_token": csrf, "quantity": "2"},
        follow_redirects=True,
    )

    res_coupon = client.post(
        "/cart/apply-coupon",
        data={"csrf_token": csrf, "coupon_code": "HAYA10"},
        follow_redirects=True,
    )
    assert b"HAYA10 applied" in res_coupon.data

    checkout_page = client.get("/checkout")
    assert checkout_page.status_code == 200
    csrf = _extract_csrf(checkout_page.data)

    with app_ctx.app_context():
        user = User.query.filter_by(email="customer@hayamart.com").first()
        addr_id = user.addresses.first().id

    res_place = client.post(
        "/place-order",
        data={
            "csrf_token": csrf,
            "address_id": str(addr_id),
            "email": "customer@hayamart.com",
            "payment_method": "RAZORPAY",
        },
        follow_redirects=True,
    )
    assert res_place.status_code == 200
    assert b"Online Payment &amp; UPI QR" in res_place.data
    assert b"data:image/png;base64," in res_place.data
    assert b"hayamart@razorpay" in res_place.data

    with app_ctx.app_context():
        order = Order.query.order_by(Order.id.desc()).first()
        payment = order.payments[0]
        order_id = order.id
        rzp_order_id = payment.razorpay_order_id
        secret = app_ctx.config["SECRET_KEY"]

    # Tampered signature rejected
    res_bad_sig = client.post(
        "/payment/verify",
        json={
            "order_id": order_id,
            "razorpay_order_id": rzp_order_id,
            "razorpay_payment_id": "pay_fake_123",
            "razorpay_signature": "tampered_signature",
        },
        headers={"X-CSRFToken": csrf},
    )
    assert res_bad_sig.status_code == 400

    # Valid signature accepted
    rzp_payment_id = "pay_valid_999"
    valid_sig = hmac.new(
        secret.encode("utf-8"),
        f"{rzp_order_id}|{rzp_payment_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    res_good_sig = client.post(
        "/payment/verify",
        json={
            "order_id": order_id,
            "razorpay_order_id": rzp_order_id,
            "razorpay_payment_id": rzp_payment_id,
            "razorpay_signature": valid_sig,
        },
        headers={"X-CSRFToken": csrf},
    )
    assert res_good_sig.status_code == 200

    with app_ctx.app_context():
        assert db.session.get(Product, prod_id).stock == initial_stock - 2

    res_inv = client.get(f"/order/{order_id}/invoice?download=1")
    assert res_inv.status_code == 200
    assert "attachment;" in res_inv.headers.get("Content-Disposition", "")

    # Another user cannot view this customer's order
    client.get("/logout")
    reg_page = client.get("/register")
    csrf2 = _extract_csrf(reg_page.data)
    client.post(
        "/register",
        data={
            "csrf_token": csrf2,
            "full_name": "Other User",
            "email": "other@example.com",
            "phone": "+91 9000011111",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
    )
    assert client.get(f"/order/{order_id}").status_code == 403
    assert client.get(f"/order/{order_id}/invoice").status_code == 403


def test_admin_security_and_full_management(client, app_ctx):
    assert client.get("/admin/").status_code == 302

    login_page = client.get("/login")
    csrf = _extract_csrf(login_page.data)
    client.post(
        "/login",
        data={"csrf_token": csrf, "email": "customer@hayamart.com", "password": "Customer@123"},
    )
    assert client.get("/admin/").status_code == 403
    client.get("/logout")

    admin_login = client.get("/admin/login")
    csrf = _extract_csrf(admin_login.data)
    res_admin = client.post(
        "/admin/login",
        data={"csrf_token": csrf, "username": "admin", "password": "Admin@12345"},
        follow_redirects=True,
    )
    assert res_admin.status_code == 200
    assert b"Store Analytics" in res_admin.data

    # Add Product via Admin
    add_page = client.get("/admin/products/add")
    csrf = _extract_csrf(add_page.data)
    with app_ctx.app_context():
        from app.models import Category

        cat_id = Category.query.first().id

    res_prod = client.post(
        "/admin/products/add",
        data={
            "csrf_token": csrf,
            "name": "HAYA Studio Amp X",
            "sku": "HM-TEST-900",
            "brand": "HAYA Audio",
            "category_id": str(cat_id),
            "short_description": "Balanced desktop DAC/Amp",
            "description": "High-power balanced desktop headphone amplifier with electric blue volume ring.",
            "price": "12999",
            "discount_percentage": "10",
            "stock": "14",
            "is_featured": "y",
            "is_active": "y",
        },
        follow_redirects=True,
    )
    assert b"HAYA Studio Amp X" in res_prod.data

    # Update order status in admin
    orders_page = client.get("/admin/orders")
    assert orders_page.status_code == 200
    csrf = _extract_csrf(orders_page.data)
    with app_ctx.app_context():
        order_id = Order.query.first().id

    res_ord = client.post(
        f"/admin/orders/{order_id}/status",
        data={"csrf_token": csrf, "status": "Shipped"},
        follow_redirects=True,
    )
    assert b"Shipped" in res_ord.data

    # Create coupon in admin
    coupons_page = client.get("/admin/coupons")
    csrf = _extract_csrf(coupons_page.data)
    res_cp = client.post(
        "/admin/coupons",
        data={
            "csrf_token": csrf,
            "code": "BLACKBLUE30",
            "description": "Admin test coupon",
            "discount_percentage": "30",
            "min_order_amount": "500",
            "usage_limit": "50",
            "expiry_date": "2028-12-31",
            "is_active": "y",
        },
        follow_redirects=True,
    )
    assert b"BLACKBLUE30" in res_cp.data


def test_login_pages_hide_credentials_and_login_to_payment_flow_works(client, app_ctx):
    # 1. Verify login pages do NOT expose demo/seeded usernames or passwords
    cust_login_html = client.get("/login").data
    assert b"Demo Customer" not in cust_login_html
    assert b"Customer@123" not in cust_login_html
    assert b"customer@hayamart.com" not in cust_login_html

    adm_login_html = client.get("/admin/login").data
    assert b"Seeded Admin" not in adm_login_html
    assert b"Admin@12345" not in adm_login_html
    assert b"admin@hayamart.com" not in adm_login_html

    # 2. Register a fresh customer account
    reg_page = client.get("/register")
    csrf = _extract_csrf(reg_page.data)
    res_reg = client.post(
        "/register",
        data={
            "csrf_token": csrf,
            "full_name": "Kiran Rao",
            "email": "kiran.pay@example.com",
            "phone": "+91 9822233344",
            "password": "StrongPass@99",
            "confirm_password": "StrongPass@99",
        },
        follow_redirects=True,
    )
    assert res_reg.status_code == 200

    with app_ctx.app_context():
        prod_id = Product.query.filter_by(sku="HM-PWR-027").first().id

    # Add item to cart while logged in
    shop_page = client.get("/products")
    csrf = _extract_csrf(shop_page.data)
    res_add = client.post(
        f"/add-to-cart/{prod_id}",
        json={"quantity": 1},
        headers={"X-CSRFToken": csrf, "X-Requested-With": "XMLHttpRequest"},
    )
    assert res_add.status_code == 200

    # Log out and verify accessing /checkout redirects to /login?next=/checkout
    client.get("/logout")
    res_chk_anon = client.get("/checkout", follow_redirects=False)
    assert res_chk_anon.status_code == 302
    assert "/login?next=/checkout" in res_chk_anon.headers["Location"]

    # Log in via /login?next=/checkout and land directly on checkout
    login_next_page = client.get("/login?next=/checkout")
    csrf = _extract_csrf(login_next_page.data)
    res_login_chk = client.post(
        "/login?next=/checkout",
        data={
            "csrf_token": csrf,
            "email": "kiran.pay@example.com",
            "password": "StrongPass@99",
        },
        follow_redirects=True,
    )
    assert res_login_chk.status_code == 200
    assert b"Shipping &amp; Payment" in res_login_chk.data

    # Place Online Payment (UPI QR / Razorpay) order with new address
    csrf = _extract_csrf(res_login_chk.data)
    res_place = client.post(
        "/place-order",
        data={
            "csrf_token": csrf,
            "address_id": "0",
            "full_name": "Kiran Rao",
            "phone": "+91 9822233344",
            "email": "kiran.pay@example.com",
            "address_line1": "18 MG Road",
            "city": "Chennai",
            "state": "Tamil Nadu",
            "postal_code": "600001",
            "country": "India",
            "save_address": "y",
            "payment_method": "RAZORPAY",
        },
        follow_redirects=True,
    )
    assert res_place.status_code == 200
    assert b"Online Payment &amp; UPI QR" in res_place.data

    with app_ctx.app_context():
        order = Order.query.order_by(Order.id.desc()).first()
        order_id = order.id

    # Log out, visit /order/<id>/pay -> redirected to /login?next=/order/<id>/pay -> log back in -> pay via HTML form
    client.get("/logout")
    res_pay_anon = client.get(f"/order/{order_id}/pay", follow_redirects=False)
    assert res_pay_anon.status_code == 302
    assert f"/login?next=/order/{order_id}/pay" in res_pay_anon.headers["Location"]

    pay_login = client.get(f"/login?next=/order/{order_id}/pay")
    csrf = _extract_csrf(pay_login.data)
    res_pay_page = client.post(
        f"/login?next=/order/{order_id}/pay",
        data={
            "csrf_token": csrf,
            "email": "kiran.pay@example.com",
            "password": "StrongPass@99",
        },
        follow_redirects=True,
    )
    assert res_pay_page.status_code == 200
    assert b"I Have Paid" in res_pay_page.data

    # Extract form fields from payment_razorpay.html and submit payment verification form
    html = res_pay_page.data.decode("utf-8")
    rzp_order_id = re.search(r'name="razorpay_order_id" value="([^"]+)"', html).group(1)
    rzp_payment_id = re.search(r'name="razorpay_payment_id" value="([^"]+)"', html).group(1)
    rzp_signature = re.search(r'name="razorpay_signature" value="([^"]+)"', html).group(1)
    csrf = _extract_csrf(res_pay_page.data)

    res_verified = client.post(
        "/payment/verify",
        data={
            "csrf_token": csrf,
            "order_id": str(order_id),
            "razorpay_order_id": rzp_order_id,
            "razorpay_payment_id": rzp_payment_id,
            "razorpay_signature": rzp_signature,
        },
        follow_redirects=True,
    )
    assert res_verified.status_code == 200
    assert b"Payment verified!" in res_verified.data

    with app_ctx.app_context():
        confirmed = db.session.get(Order, order_id)
        assert confirmed.payment_status == "Paid"
        assert confirmed.status == "Confirmed"


def test_vercel_proxy_next_redirect_and_postgres_url_normalization(client, app_ctx):
    from config import _normalize_db_url

    assert (
        _normalize_db_url("postgres://u:p@ep-cool.neon.tech/neondb?sslmode=require")
        == "postgresql+psycopg://u:p@ep-cool.neon.tech/neondb?sslmode=require"
    )
    assert (
        _normalize_db_url("postgresql://u:p@host/db")
        == "postgresql+psycopg://u:p@host/db"
    )

    # Register user and remain logged in, then visit /login?next=/cart -> preserves next URL
    reg_page = client.get("/register")
    csrf = _extract_csrf(reg_page.data)
    res_reg = client.post(
        "/register",
        data={
            "csrf_token": csrf,
            "full_name": "Meera Nair",
            "email": "meera@example.com",
            "phone": "+91 9000011122",
            "password": "MeeraPass@123",
            "confirm_password": "MeeraPass@123",
        },
        follow_redirects=False,
    )
    assert res_reg.status_code == 302

    res_already = client.get("/login?next=/cart", follow_redirects=False)
    assert res_already.status_code == 302
    assert "/cart" in res_already.headers["Location"]

    health = client.get("/api/ai/health").get_json()
    assert health["success"] is True
    assert "database_backend" in health
    assert health["database_persistent"] is True


def test_login_option_only_on_home_and_guest_cart_to_checkout(client, app_ctx):
    # Home page shows Customer Login, Admin Login, and Register
    home = client.get("/")
    assert home.status_code == 200
    assert b"Customer Login" in home.data
    assert b"Admin Login" in home.data

    # Catalog, Product Details, and Cart do NOT display navbar/review login prompts
    shop = client.get("/products")
    assert shop.status_code == 200
    assert b"Customer Login" not in shop.data
    assert b"Admin Login" not in shop.data

    with app_ctx.app_context():
        prod_id = Product.query.filter_by(sku="HM-AUD-001").first().id

    detail = client.get(f"/product/{prod_id}")
    assert detail.status_code == 200
    assert b"Customer Login" not in detail.data
    assert b"Admin Login" not in detail.data
    assert b"Sign In to" not in detail.data

    # Guest can add to cart, view cart, update qty, and apply coupon without redirecting to /login
    csrf = _extract_csrf(shop.data)
    res_add = client.post(
        f"/add-to-cart/{prod_id}",
        json={"quantity": 2},
        headers={"X-CSRFToken": csrf, "X-Requested-With": "XMLHttpRequest"},
    )
    assert res_add.status_code == 200
    assert res_add.get_json()["cart_count"] == 2

    cart_page = client.get("/cart")
    assert cart_page.status_code == 200
    assert b"Customer Login" not in cart_page.data
    assert b"HAYA Pulse ANC" in cart_page.data

    csrf_cart = _extract_csrf(cart_page.data)
    res_coupon = client.post(
        "/cart/apply-coupon",
        data={"csrf_token": csrf_cart, "coupon_code": "HAYA10"},
        follow_redirects=True,
    )
    assert res_coupon.status_code == 200
    assert b"HAYA10 applied" in res_coupon.data

    # When guest clicks Checkout and logs in, guest cart & coupon merge into persisted DB cart
    chk_login = client.get("/login?next=/checkout")
    csrf_login = _extract_csrf(chk_login.data)
    res_chk = client.post(
        "/login?next=/checkout",
        data={
            "csrf_token": csrf_login,
            "email": "customer@hayamart.com",
            "password": "Customer@123",
        },
        follow_redirects=True,
    )
    assert res_chk.status_code == 200
    assert b"Shipping &amp; Payment" in res_chk.data
    assert b"HAYA Pulse ANC" in res_chk.data
