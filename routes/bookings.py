from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from datetime import datetime, timedelta
from app import db
from models import User, PhotographerProfile, Availability, Booking, Review, Notification

bookings_bp = Blueprint('bookings', __name__)

def create_scheduled_tasks_for_booking(booking):
    """为预约创建定时提醒任务"""
    from models import ScheduledTask
    
    if not booking.booking_date or not booking.start_time:
        return
    
    booking_datetime = datetime.combine(booking.booking_date, booking.start_time)
    
    reminder_24h = booking_datetime - timedelta(hours=24)
    if reminder_24h > datetime.now():
        task_24h = ScheduledTask(
            task_type=ScheduledTask.TASK_TYPE_REMINDER_24H,
            booking_id=booking.id,
            user_id=booking.user_id,
            photographer_id=booking.photographer_id,
            scheduled_at=reminder_24h,
            status=ScheduledTask.STATUS_PENDING
        )
        db.session.add(task_24h)
    
    reminder_2h = booking_datetime - timedelta(hours=2)
    if reminder_2h > datetime.now():
        task_2h = ScheduledTask(
            task_type=ScheduledTask.TASK_TYPE_REMINDER_2H,
            booking_id=booking.id,
            user_id=booking.user_id,
            photographer_id=booking.photographer_id,
            scheduled_at=reminder_2h,
            status=ScheduledTask.STATUS_PENDING
        )
        db.session.add(task_2h)
    
    if booking.end_time:
        end_datetime = datetime.combine(booking.booking_date, booking.end_time)
        auto_complete_time = end_datetime + timedelta(hours=12)
        if auto_complete_time > datetime.now():
            task_complete = ScheduledTask(
                task_type=ScheduledTask.TASK_TYPE_AUTO_COMPLETE,
                booking_id=booking.id,
                user_id=booking.user_id,
                photographer_id=booking.photographer_id,
                scheduled_at=auto_complete_time,
                status=ScheduledTask.STATUS_PENDING
            )
            db.session.add(task_complete)
    
    db.session.commit()

def cancel_scheduled_tasks_for_booking(booking_id):
    """取消预约的所有定时任务"""
    from models import ScheduledTask
    
    tasks = ScheduledTask.query.filter_by(
        booking_id=booking_id,
        status=ScheduledTask.STATUS_PENDING
    ).all()
    
    for task in tasks:
        task.status = ScheduledTask.STATUS_CANCELLED
    
    db.session.commit()

