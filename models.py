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
