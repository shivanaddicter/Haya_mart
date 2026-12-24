"""Live SQLAlchemy/MySQL data service for HAYA MART AI assistant (single source of truth)."""

from decimal import Decimal
from sqlalchemy import or_
from app.models import Category, Coupon, Order, Product, utcnow


def fetch_all_active_products() -> list[Product]:
    """Fetch all active products with their categories from MySQL."""
    return (
        Product.query.join(Category, Product.category_id == Category.id)
        .filter(Product.is_active.is_(True), Category.is_active.is_(True))
        .order_by(Product.id.asc())
        .all()
    )


def get_all_products_live() -> list[dict]:
    """Return live serialized records for every active product in MySQL."""
    return [serialize_product_live(p) for p in fetch_all_active_products()]


def product_to_document_text(product: Product) -> str:
    """Serialize a Product ORM record into rich searchable RAG text."""
    cat_name = product.category.name if product.category else "Accessories"
    stock_label = f"In Stock ({product.stock} units available)" if product.stock > 0 else "Out of Stock"
    tags = []
    if product.is_featured:
        tags.append("Featured")
    if product.is_trending:
        tags.append("Trending")
    if product.is_new_arrival:
        tags.append("New Arrival")
    tag_str = ", ".join(tags) if tags else "Standard Catalog"

    return (
        f"Product Name: {product.name}\n"
        f"SKU: {product.sku}\n"
        f"Brand: {product.brand}\n"
        f"Category: {cat_name}\n"
        f"Price: ₹{product.price:.2f} | Discount: {product.discount_percentage:.0f}% | "
        f"Final Selling Price: ₹{product.final_price:.2f}\n"
        f"Availability: {stock_label}\n"
        f"Rating: {float(product.rating_avg or 0):.1f}/5 ({product.review_count} reviews)\n"
        f"Collections: {tag_str}\n"
        f"Highlights: {product.short_description or ''}\n"
        f"Specifications & Description: {product.description}"
    )


def serialize_product_live(product: Product) -> dict:
    """Return verified live product fields from MySQL for API responses and prompt context."""
    return {
        "id": product.id,
        "name": product.name,
        "sku": product.sku,
        "brand": product.brand,
        "category": product.category.name if product.category else "General",
        "price": float(product.price),
        "discount_percentage": float(product.discount_percentage),
        "final_price": float(product.final_price),
        "stock": int(product.stock),
        "in_stock": bool(product.in_stock),
        "rating_avg": float(product.rating_avg or 0),
        "review_count": int(product.review_count or 0),
        "is_featured": bool(product.is_featured),
        "is_trending": bool(product.is_trending),
        "is_new_arrival": bool(product.is_new_arrival),
        "short_description": product.short_description or "",
        "description": product.description or "",
        "image_url": product.image_url,
        "url": f"/product/{product.id}",
    }


def get_recommended_products_live(tag: str | None = None, limit: int = 5) -> list[dict]:
    """Fetch curated live recommendations by collection tag (featured, trending, new, deals)."""
    query = Product.query.join(Category).filter(
        Product.is_active.is_(True), Category.is_active.is_(True), Product.stock > 0
    )
    if tag == "featured":
        query = query.filter(Product.is_featured.is_(True)).order_by(Product.rating_avg.desc())
    elif tag == "trending":
        query = query.filter(Product.is_trending.is_(True)).order_by(Product.rating_avg.desc())
    elif tag == "new":
        query = query.filter(Product.is_new_arrival.is_(True)).order_by(Product.created_at.desc())
    elif tag == "deals":
        query = query.order_by(Product.discount_percentage.desc(), Product.rating_avg.desc())
    else:
        query = query.order_by(Product.is_featured.desc(), Product.rating_avg.desc())

    return [serialize_product_live(p) for p in query.limit(limit).all()]


