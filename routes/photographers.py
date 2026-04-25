from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from datetime import datetime, date, time
from app import db
from models import User, PhotographerProfile, Availability, Booking, Style, City

photographers_bp = Blueprint('photographers', __name__)

def _match_comma_separated_id(column, target_id):
    """精确匹配逗号分隔的ID列表中的某个值"""
    from sqlalchemy import func, literal
    target_str = f',{target_id},'
    return (',' + func.coalesce(column, literal('')) + ',').like(target_str)

@photographers_bp.route('/', methods=['GET'])
def get_photographers():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    
    # Filters
    city = request.args.get('city')
    style = request.args.get('style')
    min_price = request.args.get('min_price', type=float)
    max_price = request.args.get('max_price', type=float)
    sort_by = request.args.get('sort_by', 'rating')  # rating, price, reviews
    
    query = PhotographerProfile.query
    
    # Apply filters
    if city:
        query = query.filter(PhotographerProfile.city == city)
    
    if style:
        query = query.filter(_match_comma_separated_id(PhotographerProfile.styles, style))
    
    if min_price is not None:
        query = query.filter(PhotographerProfile.price_per_hour >= min_price)
    
    if max_price is not None:
        query = query.filter(PhotographerProfile.price_per_hour <= max_price)
    
    # Sorting
    if sort_by == 'rating':
        query = query.order_by(PhotographerProfile.average_rating.desc())
    elif sort_by == 'price':
        query = query.order_by(PhotographerProfile.price_per_hour.asc())
    elif sort_by == 'reviews':
        query = query.order_by(PhotographerProfile.review_count.desc())
    
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    photographers = []
    for profile in pagination.items:
        user = User.query.get(profile.user_id)
        if not user:
            continue
        
        # Parse styles
        styles_list = []
        if profile.styles:
            style_ids = profile.styles.split(',')
            for style_id in style_ids:
                style_obj = Style.query.get(int(style_id))
                if style_obj:
                    styles_list.append({'id': style_obj.id, 'name': style_obj.name})
        
        photographers.append({
            'id': user.id,
            'username': user.username,
            'real_name': profile.real_name,
            'avatar': profile.avatar,
            'city': profile.city,
            'introduction': profile.introduction,
            'price_per_hour': profile.price_per_hour,
            'price_per_day': profile.price_per_day,
            'styles': styles_list,
            'average_rating': profile.average_rating,
            'review_count': profile.review_count,
            'is_verified': profile.is_verified
        })
    
    return jsonify({
        'photographers': photographers,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@photographers_bp.route('/<int:photographer_id>', methods=['GET'])
def get_photographer_detail(photographer_id):
    user = User.query.get_or_404(photographer_id)
    
    if user.role != 'photographer':
        return jsonify({'error': 'User is not a photographer'}), 400
    
    profile = user.photographer_profile
    if not profile:
        return jsonify({'error': 'Photographer profile not found'}), 404
    
    # Parse styles
    styles_list = []
    if profile.styles:
        style_ids = profile.styles.split(',')
        for style_id in style_ids:
            style_obj = Style.query.get(int(style_id))
            if style_obj:
                styles_list.append({'id': style_obj.id, 'name': style_obj.name})
    
    photographer_data = {
        'id': user.id,
        'username': user.username,
        'real_name': profile.real_name,
        'avatar': profile.avatar,
        'city': profile.city,
        'introduction': profile.introduction,
        'portfolio': profile.portfolio,
        'price_per_hour': profile.price_per_hour,
        'price_per_day': profile.price_per_day,
        'styles': styles_list,
        'average_rating': profile.average_rating,
        'review_count': profile.review_count,
        'is_verified': profile.is_verified
    }
    
    return jsonify(photographer_data), 200

@photographers_bp.route('/<int:photographer_id>/availability', methods=['GET'])
def get_photographer_availability(photographer_id):
    user = User.query.get_or_404(photographer_id)
    
    if user.role != 'photographer':
        return jsonify({'error': 'User is not a photographer'}), 400
    
    profile = user.photographer_profile
    if not profile:
        return jsonify({'error': 'Photographer profile not found'}), 404
    
    # Get date range from query params
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    query = Availability.query.filter_by(
        photographer_profile_id=profile.id,
        is_available=True
    )
    
    if start_date:
        try:
            start_date_obj = datetime.strptime(start_date, '%Y-%m-%d').date()
            query = query.filter(Availability.date >= start_date_obj)
        except ValueError:
            return jsonify({'error': 'Invalid start_date format. Use YYYY-MM-DD'}), 400
    
    if end_date:
        try:
            end_date_obj = datetime.strptime(end_date, '%Y-%m-%d').date()
            query = query.filter(Availability.date <= end_date_obj)
        except ValueError:
            return jsonify({'error': 'Invalid end_date format. Use YYYY-MM-DD'}), 400
    
    availabilities = query.order_by(Availability.date, Availability.start_time).all()
    
    # Group by date
    grouped_availabilities = {}
    for avail in availabilities:
        date_str = avail.date.isoformat()
        if date_str not in grouped_availabilities:
            grouped_availabilities[date_str] = []
        grouped_availabilities[date_str].append({
            'id': avail.id,
            'start_time': avail.start_time.isoformat(),
            'end_time': avail.end_time.isoformat(),
            'is_available': avail.is_available
        })
    
    # Convert to list format
    result = []
    for date_str, slots in grouped_availabilities.items():
        result.append({
            'date': date_str,
            'slots': slots
        })
    
    return jsonify(result), 200

@photographers_bp.route('/me/availability', methods=['POST'])
@login_required
def add_availability():
    if current_user.role != 'photographer':
        return jsonify({'error': 'Only photographers can manage availability'}), 403
    
    profile = current_user.photographer_profile
    if not profile:
        return jsonify({'error': 'Photographer profile not found'}), 404
    
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    required_fields = ['date', 'start_time', 'end_time']
    for field in required_fields:
        if field not in data:
            return jsonify({'error': f'Missing required field: {field}'}), 400
    
    try:
        date_obj = datetime.strptime(data['date'], '%Y-%m-%d').date()
        start_time_obj = datetime.strptime(data['start_time'], '%H:%M').time()
        end_time_obj = datetime.strptime(data['end_time'], '%H:%M').time()
    except ValueError as e:
        return jsonify({'error': f'Invalid date/time format: {str(e)}'}), 400
    
    # Validate time order
    if start_time_obj >= end_time_obj:
        return jsonify({'error': 'Start time must be before end time'}), 400
    
    # Check for overlapping slots
    existing = Availability.query.filter_by(
        photographer_profile_id=profile.id,
        date=date_obj
    ).all()
    
    for slot in existing:
        if (start_time_obj < slot.end_time and end_time_obj > slot.start_time):
            return jsonify({'error': 'Time slot overlaps with existing availability'}), 400
    
    try:
        availability = Availability(
            photographer_profile_id=profile.id,
            date=date_obj,
            start_time=start_time_obj,
            end_time=end_time_obj,
            is_available=data.get('is_available', True)
        )
        
        db.session.add(availability)
        db.session.commit()
        
        return jsonify({
            'message': 'Availability added successfully',
            'availability': {
                'id': availability.id,
                'date': availability.date.isoformat(),
                'start_time': availability.start_time.isoformat(),
                'end_time': availability.end_time.isoformat(),
                'is_available': availability.is_available
            }
        }), 201
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to add availability: {str(e)}'}), 500

@photographers_bp.route('/me/availability/<int:availability_id>', methods=['PUT'])
@login_required
def update_availability(availability_id):
    if current_user.role != 'photographer':
        return jsonify({'error': 'Only photographers can manage availability'}), 403
    
    profile = current_user.photographer_profile
    if not profile:
        return jsonify({'error': 'Photographer profile not found'}), 404
    
    availability = Availability.query.get_or_404(availability_id)
    
    if availability.photographer_profile_id != profile.id:
        return jsonify({'error': 'Not authorized to update this availability'}), 403
    
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    try:
        if 'date' in data:
            availability.date = datetime.strptime(data['date'], '%Y-%m-%d').date()
        if 'start_time' in data:
            availability.start_time = datetime.strptime(data['start_time'], '%H:%M').time()
        if 'end_time' in data:
            availability.end_time = datetime.strptime(data['end_time'], '%H:%M').time()
        if 'is_available' in data:
            availability.is_available = data['is_available']
        
        db.session.commit()
        
        return jsonify({
            'message': 'Availability updated successfully',
            'availability': {
                'id': availability.id,
                'date': availability.date.isoformat(),
                'start_time': availability.start_time.isoformat(),
                'end_time': availability.end_time.isoformat(),
                'is_available': availability.is_available
            }
        }), 200
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to update availability: {str(e)}'}), 500

@photographers_bp.route('/me/availability/<int:availability_id>', methods=['DELETE'])
@login_required
def delete_availability(availability_id):
    if current_user.role != 'photographer':
        return jsonify({'error': 'Only photographers can manage availability'}), 403
    
    profile = current_user.photographer_profile
    if not profile:
        return jsonify({'error': 'Photographer profile not found'}), 404
    
    availability = Availability.query.get_or_404(availability_id)
    
    if availability.photographer_profile_id != profile.id:
        return jsonify({'error': 'Not authorized to delete this availability'}), 403
    
    try:
        db.session.delete(availability)
        db.session.commit()
        
        return jsonify({'message': 'Availability deleted successfully'}), 200
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to delete availability: {str(e)}'}), 500

@photographers_bp.route('/styles', methods=['GET'])
def get_styles():
    styles = Style.query.all()
    
    styles_list = []
    for style in styles:
        styles_list.append({
            'id': style.id,
            'name': style.name,
            'description': style.description,
            'icon': style.icon
        })
    
    return jsonify(styles_list), 200

@photographers_bp.route('/cities', methods=['GET'])
def get_cities():
    cities = City.query.all()
    
    cities_list = []
    for city in cities:
        cities_list.append({
            'id': city.id,
            'name': city.name,
            'province': city.province
        })
    
    return jsonify(cities_list), 200
