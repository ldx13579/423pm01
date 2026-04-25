from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app import db
from models import User, UserProfile, Booking, Review

users_bp = Blueprint('users', __name__)

@users_bp.route('/<int:user_id>', methods=['GET'])
@login_required
def get_user(user_id):
    user = User.query.get_or_404(user_id)
    
    user_data = {
        'id': user.id,
        'username': user.username,
        'role': user.role,
        'created_at': user.created_at.isoformat() if user.created_at else None
    }
    
    if user.role == 'user':
        profile = user.user_profile
        if profile:
            user_data.update({
                'real_name': profile.real_name,
                'avatar': profile.avatar,
                'city': profile.city,
                'introduction': profile.introduction
            })
    else:
        profile = user.photographer_profile
        if profile:
            user_data.update({
                'real_name': profile.real_name,
                'avatar': profile.avatar,
                'city': profile.city,
                'introduction': profile.introduction,
                'portfolio': profile.portfolio,
                'price_per_hour': profile.price_per_hour,
                'price_per_day': profile.price_per_day,
                'styles': profile.styles,
                'average_rating': profile.average_rating,
                'review_count': profile.review_count,
                'is_verified': profile.is_verified
            })
    
    return jsonify(user_data), 200

@users_bp.route('/me/bookings', methods=['GET'])
@login_required
def get_my_bookings():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    status = request.args.get('status')
    
    query = Booking.query
    
    if current_user.role == 'user':
        query = query.filter_by(user_id=current_user.id)
    else:
        query = query.filter_by(photographer_id=current_user.id)
    
    if status:
        query = query.filter_by(status=status)
    
    pagination = query.order_by(Booking.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    bookings = []
    for booking in pagination.items:
        booking_data = {
            'id': booking.id,
            'user_id': booking.user_id,
            'photographer_id': booking.photographer_id,
            'booking_date': booking.booking_date.isoformat() if booking.booking_date else None,
            'start_time': booking.start_time.isoformat() if booking.start_time else None,
            'end_time': booking.end_time.isoformat() if booking.end_time else None,
            'status': booking.status,
            'total_price': booking.total_price,
            'notes': booking.notes,
            'location': booking.location,
            'created_at': booking.created_at.isoformat() if booking.created_at else None
        }
        
        # Add client info for photographers
        if current_user.role == 'photographer':
            client = User.query.get(booking.user_id)
            if client:
                client_profile = client.user_profile
                booking_data['client'] = {
                    'id': client.id,
                    'username': client.username,
                    'real_name': client_profile.real_name if client_profile else None,
                    'avatar': client_profile.avatar if client_profile else None,
                    'phone': client_profile.phone if client_profile else None
                }
        
        # Add photographer info for users
        if current_user.role == 'user':
            photographer = User.query.get(booking.photographer_id)
            if photographer:
                photog_profile = photographer.photographer_profile
                booking_data['photographer'] = {
                    'id': photographer.id,
                    'username': photographer.username,
                    'real_name': photog_profile.real_name if photog_profile else None,
                    'avatar': photog_profile.avatar if photog_profile else None,
                    'phone': photog_profile.phone if photog_profile else None
                }
        
        # Check if review exists
        if booking.review:
            booking_data['review'] = {
                'id': booking.review.id,
                'rating': booking.review.rating,
                'comment': booking.review.comment,
                'created_at': booking.review.created_at.isoformat() if booking.review.created_at else None
            }
        
        bookings.append(booking_data)
    
    return jsonify({
        'bookings': bookings,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200
