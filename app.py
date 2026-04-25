from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_cors import CORS
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from config import Config
import os
import logging

db = SQLAlchemy()
login_manager = LoginManager()

# Logger setup
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Cache for models to avoid repeated imports
_models_loaded = False
User = None
Style = None
City = None

def _load_models():
    """Lazy load models once to avoid circular import issues"""
    global _models_loaded, User, Style, City
    if not _models_loaded:
        from models import User as UserModel, Style as StyleModel, City as CityModel
        User = UserModel
        Style = StyleModel
        City = CityModel
        _models_loaded = True

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    
    # Ensure upload folder exists
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    
    db.init_app(app)
    login_manager.init_app(app)
    CORS(app)
    
    # Load models once
    _load_models()
    
    # Login manager setup
    @login_manager.user_loader
    def load_user(user_id):
        if User is None:
            return None
        return User.query.get(int(user_id))
    
    # Register blueprints with graceful degradation
    blueprints = [
        ('routes.auth', 'auth_bp', '/api/auth'),
        ('routes.users', 'users_bp', '/api/users'),
        ('routes.photographers', 'photographers_bp', '/api/photographers'),
        ('routes.bookings', 'bookings_bp', '/api/bookings'),
        ('routes.reviews', 'reviews_bp', '/api/reviews'),
        ('routes.portfolio', 'portfolio_bp', '/api/portfolio'),
        ('routes.contract', 'contract_bp', '/api/contract'),
        ('routes.deposit', 'deposit_bp', '/api/deposit'),
        ('routes.recommendation', 'recommendation_bp', '/api/recommendation'),
        ('routes.notification', 'notification_bp', '/api/notification'),
    ]
    
    for module_name, blueprint_name, url_prefix in blueprints:
        try:
            module = __import__(module_name, fromlist=[blueprint_name])
            blueprint = getattr(module, blueprint_name)
            app.register_blueprint(blueprint, url_prefix=url_prefix)
            logger.info(f"Successfully registered blueprint: {module_name}{url_prefix}")
        except (ImportError, AttributeError) as e:
            logger.warning(f"Failed to load blueprint {module_name}: {str(e)}. Continuing without it.")
    
    # Root route
    @app.route('/')
    def index():
        return jsonify({'message': 'Photography Booking API', 'version': '1.0.0'})
    
    # Error handlers
    @app.errorhandler(404)
    def not_found_error(error):
        return jsonify({'error': 'Not Found'}), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        # Only rollback if there's an active database session with errors
        try:
            if db.session.is_active:
                # Check if there are any pending database operations that might need rollback
                if db.session.dirty or db.session.new:
                    logger.warning("Rolling back database session due to 500 error")
                    db.session.rollback()
        except SQLAlchemyError as e:
            logger.error(f"Error during session rollback: {str(e)}")
        
        return jsonify({'error': 'Internal Server Error'}), 500
    
    # Database error handler for routes
    @app.errorhandler(SQLAlchemyError)
    def handle_sqlalchemy_error(error):
        logger.error(f"Database error: {str(error)}")
        try:
            db.session.rollback()
        except Exception:
            pass
        return jsonify({'error': 'Database operation failed'}), 500
    
    return app

def init_default_data(app):
    """Initialize default data with proper concurrency handling"""
    with app.app_context():
        db.create_all()
        
        if Style is None or City is None:
            _load_models()
        
        # Default styles
        default_styles = [
            ('人像', '专注于人物肖像拍摄', 'portrait'),
            ('风景', '自然风景和城市景观', 'landscape'),
            ('婚礼', '婚礼活动拍摄', 'wedding'),
            ('商业', '商业产品和服务拍摄', 'commercial'),
            ('街拍', '街头纪实摄影', 'street'),
            ('美食', '美食和餐厅拍摄', 'food'),
            ('时尚', '时尚和服装拍摄', 'fashion'),
            ('活动', '各类活动拍摄', 'event'),
        ]
        
        # Use try-except with IntegrityError to handle concurrent inserts
        for name, description, icon in default_styles:
            try:
                # First try to add directly, relying on database unique constraint
                style = Style(name=name, description=description, icon=icon)
                db.session.add(style)
                db.session.commit()
                logger.info(f"Added default style: {name}")
            except IntegrityError:
                # If duplicate, rollback and continue
                db.session.rollback()
                logger.debug(f"Style already exists: {name}")
            except SQLAlchemyError as e:
                db.session.rollback()
                logger.error(f"Failed to add style {name}: {str(e)}")
        
        # Default cities
        default_cities = [
            ('北京', '北京市'),
            ('上海', '上海市'),
            ('广州', '广东省'),
            ('深圳', '广东省'),
            ('杭州', '浙江省'),
            ('成都', '四川省'),
            ('武汉', '湖北省'),
            ('南京', '江苏省'),
            ('西安', '陕西省'),
            ('重庆', '重庆市'),
        ]
        
        for name, province in default_cities:
            try:
                city = City(name=name, province=province)
                db.session.add(city)
                db.session.commit()
                logger.info(f"Added default city: {name}")
            except IntegrityError:
                db.session.rollback()
                logger.debug(f"City already exists: {name}")
            except SQLAlchemyError as e:
                db.session.rollback()
                logger.error(f"Failed to add city {name}: {str(e)}")

if __name__ == '__main__':
    # Get configuration from environment variables with safe defaults
    # Debug mode: NEVER enable in production
    debug_mode = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    
    # Host: default to localhost for security, use 0.0.0.0 only if explicitly set
    host = os.environ.get('FLASK_HOST', '127.0.0.1')
    
    # Port
    port = int(os.environ.get('FLASK_PORT', '5000'))
    
    # Environment warning
    if debug_mode and host == '0.0.0.0':
        logger.warning("=" * 60)
        logger.warning("WARNING: Debug mode is enabled with public access!")
        logger.warning("This is extremely dangerous for production environments.")
        logger.warning("Anyone can execute arbitrary code on your server.")
        logger.warning("=" * 60)
    
    app = create_app()
    
    # Initialize default data
    init_default_data(app)
    
    logger.info(f"Starting server on {host}:{port} (debug={debug_mode})")
    app.run(debug=debug_mode, host=host, port=port)
