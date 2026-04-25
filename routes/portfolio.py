from flask import Blueprint, request, jsonify, current_app
from flask_login import login_required, current_user
from datetime import datetime
from werkzeug.utils import secure_filename
import os
import uuid
from app import db
from models import PhotographerProfile, PortfolioAlbum, PortfolioImage, Style, BrowseHistory, UserPreference

portfolio_bp = Blueprint('portfolio', __name__)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

def _match_comma_separated_id(column, target_id):
    """精确匹配逗号分隔的ID列表中的某个值
    解决 LIKE '%1%' 会匹配 1,10,11 的问题
    
    在SQLite中使用: ',' || column || ',' LIKE '%,target_id,%'
    """
    from sqlalchemy import func, literal
    
    target_str = f',{target_id},'
    return (',' + func.coalesce(column, literal('')) + ',').like(target_str)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def generate_unique_filename(filename):
    ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else 'jpg'
    return f"{uuid.uuid4().hex}.{ext}"

def save_image(file):
    if not file or file.filename == '':
        return None
    
    if not allowed_file(file.filename):
        return None
    
    filename = generate_unique_filename(file.filename)
    upload_folder = current_app.config['UPLOAD_FOLDER']
    
    # Create subfolder for portfolio
    portfolio_folder = os.path.join(upload_folder, 'portfolio')
    os.makedirs(portfolio_folder, exist_ok=True)
    
    filepath = os.path.join(portfolio_folder, filename)
    file.save(filepath)
    
    # Return relative URL path
    return f'/uploads/portfolio/{filename}'

def record_browse(photographer_id, view_type='portfolio', album_id=None, city=None, style_ids=None, keywords=None):
    if current_user.is_authenticated and current_user.role == 'user':
        try:
            history = BrowseHistory(
                user_id=current_user.id,
                photographer_id=photographer_id,
                view_type=view_type,
                album_id=album_id,
                city=city,
                style_ids=style_ids,
                search_keywords=keywords
            )
            db.session.add(history)
            
            # Update user preferences
            pref = UserPreference.query.filter_by(user_id=current_user.id).first()
            if not pref:
                pref = UserPreference(user_id=current_user.id)
                db.session.add(pref)
            
            pref.total_views = (pref.total_views or 0) + 1
            
            # Update city preference
            if city:
                cities = set(pref.preferred_cities.split(',')) if pref.preferred_cities else set()
                cities.add(city)
                pref.preferred_cities = ','.join(cities)
            
            # Update style preference
            if style_ids:
                styles = set(pref.preferred_styles.split(',')) if pref.preferred_styles else set()
                for sid in style_ids.split(','):
                    if sid.strip():
                        styles.add(sid.strip())
                pref.preferred_styles = ','.join(styles)
            
            db.session.commit()
        except Exception:
            db.session.rollback()

@portfolio_bp.route('/albums', methods=['POST'])
@login_required
def create_album():
    if current_user.role != 'photographer':
        return jsonify({'error': 'Only photographers can manage portfolio'}), 403
    
    profile = current_user.photographer_profile
    if not profile:
        return jsonify({'error': 'Photographer profile not found'}), 404
    
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    required_fields = ['title']
    for field in required_fields:
        if field not in data:
            return jsonify({'error': f'Missing required field: {field}'}), 400
    
    try:
        album = PortfolioAlbum(
            photographer_profile_id=profile.id,
            title=data['title'],
            description=data.get('description'),
            styles=data.get('styles'),
            scenes=data.get('scenes'),
            is_public=data.get('is_public', True)
        )
        
        db.session.add(album)
        db.session.commit()
        
        return jsonify({
            'message': 'Album created successfully',
            'album': {
                'id': album.id,
                'title': album.title,
                'description': album.description,
                'cover_image': album.cover_image,
                'styles': album.styles,
                'scenes': album.scenes,
                'is_public': album.is_public,
                'created_at': album.created_at.isoformat() if album.created_at else None
            }
        }), 201
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to create album: {str(e)}'}), 500

