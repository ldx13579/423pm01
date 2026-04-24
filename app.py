from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_cors import CORS
from config import Config
import os

db = SQLAlchemy()
login_manager = LoginManager()

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    
    # Ensure upload folder exists
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    
    db.init_app(app)
    login_manager.init_app(app)
    CORS(app)
    
    # Login manager setup
    @login_manager.user_loader
    def load_user(user_id):
        from models import User
        return User.query.get(int(user_id))
    
    # Register blueprints
    from routes.auth import auth_bp
    from routes.users import users_bp
    from routes.photographers import photographers_bp
    from routes.bookings import bookings_bp
    from routes.reviews import reviews_bp
    
    app.register_blueprint(auth_bp, url_prefix='/api/auth')
    app.register_blueprint(users_bp, url_prefix='/api/users')
    app.register_blueprint(photographers_bp, url_prefix='/api/photographers')
    app.register_blueprint(bookings_bp, url_prefix='/api/bookings')
    app.register_blueprint(reviews_bp, url_prefix='/api/reviews')
    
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
        db.session.rollback()
        return jsonify({'error': 'Internal Server Error'}), 500
    
    return app

if __name__ == '__main__':
    app = create_app()
    
    with app.app_context():
        db.create_all()
        
        # Initialize default data
        from models import Style, City
        
        # Add default styles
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
        
        for name, description, icon in default_styles:
            if not Style.query.filter_by(name=name).first():
                style = Style(name=name, description=description, icon=icon)
                db.session.add(style)
        
        # Add default cities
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
            if not City.query.filter_by(name=name).first():
                city = City(name=name, province=province)
                db.session.add(city)
        
        db.session.commit()
    
    app.run(debug=True, host='0.0.0.0', port=5000)
