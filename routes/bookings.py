from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from datetime import datetime, timedelta
from app import db
from models import User, PhotographerProfile, Availability, Booking, Review

bookings_bp = Blueprint('bookings', __name__)

@bookings_bp.route('/', methods=['POST'])
@login_required
def create_booking():
    if current_user.role != 'user':
        return jsonify({'error': 'Only users can create bookings'}), 403
    
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    required_fields = ['photographer_id', 'booking_date', 'start_time', 'end_time']
    for field in required_fields:
        if field not in data:
            return jsonify({'error': f'Missing required field: {field}'}), 400
    
    # Validate photographer
    photographer = User.query.get(data['photographer_id'])
    if not photographer or photographer.role != 'photographer':
        return jsonify({'error': 'Invalid photographer ID'}), 400
    
    photog_profile = photographer.photographer_profile
    if not photog_profile:
        return jsonify({'error': 'Photographer profile not found'}), 404
    
    try:
        booking_date = datetime.strptime(data['booking_date'], '%Y-%m-%d').date()
        start_time = datetime.strptime(data['start_time'], '%H:%M').time()
        end_time = datetime.strptime(data['end_time'], '%H:%M').time()
    except ValueError as e:
        return jsonify({'error': f'Invalid date/time format: {str(e)}'}), 400
    
    # Validate time order
    if start_time >= end_time:
        return jsonify({'error': 'Start time must be before end time'}), 400
    
    # Check if the time slot is available
    availability = Availability.query.filter_by(
        photographer_profile_id=photog_profile.id,
        date=booking_date,
        is_available=True
    ).filter(
        Availability.start_time <= start_time,
        Availability.end_time >= end_time
    ).first()
    
    if not availability:
        return jsonify({'error': 'Selected time slot is not available'}), 400
    
    # Check for existing bookings in this time slot
    existing_bookings = Booking.query.filter_by(
        photographer_id=photographer.id,
        booking_date=booking_date,
        status=Booking.STATUS_CONFIRMED
    ).filter(
        (Booking.start_time < end_time) & (Booking.end_time > start_time)
    ).first()
    
    if existing_bookings:
        return jsonify({'error': 'This time slot has already been booked'}), 400
    
    # Calculate price
    start_datetime = datetime.combine(booking_date, start_time)
    end_datetime = datetime.combine(booking_date, end_time)
    duration_hours = (end_datetime - start_datetime).total_seconds() / 3600
    
    if duration_hours >= 8 and photog_profile.price_per_day:
        # Use daily rate if booking is 8+ hours and daily rate exists
        days = (duration_hours + 7) // 8  # Round up
        total_price = days * photog_profile.price_per_day
    else:
        # Use hourly rate
        hours = (duration_hours + 0.5) // 1  # Round up to nearest hour
        total_price = hours * photog_profile.price_per_hour
    
    try:
        booking = Booking(
            user_id=current_user.id,
            photographer_id=photographer.id,
            availability_id=availability.id,
            booking_date=booking_date,
            start_time=start_time,
            end_time=end_time,
            status=Booking.STATUS_PENDING,
            total_price=total_price,
            notes=data.get('notes'),
            location=data.get('location')
        )
        
        db.session.add(booking)
        db.session.commit()
        
        return jsonify({
            'message': 'Booking created successfully',
            'booking': {
                'id': booking.id,
                'photographer_id': booking.photographer_id,
                'booking_date': booking.booking_date.isoformat(),
                'start_time': booking.start_time.isoformat(),
                'end_time': booking.end_time.isoformat(),
                'status': booking.status,
                'total_price': booking.total_price,
                'notes': booking.notes,
                'location': booking.location,
                'created_at': booking.created_at.isoformat()
            }
        }), 201
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to create booking: {str(e)}'}), 500

