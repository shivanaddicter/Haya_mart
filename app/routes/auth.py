"""Customer authentication, password reset, profile, and address management routes."""

import secrets
from datetime import timedelta
from urllib.parse import urlparse
from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_user, logout_user
from app.extensions import db
from app.forms import (
    AddressForm,
    ForgotPasswordForm,
    LoginForm,
    ProfileForm,
    RegisterForm,
    ResetPasswordForm,
)
from app.models import Address, Cart, User, Wishlist, utcnow
from app.routes.cart import merge_guest_cart_into_user
from app.utils import customer_required

auth_bp = Blueprint("auth", __name__)


def _is_safe_next_url(target: str | None) -> bool:
    if not target:
        return False
    parsed = urlparse(target)
    return not parsed.scheme and not parsed.netloc and target.startswith("/")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated and not current_user.is_admin:
        next_url = request.args.get("next")
        if _is_safe_next_url(next_url):
            return redirect(next_url)
        return redirect(url_for("main.index"))

    form = RegisterForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        if User.query.filter_by(email=email).first():
            flash("An account with this email already exists. Please sign in.", "warning")
            return render_template("register.html", form=form)

        user = User(
            full_name=form.full_name.data.strip(),
            email=email,
            phone=form.phone.data.strip(),
            is_active=True,
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.flush()
        db.session.add(Cart(user_id=user.id))
        db.session.commit()

        login_user(user)
        merge_guest_cart_into_user(user.id)
        flash("Welcome to HAYA MART! Your account has been created.", "success")
        next_url = request.args.get("next")
        if _is_safe_next_url(next_url):
            return redirect(next_url)
        return redirect(url_for("main.index"))

    return render_template("register.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated and not current_user.is_admin:
        next_url = request.args.get("next")
        if _is_safe_next_url(next_url):
            return redirect(next_url)
        return redirect(url_for("main.index"))

    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(form.password.data):
            if not user and current_app.config.get("USING_EPHEMERAL_VERCEL_DB"):
                flash(
                    "Account not found on this temporary Vercel serverless instance. Connect a shared cloud database (Postgres/MySQL) in Vercel Environment Variables so registrations persist across requests.",
                    "danger",
                )
            else:
                flash("Invalid email or password. Please try again.", "danger")
            return render_template("login.html", form=form)
        if not user.is_active:
            flash("Your account has been deactivated. Contact support.", "danger")
            return render_template("login.html", form=form)

        login_user(user, remember=form.remember_me.data)
        if not user.cart:
            db.session.add(Cart(user_id=user.id))
            db.session.commit()
        merge_guest_cart_into_user(user.id)

        flash(f"Welcome back, {user.full_name}!", "success")
        next_url = request.args.get("next")
        if _is_safe_next_url(next_url):
            return redirect(next_url)
        return redirect(url_for("main.index"))

    return render_template("login.html", form=form)


@auth_bp.route("/logout", methods=["GET", "POST"])
def logout():
    logout_user()
    flash("You have been signed out safely.", "info")
    return redirect(url_for("main.index"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    form = ForgotPasswordForm()
    demo_reset_url = None
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email).first()
        if user and user.is_active:
            token = secrets.token_urlsafe(32)
            user.reset_token = token
            user.reset_token_expiry = utcnow() + timedelta(minutes=30)
            db.session.commit()
            if current_app.debug or current_app.testing:
                demo_reset_url = url_for("auth.reset_password", token=token, _external=False)
        flash(
            "If an account exists for that email, a password reset link has been generated (valid for 30 minutes).",
            "info",
        )
    return render_template("forgot_password.html", form=form, demo_reset_url=demo_reset_url)


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token: str):
    user = User.query.filter_by(reset_token=token).first()
    if not user or not user.reset_token_expiry or user.reset_token_expiry < utcnow():
        flash("This password reset link is invalid or has expired.", "danger")
        return redirect(url_for("auth.forgot_password"))

    form = ResetPasswordForm()
    if form.validate_on_submit():
        user.set_password(form.password.data)
        user.reset_token = None
        user.reset_token_expiry = None
        db.session.commit()
        flash("Password updated successfully! You can now sign in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("reset_password.html", form=form, token=token)


@auth_bp.route("/profile", methods=["GET", "POST"])
@customer_required
def profile():
    profile_form = ProfileForm(obj=current_user)
    address_form = AddressForm()

    if request.method == "POST" and request.form.get("form_name") == "profile":
        if profile_form.validate_on_submit():
            current_user.full_name = profile_form.full_name.data.strip()
            current_user.phone = profile_form.phone.data.strip()

            if profile_form.new_password.data:
                if not profile_form.current_password.data or not current_user.check_password(
                    profile_form.current_password.data
                ):
                    flash("Current password is incorrect. Password was not changed.", "danger")
                    return redirect(url_for("auth.profile"))
                current_user.set_password(profile_form.new_password.data)

            db.session.commit()
            flash("Profile details updated successfully.", "success")
            return redirect(url_for("auth.profile"))

    addresses = (
        Address.query.filter_by(user_id=current_user.id)
        .order_by(Address.is_default.desc(), Address.created_at.desc())
        .all()
    )
    wishlist_items = (
        Wishlist.query.filter_by(user_id=current_user.id)
        .order_by(Wishlist.created_at.desc())
        .all()
    )
    return render_template(
        "profile.html",
        profile_form=profile_form,
        address_form=address_form,
        addresses=addresses,
        wishlist_items=wishlist_items,
    )


@auth_bp.route("/profile/addresses/add", methods=["POST"])
@customer_required
def add_address():
    form = AddressForm()
    if form.validate_on_submit():
        make_default = form.is_default.data or (
            Address.query.filter_by(user_id=current_user.id).count() == 0
        )
        if make_default:
            Address.query.filter_by(user_id=current_user.id).update({"is_default": False})

        addr = Address(
            user_id=current_user.id,
            label=form.label.data,
            full_name=form.full_name.data.strip(),
            phone=form.phone.data.strip(),
            address_line1=form.address_line1.data.strip(),
            address_line2=(form.address_line2.data or "").strip() or None,
            city=form.city.data.strip(),
            state=form.state.data.strip(),
            postal_code=form.postal_code.data.strip(),
            country=form.country.data.strip() or "India",
            is_default=make_default,
        )
        db.session.add(addr)
        db.session.commit()
        flash("Shipping address added successfully.", "success")
    else:
        for field, errors in form.errors.items():
            for err in errors:
                flash(f"{field}: {err}", "danger")
    return redirect(url_for("auth.profile"))


@auth_bp.route("/profile/addresses/<int:address_id>/default", methods=["POST"])
@customer_required
def set_default_address(address_id: int):
    addr = Address.query.filter_by(id=address_id, user_id=current_user.id).first_or_404()
    Address.query.filter_by(user_id=current_user.id).update({"is_default": False})
    addr.is_default = True
    db.session.commit()
    flash("Default shipping address updated.", "success")
    return redirect(url_for("auth.profile"))


@auth_bp.route("/profile/addresses/<int:address_id>/delete", methods=["POST"])
@customer_required
def delete_address(address_id: int):
    addr = Address.query.filter_by(id=address_id, user_id=current_user.id).first_or_404()
    was_default = addr.is_default
    db.session.delete(addr)
    db.session.flush()
    if was_default:
        replacement = Address.query.filter_by(user_id=current_user.id).first()
        if replacement:
            replacement.is_default = True
    db.session.commit()
    flash("Address removed.", "info")
    return redirect(url_for("auth.profile"))

