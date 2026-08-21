import secrets
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class PlatformSettings(db.Model):
    """Global settings controlled by the super-admin (platform owner)."""
    __tablename__ = "platform_settings"
    key = db.Column(db.String(64), primary_key=True)
    value = db.Column(db.Text)


class CountryConfig(db.Model):
    """Per-country config: languages, currency, monthly fee. Editable from super-admin panel."""
    __tablename__ = "country_config"
    code = db.Column(db.String(4), primary_key=True)  # e.g. 'KR', 'BD'
    name = db.Column(db.String(64))
    lang_primary = db.Column(db.String(8))     # e.g. 'kr', 'bn'
    lang_secondary = db.Column(db.String(8), default="en")
    currency_symbol = db.Column(db.String(8))  # e.g. '₩', '৳'
    monthly_fee = db.Column(db.Integer)        # in the country's currency, whole units


class Restaurant(db.Model):
    __tablename__ = "restaurants"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(128), nullable=False)
    slug = db.Column(db.String(128), unique=True, nullable=False)
    country_code = db.Column(db.String(4), db.ForeignKey("country_config.code"))
    country_locked = db.Column(db.Boolean, default=True)  # super-admin can flip this off platform-wide
    owner_email = db.Column(db.String(128), unique=True, nullable=False)
    google_id = db.Column(db.String(128), unique=True)

    subscription_status = db.Column(db.String(24), default="pending_payment")
    subscription_expiry = db.Column(db.Date, nullable=True)
    notified_since = db.Column(db.DateTime, nullable=True)

    admin_username = db.Column(db.String(64), default="admin")
    admin_password_hash = db.Column(db.String(255))

    # Personal owner password — required on top of Google auth, on every new
    # device/session, so a shared/already-signed-in Google session alone
    # isn't enough to reach the dashboard.
    owner_password_hash = db.Column(db.String(255), nullable=True)

    address = db.Column(db.Text, default="")
    profile_image = db.Column(db.String(255), nullable=True)
    owner_password_hash = db.Column(db.String(255), nullable=True)  # extra layer after Google auth

    address = db.Column(db.Text, nullable=True)
    owner_profile_picture = db.Column(db.String(255), nullable=True)

    bg_image = db.Column(db.String(255), default="default.jpg")
    signboard_colors = db.Column(db.Text, default="#E2725B,#E8C872,#333333,#FDFBF7,#F5F0E6")
    popup_text = db.Column(db.Text, default="")
    kitchen_printer = db.Column(db.String(128))
    counter_printer = db.Column(db.String(128))

    table_count = db.Column(db.Integer, default=10)

    qr_expiry_minutes = db.Column(db.Integer, default=10)
    gps_enabled = db.Column(db.Boolean, default=False)
    gps_lat = db.Column(db.Float, nullable=True)
    gps_lng = db.Column(db.Float, nullable=True)
    gps_radius_m = db.Column(db.Integer, default=30)

    referral_code = db.Column(db.String(16), unique=True)
    referred_by_code = db.Column(db.String(16), nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_admin_password(self, raw_password):
        self.admin_password_hash = generate_password_hash(raw_password)

    def check_admin_password(self, raw_password):
        return check_password_hash(self.admin_password_hash, raw_password)

    def set_owner_password(self, raw_password):
        self.owner_password_hash = generate_password_hash(raw_password)

    def check_owner_password(self, raw_password):
        if not self.owner_password_hash:
            return False
        return check_password_hash(self.owner_password_hash, raw_password)

    def set_owner_password(self, raw_password):
        self.owner_password_hash = generate_password_hash(raw_password)

    def check_owner_password(self, raw_password):
        if not self.owner_password_hash:
            return False
        return check_password_hash(self.owner_password_hash, raw_password)

    def is_active(self):
        if self.subscription_status != "active":
            return False
        if self.subscription_expiry and self.subscription_expiry < datetime.utcnow().date():
            return False
        return True

    def days_until_expiry(self):
        if not self.subscription_expiry:
            return None
        return (self.subscription_expiry - datetime.utcnow().date()).days

    @staticmethod
    def new_referral_code():
        return secrets.token_hex(4).upper()


class StaffUser(db.Model):
    __tablename__ = "staff_users"
    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), nullable=False)
    name = db.Column(db.String(64))
    username = db.Column(db.String(64))
    password_hash = db.Column(db.String(255))
    role = db.Column(db.String(24), default="waiter")  # waiter | manager

    def set_password(self, raw):
        self.password_hash = generate_password_hash(raw)

    def check_password(self, raw):
        return check_password_hash(self.password_hash, raw)

    def can_manage_menu(self):
        return self.role == "manager"