@portfolio_bp.route('/albums/<int:album_id>', methods=['PUT'])
@login_required
def update_album(album_id):
    if current_user.role != 'photographer':
        return jsonify({'error': 'Only photographers can manage portfolio'}), 403
    
    album = PortfolioAlbum.query.get_or_404(album_id)
    
    profile = current_user.photographer_profile
    if not profile or album.photographer_profile_id != profile.id:
        return jsonify({'error': 'Not authorized to update this album'}), 403
    
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    try:
        if 'title' in data:
            album.title = data['title']
        if 'description' in data:
            album.description = data['description']
        if 'styles' in data:
            album.styles = data['styles']
        if 'scenes' in data:
            album.scenes = data['scenes']
        if 'is_public' in data:
            album.is_public = data['is_public']
        
        db.session.commit()
        
        return jsonify({
            'message': 'Album updated successfully',
            'album': {
                'id': album.id,
                'title': album.title,
                'description': album.description,
                'cover_image': album.cover_image,
                'styles': album.styles,
                'scenes': album.scenes,
                'is_public': album.is_public,
                'updated_at': album.updated_at.isoformat() if album.updated_at else None
            }
        }), 200
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to update album: {str(e)}'}), 500

@portfolio_bp.route('/albums/<int:album_id>', methods=['DELETE'])
@login_required
def delete_album(album_id):
    if current_user.role != 'photographer':
        return jsonify({'error': 'Only photographers can manage portfolio'}), 403
    
    album = PortfolioAlbum.query.get_or_404(album_id)
    
    profile = current_user.photographer_profile
    if not profile or album.photographer_profile_id != profile.id:
        return jsonify({'error': 'Not authorized to delete this album'}), 403
    
    try:
        db.session.delete(album)
        db.session.commit()
        
        return jsonify({'message': 'Album deleted successfully'}), 200
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to delete album: {str(e)}'}), 500

@portfolio_bp.route('/albums/<int:album_id>/images', methods=['POST'])
@login_required
def upload_images(album_id):
    if current_user.role != 'photographer':
        return jsonify({'error': 'Only photographers can manage portfolio'}), 403
    
    album = PortfolioAlbum.query.get_or_404(album_id)
    
    profile = current_user.photographer_profile
    if not profile or album.photographer_profile_id != profile.id:
        return jsonify({'error': 'Not authorized to upload to this album'}), 403
    
    if 'images' not in request.files:
        return jsonify({'error': 'No images provided'}), 400
    
    files = request.files.getlist('images')
    if not files or files[0].filename == '':
        return jsonify({'error': 'No images selected'}), 400
    
    uploaded_images = []
    descriptions = request.form.getlist('descriptions') if request.form else []
    
    try:
        for idx, file in enumerate(files):
            if file and file.filename:
                image_url = save_image(file)
                if image_url:
                    description = descriptions[idx] if idx < len(descriptions) else None
                    
                    image = PortfolioImage(
                        album_id=album.id,
                        image_url=image_url,
                        description=description,
                        sort_order=idx
                    )
                    db.session.add(image)
                    
                    uploaded_images.append({
                        'id': len(uploaded_images) + 1,
                        'image_url': image_url,
                        'description': description
                    })
                    
                    # Set first image as cover if not set
                    if not album.cover_image:
                        album.cover_image = image_url
        
        db.session.commit()
        
        return jsonify({
            'message': f'Successfully uploaded {len(uploaded_images)} images',
            'images': uploaded_images
        }), 201
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to upload images: {str(e)}'}), 500