@bookings_bp.route('/<int:booking_id>', methods=['GET'])
@login_required
def get_booking(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    
    # Check authorization
    if current_user.id not in [booking.user_id, booking.photographer_id]:
        return jsonify({'error': 'Not authorized to view this booking'}), 403
    
    booking_data = {
        'id': booking.id,
        'user_id': booking.user_id,
        'photographer_id': booking.photographer_id,
        'availability_id': booking.availability_id,
        'booking_date': booking.booking_date.isoformat(),
        'start_time': booking.start_time.isoformat(),
        'end_time': booking.end_time.isoformat(),
        'status': booking.status,
        'total_price': booking.total_price,
        'notes': booking.notes,
        'location': booking.location,
        'created_at': booking.created_at.isoformat(),
        'updated_at': booking.updated_at.isoformat()
    }
    
    # Add client info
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
    
    # Add photographer info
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
            'created_at': booking.review.created_at.isoformat()
        }
    
    return jsonify(booking_data), 200

@bookings_bp.route('/<int:booking_id>/confirm', methods=['POST'])
@login_required
def confirm_booking(booking_id):
    if current_user.role != 'photographer':
        return jsonify({'error': 'Only photographers can confirm bookings'}), 403
    
    booking = Booking.query.get_or_404(booking_id)
    
    if booking.photographer_id != current_user.id:
        return jsonify({'error': 'Not authorized to confirm this booking'}), 403
    
    if booking.status != Booking.STATUS_PENDING:
        return jsonify({'error': f'Cannot confirm booking with status: {booking.status}'}), 400
    
    try:
        booking.status = Booking.STATUS_CONFIRMED
        
        # Lock the availability slot if it exists
        if booking.availability_id:
            availability = Availability.query.get(booking.availability_id)
            if availability:
                availability.is_available = False
        
        db.session.commit()
        
        return jsonify({
            'message': 'Booking confirmed successfully',
            'booking': {
                'id': booking.id,
                'status': booking.status,
                'updated_at': booking.updated_at.isoformat()
            }
        }), 200
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to confirm booking: {str(e)}'}), 500

@bookings_bp.route('/<int:booking_id>/cancel', methods=['POST'])
@login_required
def cancel_booking(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    
    # Check authorization
    if current_user.id not in [booking.user_id, booking.photographer_id]:
        return jsonify({'error': 'Not authorized to cancel this booking'}), 403
    
    if booking.status not in [Booking.STATUS_PENDING, Booking.STATUS_CONFIRMED]:
        return jsonify({'error': f'Cannot cancel booking with status: {booking.status}'}), 400
    
    try:
        booking.status = Booking.STATUS_CANCELLED
        
        # Free up the availability slot if it exists
        if booking.availability_id:
            availability = Availability.query.get(booking.availability_id)
            if availability:
                availability.is_available = True
        
        db.session.commit()
        
        return jsonify({
            'message': 'Booking cancelled successfully',
            'booking': {
                'id': booking.id,
                'status': booking.status,
                'updated_at': booking.updated_at.isoformat()
            }
        }), 200
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to cancel booking: {str(e)}'}), 500

@bookings_bp.route('/<int:booking_id>/complete', methods=['POST'])
@login_required
def complete_booking(booking_id):
    # Either user or photographer can mark as complete
    booking = Booking.query.get_or_404(booking_id)
    
    if current_user.id not in [booking.user_id, booking.photographer_id]:
        return jsonify({'error': 'Not authorized to complete this booking'}), 403
    
    if booking.status != Booking.STATUS_CONFIRMED:
        return jsonify({'error': f'Cannot complete booking with status: {booking.status}'}), 400
    
    try:
        booking.status = Booking.STATUS_COMPLETED
        db.session.commit()
        
        return jsonify({
            'message': 'Booking completed successfully',
            'booking': {
                'id': booking.id,
                'status': booking.status,
                'updated_at': booking.updated_at.isoformat()
            }
        }), 200
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to complete booking: {str(e)}'}), 500
