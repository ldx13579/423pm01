from datetime import datetime
from app import db
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128))
    role = db.Column(db.String(20), nullable=False)  # 'user' or 'photographer'
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    user_profile = db.relationship('UserProfile', backref='user', uselist=False, cascade='all, delete-orphan')
    photographer_profile = db.relationship('PhotographerProfile', backref='user', uselist=False, cascade='all, delete-orphan')
    bookings_as_user = db.relationship('Booking', foreign_keys='Booking.user_id', backref='client', lazy='dynamic')
    bookings_as_photographer = db.relationship('Booking', foreign_keys='Booking.photographer_id', backref='photographer', lazy='dynamic')
    reviews_written = db.relationship('Review', foreign_keys='Review.reviewer_id', backref='reviewer', lazy='dynamic')
    reviews_received = db.relationship('Review', foreign_keys='Review.reviewee_id', backref='reviewee', lazy='dynamic')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class UserProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    real_name = db.Column(db.String(80))
    phone = db.Column(db.String(20))
    avatar = db.Column(db.String(200))
    city = db.Column(db.String(50))
    introduction = db.Column(db.Text)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class PhotographerProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    real_name = db.Column(db.String(80))
    phone = db.Column(db.String(20))
    avatar = db.Column(db.String(200))
    city = db.Column(db.String(50))
    introduction = db.Column(db.Text)
    portfolio = db.Column(db.Text)  # JSON string of portfolio images
    price_per_hour = db.Column(db.Float)
    price_per_day = db.Column(db.Float)
    styles = db.Column(db.String(200))  # Comma-separated style IDs
    average_rating = db.Column(db.Float, default=0.0)
    review_count = db.Column(db.Integer, default=0)
    is_verified = db.Column(db.Boolean, default=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    availabilities = db.relationship('Availability', backref='photographer_profile', lazy='dynamic', cascade='all, delete-orphan')

class Style(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    description = db.Column(db.String(200))
    icon = db.Column(db.String(100))

class City(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    province = db.Column(db.String(50))

class Availability(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    photographer_profile_id = db.Column(db.Integer, db.ForeignKey('photographer_profile.id'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    is_available = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Unique constraint: a photographer can't have overlapping time slots
    __table_args__ = (db.UniqueConstraint('photographer_profile_id', 'date', 'start_time', 'end_time'),)

class Booking(db.Model):
    STATUS_PENDING = 'pending'
    STATUS_CONFIRMED = 'confirmed'
    STATUS_CANCELLED = 'cancelled'
    STATUS_COMPLETED = 'completed'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    photographer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    availability_id = db.Column(db.Integer, db.ForeignKey('availability.id'))
    booking_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    status = db.Column(db.String(20), default=STATUS_PENDING)
    total_price = db.Column(db.Float, nullable=False)
    notes = db.Column(db.Text)
    location = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    review = db.relationship('Review', backref='booking', uselist=False, cascade='all, delete-orphan')

class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey('booking.id'), nullable=False)
    reviewer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    reviewee_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    rating = db.Column(db.Integer, nullable=False)  # 1-5 stars
    comment = db.Column(db.Text)
    is_public = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Unique constraint: a user can only review a booking once
    __table_args__ = (db.UniqueConstraint('booking_id', 'reviewer_id'),)

class PortfolioAlbum(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    photographer_profile_id = db.Column(db.Integer, db.ForeignKey('photographer_profile.id'), nullable=False)
    title = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    cover_image = db.Column(db.String(200))
    styles = db.Column(db.String(200))
    scenes = db.Column(db.String(200))
    is_public = db.Column(db.Boolean, default=True)
    view_count = db.Column(db.Integer, default=0)
    like_count = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    images = db.relationship('PortfolioImage', backref='album', lazy='dynamic', cascade='all, delete-orphan')

class PortfolioImage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    album_id = db.Column(db.Integer, db.ForeignKey('portfolio_album.id'), nullable=False)
    image_url = db.Column(db.String(200), nullable=False)
    thumbnail_url = db.Column(db.String(200))
    description = db.Column(db.Text)
    sort_order = db.Column(db.Integer, default=0)
    is_cover = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Contract(db.Model):
    STATUS_DRAFT = 'draft'
    STATUS_PENDING_SIGNATURE = 'pending_signature'
    STATUS_USER_SIGNED = 'user_signed'
    STATUS_PHOTOGRAPHER_SIGNED = 'photographer_signed'
    STATUS_FULLY_SIGNED = 'fully_signed'
    STATUS_CANCELLED = 'cancelled'
    
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey('booking.id'), nullable=False)
    contract_number = db.Column(db.String(50), unique=True, nullable=False)
    
    # User information
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    user_name = db.Column(db.String(80))
    user_phone = db.Column(db.String(20))
    
    # Photographer information
    photographer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    photographer_name = db.Column(db.String(80))
    photographer_phone = db.Column(db.String(20))
    
    # Booking details
    booking_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    location = db.Column(db.String(200))
    
    # Financial details
    total_amount = db.Column(db.Float, nullable=False)
    deposit_amount = db.Column(db.Float, default=0.0)
    balance_amount = db.Column(db.Float, default=0.0)
    
    # Contract terms (JSON string)
    terms = db.Column(db.Text)
    
    # Signature information
    user_signature = db.Column(db.Text)
    user_signed_at = db.Column(db.DateTime)
    photographer_signature = db.Column(db.Text)
    photographer_signed_at = db.Column(db.DateTime)
    
    status = db.Column(db.String(30), default=STATUS_DRAFT)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    booking = db.relationship('Booking', backref='contract', uselist=False)

class Deposit(db.Model):
    STATUS_PENDING = 'pending'
    STATUS_PAID = 'paid'
    STATUS_HELD = 'held'
    STATUS_RELEASED = 'released'
    STATUS_REFUNDED = 'refunded'
    STATUS_DISPUTED = 'disputed'
    
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey('booking.id'), nullable=False)
    
    # Parties
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    photographer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    
    # Amounts
    amount = db.Column(db.Float, nullable=False)
    total_amount = db.Column(db.Float, nullable=False)
    
    # Payment info
    payment_method = db.Column(db.String(50))
    transaction_id = db.Column(db.String(100))
    paid_at = db.Column(db.DateTime)
    
    # Release info
    released_at = db.Column(db.DateTime)
    released_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    
    # Refund info
    refunded_at = db.Column(db.DateTime)
    refund_reason = db.Column(db.Text)
    
    status = db.Column(db.String(20), default=STATUS_PENDING)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    booking = db.relationship('Booking', backref='deposit', uselist=False)

class BrowseHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    photographer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    
    # What was viewed
    view_type = db.Column(db.String(20), default='profile')  # profile, portfolio, availability
    album_id = db.Column(db.Integer, db.ForeignKey('portfolio_album.id'))
    
    # Engagement metrics
    duration_seconds = db.Column(db.Integer, default=0)
    liked = db.Column(db.Boolean, default=False)
    contacted = db.Column(db.Boolean, default=False)
    
    # Context
    city = db.Column(db.String(50))
    style_ids = db.Column(db.String(200))
    search_keywords = db.Column(db.String(200))
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class UserPreference(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), unique=True, nullable=False)
    
    # Preferences
    preferred_cities = db.Column(db.String(200))
    preferred_styles = db.Column(db.String(200))
    preferred_scenes = db.Column(db.String(200))
    min_budget = db.Column(db.Float)
    max_budget = db.Column(db.Float)
    
    # Weights for recommendation
    city_weight = db.Column(db.Float, default=1.0)
    style_weight = db.Column(db.Float, default=1.5)
    price_weight = db.Column(db.Float, default=1.0)
    rating_weight = db.Column(db.Float, default=0.8)
    
    # Stats
    total_views = db.Column(db.Integer, default=0)
    total_likes = db.Column(db.Integer, default=0)
    
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Notification(db.Model):
    TYPE_REMINDER = 'reminder'
    TYPE_BOOKING = 'booking'
    TYPE_CONTRACT = 'contract'
    TYPE_PAYMENT = 'payment'
    TYPE_REVIEW = 'review'
    TYPE_SYSTEM = 'system'
    
    STATUS_PENDING = 'pending'
    STATUS_SENT = 'sent'
    STATUS_FAILED = 'failed'
    STATUS_READ = 'read'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    
    notification_type = db.Column(db.String(20), nullable=False)
    title = db.Column(db.String(100), nullable=False)
    content = db.Column(db.Text)
    
    # Template message fields
    template_id = db.Column(db.String(100))
    template_data = db.Column(db.Text)  # JSON string
    
    # Scheduling
    scheduled_at = db.Column(db.DateTime)
    sent_at = db.Column(db.DateTime)
    read_at = db.Column(db.DateTime)
    
    # Related entities
    booking_id = db.Column(db.Integer, db.ForeignKey('booking.id'))
    contract_id = db.Column(db.Integer, db.ForeignKey('contract.id'))
    deposit_id = db.Column(db.Integer, db.ForeignKey('deposit.id'))
    
    status = db.Column(db.String(20), default=STATUS_PENDING)
    error_message = db.Column(db.Text)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    booking = db.relationship('Booking', backref='notifications', lazy='dynamic')

class ScheduledTask(db.Model):
    TASK_TYPE_REMINDER_24H = 'reminder_24h'
    TASK_TYPE_REMINDER_2H = 'reminder_2h'
    TASK_TYPE_AUTO_COMPLETE = 'auto_complete'
    
    STATUS_PENDING = 'pending'
    STATUS_PROCESSING = 'processing'
    STATUS_COMPLETED = 'completed'
    STATUS_FAILED = 'failed'
    STATUS_CANCELLED = 'cancelled'
    
    id = db.Column(db.Integer, primary_key=True)
    task_type = db.Column(db.String(30), nullable=False)
    
    booking_id = db.Column(db.Integer, db.ForeignKey('booking.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    photographer_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    
    scheduled_at = db.Column(db.DateTime, nullable=False)
    executed_at = db.Column(db.DateTime)
    
    status = db.Column(db.String(20), default=STATUS_PENDING)
    error_message = db.Column(db.Text)
    retry_count = db.Column(db.Integer, default=0)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