def verify_products_live(product_ids: list[int]) -> list[dict]:
    """Re-query MySQL by product IDs so prices, discounts, and stock are always 100% live."""
    if not product_ids:
        return []
    rows = (
        Product.query.filter(Product.id.in_(product_ids), Product.is_active.is_(True))
        .all()
    )
    by_id = {p.id: serialize_product_live(p) for p in rows}
    return [by_id[pid] for pid in product_ids if pid in by_id]


def search_products_live(
    keyword_terms: list[str] | None = None,
    max_price: Decimal | None = None,
    min_price: Decimal | None = None,
    in_stock_only: bool = False,
    limit: int = 8,
) -> list[dict]:
    """Deterministic SQLAlchemy query over live products with optional budget and keyword filters."""
    query = Product.query.join(Category).filter(
        Product.is_active.is_(True), Category.is_active.is_(True)
    )

    if in_stock_only:
        query = query.filter(Product.stock > 0)

    if keyword_terms:
        or_clauses = []
        for term in keyword_terms:
            like_term = f"%{term}%"
            or_clauses.extend(
                [
                    Product.name.ilike(like_term),
                    Product.brand.ilike(like_term),
                    Product.short_description.ilike(like_term),
                    Product.description.ilike(like_term),
                    Category.name.ilike(like_term),
                    Product.sku.ilike(like_term),
                ]
            )
        if or_clauses:
            query = query.filter(or_(*or_clauses))

    effective_price = Product.price * (100 - Product.discount_percentage) / 100
    if max_price is not None:
        query = query.filter(effective_price <= max_price)
    if min_price is not None:
        query = query.filter(effective_price >= min_price)

    fetch_limit = max(limit * 5, 25) if keyword_terms else limit
    products = query.order_by(effective_price.asc(), Product.rating_avg.desc()).limit(fetch_limit).all()

    if keyword_terms and max_price is None and min_price is None:
        def _relevance(prod: Product) -> tuple[int, int, float]:
            name_low = prod.name.lower()
            full_low = f"{prod.name} {prod.brand} {prod.category.name if prod.category else ''} {prod.short_description or ''} {prod.description}".lower()
            name_hits = sum(1 for t in keyword_terms if t in name_low)
            full_hits = sum(1 for t in keyword_terms if t in full_low)
            return (name_hits, full_hits, float(prod.rating_avg or 0))

        products.sort(key=_relevance, reverse=True)

    return [serialize_product_live(p) for p in products[:limit]]


def get_active_coupons_live() -> list[dict]:
    """Fetch currently valid, non-expired coupons from MySQL."""
    now = utcnow()
    coupons = (
        Coupon.query.filter(
            Coupon.is_active.is_(True),
            Coupon.expiry_date >= now,
            Coupon.used_count < Coupon.usage_limit,
        )
        .order_by(Coupon.discount_percentage.desc())
        .all()
    )
    return [
        {
            "code": c.code,
            "description": c.description or "",
            "discount_percentage": float(c.discount_percentage),
            "min_order_amount": float(c.min_order_amount),
            "max_discount_amount": float(c.max_discount_amount) if c.max_discount_amount else None,
            "expiry_date": c.expiry_date.strftime("%d %b %Y"),
        }
        for c in coupons
    ]


def get_customer_orders_live(user, order_number_hint: str | None = None, limit: int = 5) -> list[dict]:
    """Strictly return orders belonging ONLY to the authenticated customer account."""
    if not user or not getattr(user, "is_authenticated", False) or getattr(user, "is_admin", False):
        return []

    query = Order.query.filter(Order.user_id == user.id)
    if order_number_hint:
        query = query.filter(Order.order_number.ilike(f"%{order_number_hint}%"))

    orders = query.order_by(Order.created_at.desc()).limit(limit).all()
    return [
        {
            "id": o.id,
            "order_number": o.order_number,
            "status": o.status,
            "payment_method": o.payment_method,
            "payment_status": o.payment_status,
            "total_amount": float(o.total_amount),
            "created_at": o.created_at.strftime("%d %b %Y"),
            "item_count": len(o.items),
            "items": [f"{it.product_name} (x{it.quantity})" for it in o.items],
            "url": f"/order/{o.id}",
        }
        for o in orders
    ]
