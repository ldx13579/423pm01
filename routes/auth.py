from flask import Blueprint, request, jsonify
from flask_login import login_user, logout_user, login_required, current_user
from app import db
from models import User, UserProfile, PhotographerProfile

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    required_fields = ['username', 'email', 'password', 'role']
    for field in required_fields:
        if field not in data:
            return jsonify({'error': f'Missing required field: {field}'}), 400
    
    if User.query.filter_by(username=data['username']).first():
        return jsonify({'error': 'Username already exists'}), 400
    
    if User.query.filter_by(email=data['email']).first():
        return jsonify({'error': 'Email already exists'}), 400
    
    if data['role'] not in ['user', 'photographer']:
        return jsonify({'error': 'Role must be either user or photographer'}), 400
    
    try:
        user = User(
            username=data['username'],
            email=data['email'],
            role=data['role']
        )
        user.set_password(data['password'])
        
        db.session.add(user)
        db.session.flush()  # Get user ID
        
        # Create profile based on role
        if data['role'] == 'user':
            profile = UserProfile(user_id=user.id)
            db.session.add(profile)
        else:
            profile = PhotographerProfile(user_id=user.id)
            db.session.add(profile)
        
        db.session.commit()
        
        return jsonify({
            'message': 'User registered successfully',
            'user': {
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'role': user.role
            }
        }), 201
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Registration failed: {str(e)}'}), 500

@auth_bp.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    username = data.get('username')
    password = data.get('password')
    
    if not username or not password:
        return jsonify({'error': 'Username and password are required'}), 400
    
    user = User.query.filter_by(username=username).first()
    
    if not user or not user.check_password(password):
        return jsonify({'error': 'Invalid username or password'}), 401
    
    login_user(user)
    
    return jsonify({
        'message': 'Login successful',
        'user': {
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'role': user.role
        }
    }), 200

@auth_bp.route('/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    return jsonify({'message': 'Logout successful'}), 200

@auth_bp.route('/me', methods=['GET'])
@login_required
def get_current_user():
    user_data = {
        'id': current_user.id,
        'username': current_user.username,
        'email': current_user.email,
        'role': current_user.role,
        'created_at': current_user.created_at.isoformat() if current_user.created_at else None
    }
    
    # Add profile data
    if current_user.role == 'user':
        profile = current_user.user_profile
        if profile:
            user_data.update({
                'real_name': profile.real_name,
                'phone': profile.phone,
                'avatar': profile.avatar,
                'city': profile.city,
                'introduction': profile.introduction
            })
    else:
        profile = current_user.photographer_profile
        if profile:
            user_data.update({
                'real_name': profile.real_name,
                'phone': profile.phone,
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

@auth_bp.route('/me', methods=['PUT'])
@login_required
def update_current_user():
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    # Update user email if provided
    if 'email' in data:
        if data['email'] != current_user.email:
            if User.query.filter_by(email=data['email']).first():
                return jsonify({'error': 'Email already exists'}), 400
            current_user.email = data['email']
    
    # Update profile
    try:
        if current_user.role == 'user':
            profile = current_user.user_profile
            if profile:
                profile.real_name = data.get('real_name', profile.real_name)
                profile.phone = data.get('phone', profile.phone)
                profile.avatar = data.get('avatar', profile.avatar)
                profile.city = data.get('city', profile.city)
                profile.introduction = data.get('introduction', profile.introduction)
        else:
            profile = current_user.photographer_profile
            if profile:
                profile.real_name = data.get('real_name', profile.real_name)
                profile.phone = data.get('phone', profile.phone)
                profile.avatar = data.get('avatar', profile.avatar)
                profile.city = data.get('city', profile.city)
                profile.introduction = data.get('introduction', profile.introduction)
                profile.portfolio = data.get('portfolio', profile.portfolio)
                profile.price_per_hour = data.get('price_per_hour', profile.price_per_hour)
                profile.price_per_day = data.get('price_per_day', profile.price_per_day)
                profile.styles = data.get('styles', profile.styles)
        
        db.session.commit()
        return jsonify({'message': 'Profile updated successfully'}), 200
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Update failed: {str(e)}'}), 500