@portfolio_bp.route('/images/<int:image_id>', methods=['DELETE'])
@login_required
def delete_image(image_id):
    if current_user.role != 'photographer':
        return jsonify({'error': 'Only photographers can manage portfolio'}), 403
    
    image = PortfolioImage.query.get_or_404(image_id)
    album = PortfolioAlbum.query.get(image.album_id)
    
    if not album:
        return jsonify({'error': 'Album not found'}), 404
    
    profile = current_user.photographer_profile
    if not profile or album.photographer_profile_id != profile.id:
        return jsonify({'error': 'Not authorized to delete this image'}), 403
    
    try:
        # Update cover if deleting the cover image
        if image.is_cover or image.image_url == album.cover_image:
            # Find another image to be cover
            new_cover = PortfolioImage.query.filter(
                PortfolioImage.album_id == album.id,
                PortfolioImage.id != image.id
            ).first()
            album.cover_image = new_cover.image_url if new_cover else None
        
        db.session.delete(image)
        db.session.commit()
        
        return jsonify({'message': 'Image deleted successfully'}), 200
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Failed to delete image: {str(e)}'}), 500

@portfolio_bp.route('/photographer/<int:photographer_id>/albums', methods=['GET'])
def get_photographer_albums(photographer_id):
    photographer = PhotographerProfile.query.filter_by(user_id=photographer_id).first()
    if not photographer:
        return jsonify({'error': 'Photographer not found'}), 404
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 12, type=int)
    style = request.args.get('style')
    scene = request.args.get('scene')
    
    query = PortfolioAlbum.query.filter_by(
        photographer_profile_id=photographer.id,
        is_public=True
    )
    
    if style:
        query = query.filter(_match_comma_separated_id(PortfolioAlbum.styles, style))
    
    if scene:
        query = query.filter(_match_comma_separated_id(PortfolioAlbum.scenes, scene))
    
    pagination = query.order_by(PortfolioAlbum.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    albums = []
    for album in pagination.items:
        album_data = {
            'id': album.id,
            'title': album.title,
            'description': album.description,
            'cover_image': album.cover_image,
            'styles': album.styles,
            'scenes': album.scenes,
            'view_count': album.view_count,
            'like_count': album.like_count,
            'created_at': album.created_at.isoformat() if album.created_at else None
        }
        
        # Count images in album
        album_data['image_count'] = album.images.count()
        
        # Parse styles
        if album.styles:
            style_list = []
            for style_id in album.styles.split(','):
                if style_id.strip():
                    s = Style.query.get(int(style_id.strip()))
                    if s:
                        style_list.append({'id': s.id, 'name': s.name})
            album_data['styles_list'] = style_list
        
        albums.append(album_data)
    
    # Record browse history if user is viewing
    record_browse(photographer_id, view_type='portfolio', city=photographer.city, style_ids=request.args.get('style'))
    
    return jsonify({
        'albums': albums,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page,
        'photographer': {
            'id': photographer.user_id,
            'real_name': photographer.real_name,
            'avatar': photographer.avatar,
            'city': photographer.city,
            'average_rating': photographer.average_rating
        }
    }), 200

@portfolio_bp.route('/albums/<int:album_id>', methods=['GET'])
def get_album_detail(album_id):
    album = PortfolioAlbum.query.get_or_404(album_id)
    
    # Check if album is public or owner
    if not album.is_public:
        if not current_user.is_authenticated:
            return jsonify({'error': 'Album is private'}), 403
        
        if current_user.role != 'photographer':
            return jsonify({'error': 'Album is private'}), 403
        
        profile = current_user.photographer_profile
        if not profile or album.photographer_profile_id != profile.id:
            return jsonify({'error': 'Album is private'}), 403
    
    # Increment view count
    album.view_count = (album.view_count or 0) + 1
    db.session.commit()
    
    # Get images
    images = album.images.order_by(PortfolioImage.sort_order).all()
    images_list = []
    for img in images:
        images_list.append({
            'id': img.id,
            'image_url': img.image_url,
            'thumbnail_url': img.thumbnail_url,
            'description': img.description,
            'sort_order': img.sort_order,
            'is_cover': img.is_cover
        })
    
    # Get photographer info
    photographer = PhotographerProfile.query.get(album.photographer_profile_id)
    
    # Record browse
    if photographer:
        record_browse(photographer.user_id, view_type='portfolio', album_id=album.id, 
                      city=photographer.city, style_ids=album.styles)
    
    return jsonify({
        'album': {
            'id': album.id,
            'title': album.title,
            'description': album.description,
            'cover_image': album.cover_image,
            'styles': album.styles,
            'scenes': album.scenes,
            'is_public': album.is_public,
            'view_count': album.view_count,
            'like_count': album.like_count,
            'created_at': album.created_at.isoformat() if album.created_at else None,
            'updated_at': album.updated_at.isoformat() if album.updated_at else None
        },
        'images': images_list,
        'photographer': {
            'id': photographer.user_id if photographer else None,
            'real_name': photographer.real_name if photographer else None,
            'avatar': photographer.avatar if photographer else None,
            'city': photographer.city if photographer else None
        }
    }), 200

@portfolio_bp.route('/albums/<int:album_id>/like', methods=['POST'])
@login_required
def like_album(album_id):
    album = PortfolioAlbum.query.get_or_404(album_id)
    
    if not album.is_public:
        return jsonify({'error': 'Cannot like private album'}), 403
    
    # Simple like - just increment count
    # In a real app, you'd want to track who liked what
    album.like_count = (album.like_count or 0) + 1
    db.session.commit()
    
    # Update user preference if user
    if current_user.role == 'user':
        photographer = PhotographerProfile.query.get(album.photographer_profile_id)
        if photographer:
            pref = UserPreference.query.filter_by(user_id=current_user.id).first()
            if not pref:
                pref = UserPreference(user_id=current_user.id)
                db.session.add(pref)
            
            pref.total_likes = (pref.total_likes or 0) + 1
            db.session.commit()
            
            # Record like in browse history
            try:
                recent_history = BrowseHistory.query.filter_by(
                    user_id=current_user.id,
                    photographer_id=photographer.user_id,
                    album_id=album.id
                ).order_by(BrowseHistory.created_at.desc()).first()
                
                if recent_history:
                    recent_history.liked = True
                    db.session.commit()
            except Exception:
                pass
    
    return jsonify({
        'message': 'Album liked successfully',
        'like_count': album.like_count
    }), 200

@portfolio_bp.route('/explore', methods=['GET'])
def explore_portfolios():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    city = request.args.get('city')
    style = request.args.get('style')
    scene = request.args.get('scene')
    sort_by = request.args.get('sort_by', 'popular')  # popular, recent, views
    
    query = PortfolioAlbum.query.filter_by(is_public=True)
    
    # Filter by photographer's city
    if city:
        query = query.join(PhotographerProfile).filter(
            PhotographerProfile.city == city
        )
    
    if style:
        query = query.filter(_match_comma_separated_id(PortfolioAlbum.styles, style))
    
    if scene:
        query = query.filter(_match_comma_separated_id(PortfolioAlbum.scenes, scene))
    
    # Sort
    if sort_by == 'popular':
        query = query.order_by(PortfolioAlbum.like_count.desc())
    elif sort_by == 'recent':
        query = query.order_by(PortfolioAlbum.created_at.desc())
    elif sort_by == 'views':
        query = query.order_by(PortfolioAlbum.view_count.desc())
    
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    albums = []
    for album in pagination.items:
        photographer = PhotographerProfile.query.get(album.photographer_profile_id)
        
        album_data = {
            'id': album.id,
            'title': album.title,
            'description': album.description,
            'cover_image': album.cover_image,
            'styles': album.styles,
            'scenes': album.scenes,
            'view_count': album.view_count,
            'like_count': album.like_count,
            'created_at': album.created_at.isoformat() if album.created_at else None,
            'photographer': {
                'id': photographer.user_id if photographer else None,
                'real_name': photographer.real_name if photographer else None,
                'avatar': photographer.avatar if photographer else None,
                'city': photographer.city if photographer else None,
                'average_rating': photographer.average_rating if photographer else None
            }
        }
        albums.append(album_data)
    
    return jsonify({
        'albums': albums,
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page,
        'filters': {
            'city': city,
            'style': style,
            'scene': scene,
            'sort_by': sort_by
        }
    }), 200