class MenuCategory(db.Model):
    __tablename__ = "menu_categories"
    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), nullable=False)
    name_primary = db.Column(db.String(128))
    name_secondary = db.Column(db.String(128))
    sort_order = db.Column(db.Integer, default=0)


class MenuItem(db.Model):
    __tablename__ = "menu_items"
    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("menu_categories.id"))
    name_primary = db.Column(db.String(128))
    name_secondary = db.Column(db.String(128))
    price = db.Column(db.Float, nullable=False)
    image_url = db.Column(db.String(255), default="default.jpg")
    image_url_hd = db.Column(db.String(255), nullable=True)
    is_best_selling = db.Column(db.Boolean, default=False)
    in_stock = db.Column(db.Boolean, default=True)


class DailyOffer(db.Model):
    __tablename__ = "daily_offers"
    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), nullable=False)
    menu_item_id = db.Column(db.Integer, db.ForeignKey("menu_items.id"), nullable=False)
    day_of_week = db.Column(db.Integer)
    discount_percent = db.Column(db.Integer, default=0)
    highlight_as_best_seller = db.Column(db.Boolean, default=False)


class Order(db.Model):
    __tablename__ = "orders"
    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), nullable=False)
    items = db.Column(db.Text)
    total_price = db.Column(db.Float)
    table_no = db.Column(db.String(16))
    dining_mode = db.Column(db.String(24))
    status = db.Column(db.String(24), default="Pending")
    payment_method = db.Column(db.String(24), default="N/A")
    print_failed = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class FeatureFlag(db.Model):
    __tablename__ = "feature_flags"
    id = db.Column(db.Integer, primary_key=True)
    feature_key = db.Column(db.String(64), nullable=False)
    scope = db.Column(db.String(16), default="global")
    scope_value = db.Column(db.String(64), nullable=True)
    enabled = db.Column(db.Boolean, default=True)
    active_from = db.Column(db.DateTime, nullable=True)
    active_until = db.Column(db.DateTime, nullable=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class PaymentRequest(db.Model):
    __tablename__ = "payment_requests"
    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), nullable=False)
    sender_name = db.Column(db.String(128))
    sender_number = db.Column(db.String(64))
    transaction_note = db.Column(db.Text)
    payment_method = db.Column(db.String(24), default="manual_bank")
    months = db.Column(db.Integer, default=1)
    promo_code = db.Column(db.String(32), nullable=True)
    amount_quoted = db.Column(db.Float, nullable=True)
    status = db.Column(db.String(24), default="pending")
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime, nullable=True)


class PromoCode(db.Model):
    __tablename__ = "promo_codes"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(32), unique=True, nullable=False)
    discount_percent = db.Column(db.Integer, default=0)
    min_months = db.Column(db.Integer, default=1)
    country_code = db.Column(db.String(4), nullable=True)
    active = db.Column(db.Boolean, default=True)
    expires_at = db.Column(db.DateTime, nullable=True)


class PlatformReview(db.Model):
    __tablename__ = "platform_reviews"
    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    review_text = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class BackupLog(db.Model):
    __tablename__ = "backup_logs"
    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("restaurants.id"), nullable=False)
    status = db.Column(db.String(16), default="success")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
