"""SQLAlchemy ORM models for all 13 HAYA MART database tables."""

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash
from app.extensions import db, login_manager


def utcnow() -> datetime:
    """Return naive UTC datetime compatible with MySQL DATETIME columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _money(value) -> Decimal:
    """Round monetary values cleanly to 2 decimal places."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class User(UserMixin, db.Model):
    """Customer user account stored in `users`."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(20), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    reset_token = db.Column(db.String(128), nullable=True)
    reset_token_expiry = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    addresses = db.relationship(
        "Address", back_populates="user", cascade="all, delete-orphan", lazy="dynamic"
    )
    cart = db.relationship(
        "Cart", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    orders = db.relationship("Order", back_populates="user", lazy="dynamic")
    reviews = db.relationship(
        "Review", back_populates="user", cascade="all, delete-orphan", lazy="dynamic"
    )
    wishlist_items = db.relationship(
        "Wishlist", back_populates="user", cascade="all, delete-orphan", lazy="dynamic"
    )
    payments = db.relationship("Payment", back_populates="user", lazy="dynamic")

    @property
    def is_admin(self) -> bool:
        return False

    def get_id(self) -> str:
        return f"user:{self.id}"

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def __repr__(self) -> str:
        return f"<User {self.email}>"


class Admin(UserMixin, db.Model):
    """Administrator account stored in `admin`."""

    __tablename__ = "admin"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(40), default="superadmin", nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    last_login = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    @property
    def is_admin(self) -> bool:
        return True

    def get_id(self) -> str:
        return f"admin:{self.id}"

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def __repr__(self) -> str:
        return f"<Admin {self.username}>"


@login_manager.user_loader
def load_user(user_id: str):
    """Load either a customer User or Admin from prefixed Flask-Login session ID."""
    if not user_id or ":" not in user_id:
        return None
    role, raw_id = user_id.split(":", 1)
    if not raw_id.isdigit():
        return None
    pk = int(raw_id)
    if role == "admin":
        admin = db.session.get(Admin, pk)
        return admin if admin and admin.is_active else None
    if role == "user":
        user = db.session.get(User, pk)
        return user if user and user.is_active else None
    return None


class Category(db.Model):
    """Product category stored in `categories`."""

    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    slug = db.Column(db.String(120), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=True)
    icon = db.Column(db.String(80), default="bi-grid", nullable=False)
    image_url = db.Column(db.String(500), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    products = db.relationship("Product", back_populates="category", lazy="dynamic")

    def __repr__(self) -> str:
        return f"<Category {self.name}>"


class Product(db.Model):
    """Storefront product stored in `products`."""

    __tablename__ = "products"

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(
        db.Integer, db.ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name = db.Column(db.String(180), nullable=False)
    slug = db.Column(db.String(200), unique=True, nullable=False)
    sku = db.Column(db.String(64), unique=True, nullable=False)
    short_description = db.Column(db.String(280), nullable=True)
    description = db.Column(db.Text, nullable=False)
    brand = db.Column(db.String(100), default="HAYA", nullable=False)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    discount_percentage = db.Column(db.Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    stock = db.Column(db.Integer, default=0, nullable=False)
    image_url = db.Column(db.String(500), nullable=False)
    gallery_images = db.Column(db.Text, nullable=True)
    is_featured = db.Column(db.Boolean, default=False, nullable=False)
    is_trending = db.Column(db.Boolean, default=False, nullable=False)
    is_new_arrival = db.Column(db.Boolean, default=False, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    rating_avg = db.Column(db.Numeric(3, 2), default=Decimal("0.00"), nullable=False)
    review_count = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    category = db.relationship("Category", back_populates="products")
    cart_items = db.relationship(
        "CartItem", back_populates="product", cascade="all, delete-orphan"
    )
    order_items = db.relationship("OrderItem", back_populates="product")
    reviews = db.relationship(
        "Review", back_populates="product", cascade="all, delete-orphan", lazy="dynamic"
    )
    wishlist_entries = db.relationship(
        "Wishlist", back_populates="product", cascade="all, delete-orphan"
    )

    @property
    def final_price(self) -> Decimal:
        """Compute selling price after discount percentage."""
        base = _money(self.price)
        disc = Decimal(str(self.discount_percentage or 0))
        if disc <= 0:
            return base
        factor = (Decimal("100") - disc) / Decimal("100")
        return (base * factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @property
    def savings_amount(self) -> Decimal:
        return _money(self.price) - self.final_price

    @property
    def in_stock(self) -> bool:
        return self.stock > 0 and self.is_active

    def recalculate_rating(self) -> None:
        all_reviews = self.reviews.all()
        self.review_count = len(all_reviews)
        if self.review_count == 0:
            self.rating_avg = Decimal("0.00")
        else:
            total = sum(r.rating for r in all_reviews)
            self.rating_avg = (Decimal(total) / Decimal(self.review_count)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )

    def __repr__(self) -> str:
        return f"<Product {self.name}>"


class Coupon(db.Model):
    """Promotional discount coupon stored in `coupons`."""

    __tablename__ = "coupons"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), unique=True, nullable=False, index=True)
    description = db.Column(db.String(255), nullable=True)
    discount_percentage = db.Column(db.Numeric(5, 2), nullable=False)
    min_order_amount = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    max_discount_amount = db.Column(db.Numeric(10, 2), nullable=True)
    expiry_date = db.Column(db.DateTime, nullable=False)
    usage_limit = db.Column(db.Integer, default=100, nullable=False)
    used_count = db.Column(db.Integer, default=0, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    carts = db.relationship("Cart", back_populates="coupon")
    orders = db.relationship("Order", back_populates="coupon")

    def is_valid_for_subtotal(self, subtotal: Decimal) -> tuple[bool, str]:
        """Validate coupon status, expiry, usage count, and minimum order amount."""
        if not self.is_active:
            return False, "This coupon is currently inactive."
        if self.expiry_date < utcnow():
            return False, "This coupon has expired."
        if self.used_count >= self.usage_limit:
            return False, "This coupon has reached its maximum usage limit."
        if subtotal < _money(self.min_order_amount):
            return (
                False,
                f"Minimum order amount of ₹{_money(self.min_order_amount)} is required for this coupon.",
            )
        return True, "Coupon applied successfully."

    def calculate_discount(self, subtotal: Decimal) -> Decimal:
        """Compute discount amount capped by max_discount_amount if configured."""
        pct = Decimal(str(self.discount_percentage or 0))
        discount = (_money(subtotal) * pct / Decimal("100")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if self.max_discount_amount is not None:
            max_disc = _money(self.max_discount_amount)
            if discount > max_disc:
                discount = max_disc
        return min(discount, _money(subtotal))

    def __repr__(self) -> str:
        return f"<Coupon {self.code}>"


class Cart(db.Model):
    """Persistent shopping cart stored in `cart`."""

    __tablename__ = "cart"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    coupon_id = db.Column(
        db.Integer, db.ForeignKey("coupons.id", ondelete="SET NULL"), nullable=True
    )
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    user = db.relationship("User", back_populates="cart")
    coupon = db.relationship("Coupon", back_populates="carts")
    items = db.relationship(
        "CartItem", back_populates="cart", cascade="all, delete-orphan", lazy="select"
    )

    @property
    def total_quantity(self) -> int:
        return sum(item.quantity for item in self.items)

    @property
    def subtotal(self) -> Decimal:
        return sum((item.line_total for item in self.items), Decimal("0.00"))

    @staticmethod
    def compute_summary(
        subtotal: Decimal,
        item_count: int,
        coupon=None,
        free_shipping_threshold=999.0,
        standard_shipping=79.0,
    ) -> dict:
        """Compute cart pricing summary shared by database carts and guest session carts."""
        sub = _money(subtotal)
        discount = Decimal("0.00")
        coupon_valid = False
        coupon_message = None

        if coupon and sub > 0:
            ok, msg = coupon.is_valid_for_subtotal(sub)
            if ok:
                discount = coupon.calculate_discount(sub)
                coupon_valid = True
                coupon_message = msg
            else:
                coupon_message = msg

        discounted_sub = max(Decimal("0.00"), sub - discount)
        if discounted_sub == Decimal("0.00"):
            shipping_fee = Decimal("0.00")
        elif discounted_sub >= _money(free_shipping_threshold):
            shipping_fee = Decimal("0.00")
        else:
            shipping_fee = _money(standard_shipping)

        tax_amount = (discounted_sub * Decimal("0.18")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        total_amount = (discounted_sub + shipping_fee + tax_amount).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

        return {
            "subtotal": sub,
            "discount_amount": discount,
            "discounted_subtotal": discounted_sub,
            "shipping_fee": shipping_fee,
            "tax_amount": tax_amount,
            "total_amount": total_amount,
            "coupon_valid": coupon_valid,
            "coupon_message": coupon_message,
            "item_count": item_count,
        }

    def summary(self, free_shipping_threshold=999.0, standard_shipping=79.0) -> dict:
        """Calculate complete cart totals including coupon discount, shipping, tax, and grand total."""
        return self.compute_summary(
            subtotal=self.subtotal,
            item_count=self.total_quantity,
            coupon=self.coupon,
            free_shipping_threshold=free_shipping_threshold,
            standard_shipping=standard_shipping,
        )


class CartItem(db.Model):
    """Line item inside a cart stored in `cart_items`."""

    __tablename__ = "cart_items"
    __table_args__ = (db.UniqueConstraint("cart_id", "product_id", name="uq_cart_product"),)

    id = db.Column(db.Integer, primary_key=True)
    cart_id = db.Column(
        db.Integer, db.ForeignKey("cart.id", ondelete="CASCADE"), nullable=False
    )
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False
    )
    quantity = db.Column(db.Integer, default=1, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    cart = db.relationship("Cart", back_populates="items")
    product = db.relationship("Product", back_populates="cart_items")

    @property
    def line_total(self) -> Decimal:
        return (self.product.final_price * self.quantity).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )


class Address(db.Model):
    """Saved customer shipping address stored in `addresses`."""

    __tablename__ = "addresses"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label = db.Column(db.String(40), default="Home", nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    address_line1 = db.Column(db.String(255), nullable=False)
    address_line2 = db.Column(db.String(255), nullable=True)
    city = db.Column(db.String(100), nullable=False)
    state = db.Column(db.String(100), nullable=False)
    postal_code = db.Column(db.String(20), nullable=False)
    country = db.Column(db.String(80), default="India", nullable=False)
    is_default = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    user = db.relationship("User", back_populates="addresses")
    orders = db.relationship("Order", back_populates="address")

    def formatted_address(self) -> str:
        parts = [self.address_line1]
        if self.address_line2:
            parts.append(self.address_line2)
        return ", ".join(parts)


class Order(db.Model):
    """Customer order stored in `orders`."""

    __tablename__ = "orders"

    VALID_STATUSES = ("Pending", "Confirmed", "Processing", "Shipped", "Delivered", "Cancelled")
    CANCELLABLE_STATUSES = ("Pending", "Confirmed", "Processing")

    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(40), unique=True, nullable=False)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    address_id = db.Column(
        db.Integer, db.ForeignKey("addresses.id", ondelete="SET NULL"), nullable=True
    )
    coupon_id = db.Column(
        db.Integer, db.ForeignKey("coupons.id", ondelete="SET NULL"), nullable=True
    )

    shipping_name = db.Column(db.String(120), nullable=False)
    shipping_phone = db.Column(db.String(20), nullable=False)
    shipping_email = db.Column(db.String(150), nullable=False)
    shipping_address = db.Column(db.String(500), nullable=False)
    shipping_city = db.Column(db.String(100), nullable=False)
    shipping_state = db.Column(db.String(100), nullable=False)
    shipping_postal_code = db.Column(db.String(20), nullable=False)
    shipping_country = db.Column(db.String(80), default="India", nullable=False)

    subtotal = db.Column(db.Numeric(10, 2), nullable=False)
    discount_amount = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    shipping_fee = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    tax_amount = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    total_amount = db.Column(db.Numeric(10, 2), nullable=False)

    status = db.Column(db.String(30), default="Pending", nullable=False, index=True)
    payment_method = db.Column(db.String(30), default="RAZORPAY", nullable=False)
    payment_status = db.Column(db.String(30), default="Pending", nullable=False)
    notes = db.Column(db.Text, nullable=True)
    cancelled_reason = db.Column(db.String(255), nullable=True)

    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    user = db.relationship("User", back_populates="orders")
    address = db.relationship("Address", back_populates="orders")
    coupon = db.relationship("Coupon", back_populates="orders")
    items = db.relationship(
        "OrderItem", back_populates="order", cascade="all, delete-orphan", lazy="select"
    )
    payments = db.relationship(
        "Payment", back_populates="order", cascade="all, delete-orphan", lazy="select"
    )

    @property
    def is_cancellable(self) -> bool:
        return self.status in self.CANCELLABLE_STATUSES

    @property
    def progress_step(self) -> int:
        steps = {
            "Pending": 1,
            "Confirmed": 2,
            "Processing": 3,
            "Shipped": 4,
            "Delivered": 5,
            "Cancelled": 0,
        }
        return steps.get(self.status, 1)


class OrderItem(db.Model):
    """Snapshot of a purchased product stored in `order_items`."""

    __tablename__ = "order_items"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(
        db.Integer, db.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    product_name = db.Column(db.String(180), nullable=False)
    product_image = db.Column(db.String(500), nullable=False)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)
    discount_percentage = db.Column(db.Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    discounted_price = db.Column(db.Numeric(10, 2), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    line_total = db.Column(db.Numeric(10, 2), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    order = db.relationship("Order", back_populates="items")
    product = db.relationship("Product", back_populates="order_items")


class Payment(db.Model):
    """Payment transaction record stored in `payments`."""

    __tablename__ = "payments"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(
        db.Integer, db.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    payment_gateway = db.Column(db.String(40), default="razorpay", nullable=False)
    razorpay_order_id = db.Column(db.String(120), nullable=True, index=True)
    razorpay_payment_id = db.Column(db.String(120), nullable=True)
    razorpay_signature = db.Column(db.String(255), nullable=True)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    currency = db.Column(db.String(10), default="INR", nullable=False)
    status = db.Column(db.String(30), default="Created", nullable=False)
    paid_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    order = db.relationship("Order", back_populates="payments")
    user = db.relationship("User", back_populates="payments")


class Review(db.Model):
    """Customer product review stored in `reviews`."""

    __tablename__ = "reviews"
    __table_args__ = (db.UniqueConstraint("product_id", "user_id", name="uq_review_product_user"),)

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False
    )
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    rating = db.Column(db.Integer, nullable=False)
    title = db.Column(db.String(150), nullable=False)
    comment = db.Column(db.Text, nullable=False)
    is_verified_purchase = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    product = db.relationship("Product", back_populates="reviews")
    user = db.relationship("User", back_populates="reviews")


class Wishlist(db.Model):
    """Saved customer wishlist item stored in `wishlist`."""

    __tablename__ = "wishlist"
    __table_args__ = (db.UniqueConstraint("user_id", "product_id", name="uq_wishlist_user_product"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False
    )
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="wishlist_items")
    product = db.relationship("Product", back_populates="wishlist_entries")

