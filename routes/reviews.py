from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from datetime import datetime
from app import db
from models import User, PhotographerProfile, Booking, Review

reviews_bp = Blueprint('reviews', __name__)

@reviews_bp.route('/', methods=['POST'])
@login_required
def create_review():
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    required_fields = ['booking_id', 'rating']
    for field in required_fields:
        if field not in data:
            return jsonify({'error': f'Missing required field: {field}'}), 400
    
    booking = Booking.query.get(data['booking_id'])
    if not booking:
        return jsonify({'error': 'Booking not found'}), 404
    
    # Check authorization
    if current_user.id not in [booking.user_id, booking.photographer_id]:
        return jsonify({'error': 'Not authorized to review this booking'}), 403
    
    # Check if booking is completed
    if booking.status != Booking.STATUS_COMPLETED:
        return jsonify({'error': 'Can only review completed bookings'}), 400
    
    # Check if user has already reviewed this booking
    existing_review = Review.query.filter_by(
        booking_id=booking.id,
        reviewer_id=current_user.id
    ).first()
    
    if existing_review:
        return jsonify({'error': 'You have already reviewed this booking'}), 400
    
    # Validate rating
    rating = data['rating']
    if not isinstance(rating, int) or rating < 1 or rating > 5:
        return jsonify({'error': 'Rating must be an integer between 1 and 5'}), 400
    
    # Determine who is being reviewed
    if current_user.id == booking.user_id:
        # User is reviewing the photographer
        reviewee_id = booking.photographer_id
    else:
        # Photographer is reviewing the user
        reviewee_id = booking.user_id
    
    try:
        review = Review(
            booking_id=booking.id,
            reviewer_id=current_user.id,
            reviewee_id=reviewee_id,
            rating=rating,
            comment=data.get('comment'),
            is_public=data.get('is_public', True)
        )
        
        db.session.add(review)
        
        # Update photographer's average rating if reviewing a photographer
        reviewee = User.query.get(reviewee_id)
        if reviewee and reviewee.role == 'photographer':
            photog_profile = reviewee.photographer_profile
            if photog_profile:
                # Calculate new average
                old_total = photog_profile.average_rating * photog_profile.review_count
                new_count = photog_profile.review_count + 1
                new_average = (old_total + rating) / new_count
                
                photog_profile.average_rating = round(new_average, 1)
                photog_profile.review_count = new_count
        
        db.session.commit()
        
        return jsonify({
            'message': 'Review created successfully',
            'review': {
                'id': review.id,
                'booking_id': review.booking_id,
                'reviewer_id': review.reviewer_id,
                'reviewee_id': review.reviewee_id,
                'rating': review.rating,
                'comment': review.comment,
                'is_public': review.is_public,
                'created_at': review.created_at.isoformat()
            }
        }), 201
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to create review: {str(e)}'}), 500

@reviews_bp.route('/<int:review_id>', methods=['GET'])
@login_required
def get_review(review_id):
    review = Review.query.get_or_404(review_id)
    
    # Check if review is public or if user is involved
    if not review.is_public and current_user.id not in [review.reviewer_id, review.reviewee_id]:
        return jsonify({'error': 'Not authorized to view this review'}), 403
    
    review_data = {
        'id': review.id,
        'booking_id': review.booking_id,
        'reviewer_id': review.reviewer_id,
        'reviewee_id': review.reviewee_id,
        'rating': review.rating,
        'comment': review.comment,
        'is_public': review.is_public,
        'created_at': review.created_at.isoformat()
    }
    
    # Add reviewer info
    reviewer = User.query.get(review.reviewer_id)
    if reviewer:
        if reviewer.role == 'user':
            reviewer_profile = reviewer.user_profile
        else:
            reviewer_profile = reviewer.photographer_profile
        
        review_data['reviewer'] = {
            'id': reviewer.id,
            'username': reviewer.username,
            'real_name': reviewer_profile.real_name if reviewer_profile else None,
            'avatar': reviewer_profile.avatar if reviewer_profile else None
        }
    
    return jsonify(review_data), 200

