"""Flask-WTF form classes with validation for customer and admin workflows."""

from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import (
    BooleanField,
    DecimalField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Email, EqualTo, Length, NumberRange, Optional


class RegisterForm(FlaskForm):
    full_name = StringField(
        "Full Name",
        validators=[DataRequired(), Length(min=2, max=120)],
    )
    email = StringField(
        "Email Address",
        validators=[DataRequired(), Email(), Length(max=150)],
    )
    phone = StringField(
        "Phone Number",
        validators=[DataRequired(), Length(min=8, max=20)],
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(), Length(min=6, max=128)],
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )


class LoginForm(FlaskForm):
    email = StringField("Email Address", validators=[DataRequired(), Email()])
    password = PasswordField("Password", validators=[DataRequired()])
    remember_me = BooleanField("Keep me signed in")


class ForgotPasswordForm(FlaskForm):
    email = StringField("Registered Email Address", validators=[DataRequired(), Email()])


class ResetPasswordForm(FlaskForm):
    password = PasswordField("New Password", validators=[DataRequired(), Length(min=6, max=128)])
    confirm_password = PasswordField(
        "Confirm New Password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )


class ProfileForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(min=2, max=120)])
    phone = StringField("Phone Number", validators=[DataRequired(), Length(min=8, max=20)])
    current_password = PasswordField("Current Password", validators=[Optional()])
    new_password = PasswordField("New Password", validators=[Optional(), Length(min=6, max=128)])


class AddressForm(FlaskForm):
    label = SelectField(
        "Address Label",
        choices=[("Home", "Home"), ("Office", "Office"), ("Other", "Other")],
        validators=[DataRequired()],
    )
    full_name = StringField("Recipient Name", validators=[DataRequired(), Length(min=2, max=120)])
    phone = StringField("Phone Number", validators=[DataRequired(), Length(min=8, max=20)])
    address_line1 = StringField("Address Line 1", validators=[DataRequired(), Length(min=4, max=255)])
    address_line2 = StringField("Address Line 2 (Optional)", validators=[Optional(), Length(max=255)])
    city = StringField("City", validators=[DataRequired(), Length(min=2, max=100)])
    state = StringField("State", validators=[DataRequired(), Length(min=2, max=100)])
    postal_code = StringField("Postal Code", validators=[DataRequired(), Length(min=4, max=20)])
    country = StringField("Country", default="India", validators=[DataRequired(), Length(max=80)])
    is_default = BooleanField("Set as default shipping address")


class ReviewForm(FlaskForm):
    rating = SelectField(
        "Rating",
        choices=[("5", "5 Stars - Exceptional"), ("4", "4 Stars - Very Good"), ("3", "3 Stars - Good"), ("2", "2 Stars - Fair"), ("1", "1 Star - Poor")],
        validators=[DataRequired()],
    )
    title = StringField("Review Headline", validators=[DataRequired(), Length(min=3, max=150)])
    comment = TextAreaField("Your Review", validators=[DataRequired(), Length(min=8, max=1500)])


class CheckoutForm(FlaskForm):
    address_id = SelectField("Select Saved Address", coerce=int, validators=[Optional()])
    full_name = StringField("Recipient Full Name", validators=[Optional(), Length(max=120)])
    phone = StringField("Phone Number", validators=[Optional(), Length(max=20)])
    email = StringField("Email Address", validators=[DataRequired(), Email(), Length(max=150)])
    address_line1 = StringField("Address Line 1", validators=[Optional(), Length(max=255)])
    address_line2 = StringField("Address Line 2", validators=[Optional(), Length(max=255)])
    city = StringField("City", validators=[Optional(), Length(max=100)])
    state = StringField("State", validators=[Optional(), Length(max=100)])
    postal_code = StringField("Postal Code", validators=[Optional(), Length(max=20)])
    country = StringField("Country", default="India", validators=[Optional(), Length(max=80)])
    save_address = BooleanField("Save this address to my profile", default=True)
    payment_method = SelectField(
        "Payment Method",
        choices=[("RAZORPAY", "Online Payment (UPI QR Code / Razorpay / Cards)"), ("COD", "Cash on Delivery")],
        validators=[DataRequired()],
    )
    notes = TextAreaField("Delivery Instructions (Optional)", validators=[Optional(), Length(max=500)])


class AdminLoginForm(FlaskForm):
    username = StringField("Username or Email", validators=[DataRequired(), Length(max=150)])
    password = PasswordField("Password", validators=[DataRequired()])


class CategoryForm(FlaskForm):
    name = StringField("Category Name", validators=[DataRequired(), Length(min=2, max=100)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=500)])
    icon = StringField("Bootstrap Icon Class", default="bi-grid", validators=[DataRequired(), Length(max=80)])
    is_active = BooleanField("Active", default=True)


class ProductForm(FlaskForm):
    name = StringField("Product Name", validators=[DataRequired(), Length(min=2, max=180)])
    sku = StringField("SKU", validators=[DataRequired(), Length(min=2, max=64)])
    brand = StringField("Brand", default="HAYA", validators=[DataRequired(), Length(max=100)])
    category_id = SelectField("Category", coerce=int, validators=[DataRequired()])
    short_description = StringField("Short Tagline", validators=[Optional(), Length(max=280)])
    description = TextAreaField("Full Description", validators=[DataRequired(), Length(min=10)])
    price = DecimalField("Price (INR)", places=2, validators=[DataRequired(), NumberRange(min=1)])
    discount_percentage = DecimalField(
        "Discount (%)", places=2, default=0, validators=[NumberRange(min=0, max=95)]
    )
    stock = IntegerField("Stock Quantity", validators=[DataRequired(), NumberRange(min=0)])
    image_url = StringField("Image Path or URL", validators=[Optional(), Length(max=500)])
    image_file = FileField(
        "Upload Product Image",
        validators=[Optional(), FileAllowed(["png", "jpg", "jpeg", "webp", "gif"], "Images only!")],
    )
    is_featured = BooleanField("Featured Product")
    is_trending = BooleanField("Trending Product")
    is_new_arrival = BooleanField("New Arrival")
    is_active = BooleanField("Active in Catalog", default=True)


class CouponForm(FlaskForm):
    code = StringField("Coupon Code", validators=[DataRequired(), Length(min=3, max=40)])
    description = StringField("Description", validators=[Optional(), Length(max=255)])
    discount_percentage = DecimalField(
        "Discount (%)", places=2, validators=[DataRequired(), NumberRange(min=1, max=90)]
    )
    min_order_amount = DecimalField(
        "Minimum Order Amount (INR)", places=2, default=0, validators=[NumberRange(min=0)]
    )
    max_discount_amount = DecimalField(
        "Maximum Discount Cap (INR, Optional)", places=2, validators=[Optional(), NumberRange(min=1)]
    )
    expiry_date = StringField("Expiry Date (YYYY-MM-DD)", validators=[DataRequired()])
    usage_limit = IntegerField("Usage Limit", default=100, validators=[DataRequired(), NumberRange(min=1)])
    is_active = BooleanField("Coupon Active", default=True)

