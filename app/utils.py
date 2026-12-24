"""Shared helper utilities for decorators, slugs, file uploads, and Razorpay verification."""

import hashlib
import hmac
import os
import re
import uuid
from functools import wraps
from flask import abort, current_app, flash, redirect, request, url_for
from flask_login import current_user
from werkzeug.utils import secure_filename


def admin_required(view_func):
    """Protect admin-only routes from unauthenticated users and customer accounts."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            flash("Please sign in with an administrator account.", "warning")
            return redirect(url_for("admin.login", next=request.full_path.rstrip("?")))
        if not getattr(current_user, "is_admin", False):
            flash("Administrator privileges are required to access that area.", "danger")
            abort(403)
        return view_func(*args, **kwargs)

    return wrapped


def customer_required(view_func):
    """Ensure only logged-in customer accounts (not admin accounts) use storefront customer actions."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        if getattr(current_user, "is_admin", False):
            flash("Please sign in with a customer account to shop or manage orders.", "info")
            return redirect(url_for("admin.dashboard"))
        return view_func(*args, **kwargs)

    return wrapped


def slugify(value: str) -> str:
    """Create a URL-safe lowercase slug from any display title."""
    cleaned = re.sub(r"[^\w\s-]", "", value.strip().lower())
    return re.sub(r"[-\s]+", "-", cleaned).strip("-") or f"item-{uuid.uuid4().hex[:6]}"


def allowed_file(filename: str) -> bool:
    """Validate uploaded image extension against ALLOWED_EXTENSIONS."""
    if "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in current_app.config.get("ALLOWED_EXTENSIONS", {"png", "jpg", "jpeg", "webp"})


def save_uploaded_image(file_storage) -> str | None:
    """Persist an uploaded product image safely and return its static relative path."""
    if not file_storage or not file_storage.filename:
        return None
    if not allowed_file(file_storage.filename):
        raise ValueError("Unsupported image format. Allowed: PNG, JPG, JPEG, WEBP, GIF.")

    upload_dir = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_dir, exist_ok=True)
    safe_name = secure_filename(file_storage.filename)
    ext = safe_name.rsplit(".", 1)[1].lower()
    unique_name = f"prod_{uuid.uuid4().hex[:12]}.{ext}"
    target_path = os.path.join(upload_dir, unique_name)
    file_storage.save(target_path)
    return f"images/uploads/{unique_name}"


def verify_razorpay_signature(
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
    secret: str,
) -> bool:
    """Validate Razorpay HMAC-SHA256 signature using constant-time comparison."""
    if not (razorpay_order_id and razorpay_payment_id and razorpay_signature and secret):
        return False
    payload = f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, razorpay_signature)


def generate_order_number() -> str:
    """Create a readable unique order number such as HM-20261218-8F3A12."""
    return f"HM-{uuid.uuid4().hex[:8].upper()}"