@reviews_bp.route('/photographer/<int:photographer_id>', methods=['GET'])
def get_photographer_reviews(photographer_id):
    photographer = User.query.get_or_404(photographer_id)
    
    if photographer.role != 'photographer':
        return jsonify({'error': 'User is not a photographer'}), 400
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    
    query = Review.query.filter_by(
        reviewee_id=photographer_id,
        is_public=True
    ).order_by(Review.created_at.desc())
    
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    reviews = []
    for review in pagination.items:
        review_data = {
            'id': review.id,
            'booking_id': review.booking_id,
            'reviewer_id': review.reviewer_id,
            'rating': review.rating,
            'comment': review.comment,
            'created_at': review.created_at.isoformat()
        }
        
        # Add reviewer info
        reviewer = User.query.get(review.reviewer_id)
        if reviewer:
            reviewer_profile = reviewer.user_profile
            review_data['reviewer'] = {
                'id': reviewer.id,
                'username': reviewer.username,
                'real_name': reviewer_profile.real_name if reviewer_profile else None,
                'avatar': reviewer_profile.avatar if reviewer_profile else None
            }
        
        reviews.append(review_data)
    
    return jsonify({
        'reviews': reviews,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@reviews_bp.route('/me/received', methods=['GET'])
@login_required
def get_my_received_reviews():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    
    query = Review.query.filter_by(
        reviewee_id=current_user.id
    ).order_by(Review.created_at.desc())
    
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    reviews = []
    for review in pagination.items:
        review_data = {
            'id': review.id,
            'booking_id': review.booking_id,
            'reviewer_id': review.reviewer_id,
            'rating': review.rating,
            'comment': review.comment,
            'is_public': review.is_public,
            'created_at': review.created_at.isoformat()
        }
        
        # Add reviewer info
        reviewer = User.query.get(review.reviewer_id)
        if reviewer:
            if reviewer.role == 'user':
                reviewer_profile = reviewer.user_profile
            else:
                reviewer_profile = reviewer.photographer_profile
            
            review_data['reviewer'] = {
                'id': reviewer.id,
                'username': reviewer.username,
                'real_name': reviewer_profile.real_name if reviewer_profile else None,
                'avatar': reviewer_profile.avatar if reviewer_profile else None
            }
        
        reviews.append(review_data)
    
    return jsonify({
        'reviews': reviews,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@reviews_bp.route('/me/written', methods=['GET'])
@login_required
def get_my_written_reviews():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    
    query = Review.query.filter_by(
        reviewer_id=current_user.id
    ).order_by(Review.created_at.desc())
    
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    reviews = []
    for review in pagination.items:
        review_data = {
            'id': review.id,
            'booking_id': review.booking_id,
            'reviewee_id': review.reviewee_id,
            'rating': review.rating,
            'comment': review.comment,
            'is_public': review.is_public,
            'created_at': review.created_at.isoformat()
        }
        
        # Add reviewee info
        reviewee = User.query.get(review.reviewee_id)
        if reviewee:
            if reviewee.role == 'user':
                reviewee_profile = reviewee.user_profile
            else:
                reviewee_profile = reviewee.photographer_profile
            
            review_data['reviewee'] = {
                'id': reviewee.id,
                'username': reviewee.username,
                'real_name': reviewee_profile.real_name if reviewee_profile else None,
                'avatar': reviewee_profile.avatar if reviewee_profile else None
            }
        
        reviews.append(review_data)
    
    return jsonify({
        'reviews': reviews,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@reviews_bp.route('/<int:review_id>', methods=['PUT'])
@login_required
def update_review(review_id):
    review = Review.query.get_or_404(review_id)
    
    if review.reviewer_id != current_user.id:
        return jsonify({'error': 'Not authorized to update this review'}), 403
    
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    try:
        if 'rating' in data:
            rating = data['rating']
            if not isinstance(rating, int) or rating < 1 or rating > 5:
                return jsonify({'error': 'Rating must be an integer between 1 and 5'}), 400
            
            # Update photographer's average rating if reviewing a photographer
            reviewee = User.query.get(review.reviewee_id)
            if reviewee and reviewee.role == 'photographer':
                photog_profile = reviewee.photographer_profile
                if photog_profile:
                    old_total = photog_profile.average_rating * photog_profile.review_count
                    old_total = old_total - review.rating + rating
                    new_average = old_total / photog_profile.review_count
                    photog_profile.average_rating = round(new_average, 1)
            
            review.rating = rating
        
        if 'comment' in data:
            review.comment = data['comment']
        
        if 'is_public' in data:
            review.is_public = data['is_public']
        
        db.session.commit()
        
        return jsonify({
            'message': 'Review updated successfully',
            'review': {
                'id': review.id,
                'rating': review.rating,
                'comment': review.comment,
                'is_public': review.is_public,
                'updated_at': review.updated_at.isoformat()
            }
        }), 200
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to update review: {str(e)}'}), 500