def create_booking_notification(user_id, notification_type, title, content, booking_id=None):
    """创建预约相关通知"""
    notif = Notification(
        user_id=user_id,
        notification_type=notification_type,
        title=title,
        content=content,
        booking_id=booking_id,
        status=Notification.STATUS_PENDING
    )
    db.session.add(notif)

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
        
        # Create scheduled tasks for reminders
        create_scheduled_tasks_for_booking(booking)
        
        # Create notifications
        user_profile = current_user.photographer_profile if current_user.photographer_profile else None
        client = User.query.get(booking.user_id)
        client_profile = client.user_profile if client else None
        
        booking_date_str = booking.booking_date.strftime('%Y-%m-%d') if booking.booking_date else ""
        start_time_str = booking.start_time.strftime('%H:%M') if booking.start_time else ""
        
        # Notify client
        create_booking_notification(
            user_id=booking.user_id,
            notification_type=Notification.TYPE_BOOKING,
            title='预约已确认',
            content=f'摄影师 {user_profile.real_name if user_profile else "摄影师"} 已确认您的预约。\n时间：{booking_date_str} {start_time_str}\n地点：{booking.location or "待定"}',
            booking_id=booking.id
        )
        
        # Notify photographer (already confirmed, just informational)
        create_booking_notification(
            user_id=booking.photographer_id,
            notification_type=Notification.TYPE_BOOKING,
            title='您已确认预约',
            content=f'您已确认与 {client_profile.real_name if client_profile else "客户"} 的预约。\n时间：{booking_date_str} {start_time_str}\n地点：{booking.location or "待定"}',
            booking_id=booking.id
        )
        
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
        
        # Cancel scheduled tasks
        cancel_scheduled_tasks_for_booking(booking.id)
        
        # Create notifications
        canceller_name = None
        other_party_id = None
        
        if current_user.id == booking.user_id:
            # User cancelled
            client = User.query.get(booking.user_id)
            client_profile = client.user_profile if client else None
            canceller_name = client_profile.real_name if client_profile else client.username
            other_party_id = booking.photographer_id
            
            # Notify photographer
            create_booking_notification(
                user_id=booking.photographer_id,
                notification_type=Notification.TYPE_BOOKING,
                title='预约被取消',
                content=f'客户 {canceller_name} 已取消预约。\n原预约时间：{booking.booking_date.strftime("%Y-%m-%d") if booking.booking_date else ""}',
                booking_id=booking.id
            )
        else:
            # Photographer cancelled
            photog = User.query.get(booking.photographer_id)
            photog_profile = photog.photographer_profile if photog else None
            canceller_name = photog_profile.real_name if photog_profile else photog.username
            other_party_id = booking.user_id
            
            # Notify user
            create_booking_notification(
                user_id=booking.user_id,
                notification_type=Notification.TYPE_BOOKING,
                title='预约被取消',
                content=f'摄影师 {canceller_name} 已取消预约。\n原预约时间：{booking.booking_date.strftime("%Y-%m-%d") if booking.booking_date else ""}',
                booking_id=booking.id
            )
        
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
    """Either user or photographer can mark as complete"""
    booking = Booking.query.get_or_404(booking_id)
    
    if current_user.id not in [booking.user_id, booking.photographer_id]:
        return jsonify({'error': 'Not authorized to complete this booking'}), 403
    
    if booking.status != Booking.STATUS_CONFIRMED:
        return jsonify({'error': f'Cannot complete booking with status: {booking.status}'}), 400
    
    try:
        booking.status = Booking.STATUS_COMPLETED
        db.session.commit()
        
        # Auto-release deposit after booking is completed
        deposit = None
        try:
            from models import Deposit, Notification
            
            deposit = Deposit.query.filter_by(booking_id=booking.id).first()
            if deposit and deposit.status in [Deposit.STATUS_PAID, Deposit.STATUS_HELD]:
                deposit.status = Deposit.STATUS_RELEASED
                deposit.released_at = datetime.now()
                deposit.released_by = current_user.id
                
                # Create notifications for deposit release
                # Notify user
                user_notif = Notification(
                    user_id=deposit.user_id,
                    notification_type=Notification.TYPE_PAYMENT,
                    title='订金已结算',
                    content=f'预约已完成，订金 ¥{deposit.amount} 已结算给摄影师',
                    deposit_id=deposit.id,
                    booking_id=booking.id
                )
                db.session.add(user_notif)
                
                # Notify photographer
                photog_notif = Notification(
                    user_id=deposit.photographer_id,
                    notification_type=Notification.TYPE_PAYMENT,
                    title='订金已到账',
                    content=f'预约已完成，订金 ¥{deposit.amount} 已结算到您的账户',
                    deposit_id=deposit.id,
                    booking_id=booking.id
                )
                db.session.add(photog_notif)
                
                db.session.commit()
                
        except Exception as e:
            # Log error but don't fail the booking completion
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to auto-release deposit: {str(e)}")
        
        return jsonify({
            'message': 'Booking completed successfully',
            'booking': {
                'id': booking.id,
                'status': booking.status,
                'updated_at': booking.updated_at.isoformat()
            },
            'deposit_released': deposit is not None and deposit.status == Deposit.STATUS_RELEASED
        }), 200
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to complete booking: {str(e)}'}), 500
