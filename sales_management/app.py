from flask import Flask, render_template, redirect, url_for
from flask_login import LoginManager, current_user
from config import Config
from models import db, User, UserRole
import os

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    
    # Initialize extensions
    db.init_app(app)
    
    login_manager = LoginManager()
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Vui lòng đăng nhập để truy cập.'
    login_manager.login_message_category = 'warning'
    
    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))
    
    # Create upload folder
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    
    # Register blueprints
    from routes.auth import auth_bp
    from routes.main import main_bp
    from routes.products import products_bp
    from routes.customers import customers_bp
    from routes.orders import orders_bp
    from routes.inventory import inventory_bp
    from routes.transactions import transactions_bp
    from routes.reports import reports_bp
    from routes.settings import settings_bp
    from routes.api import api_bp
    
    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(products_bp, url_prefix='/products')
    app.register_blueprint(customers_bp, url_prefix='/customers')
    app.register_blueprint(orders_bp, url_prefix='/orders')
    app.register_blueprint(inventory_bp, url_prefix='/inventory')
    app.register_blueprint(transactions_bp, url_prefix='/transactions')
    app.register_blueprint(reports_bp, url_prefix='/reports')
    app.register_blueprint(settings_bp, url_prefix='/settings')
    app.register_blueprint(api_bp, url_prefix='/api')
    
    # Template context processors
    @app.context_processor
    def utility_processor():
        from utils import format_currency, format_date, format_datetime
        from models import Notification
        
        def get_notifications():
            if current_user.is_authenticated:
                return Notification.query.filter(
                    (Notification.user_id == current_user.id) | (Notification.user_id == None),
                    Notification.is_read == False
                ).order_by(Notification.created_at.desc()).limit(10).all()
            return []
        
        def get_unread_count():
            if current_user.is_authenticated:
                return Notification.query.filter(
                    (Notification.user_id == current_user.id) | (Notification.user_id == None),
                    Notification.is_read == False
                ).count()
            return 0
        
        return dict(
            format_currency=format_currency,
            format_date=format_date,
            format_datetime=format_datetime,
            get_notifications=get_notifications,
            get_unread_count=get_unread_count,
            UserRole=UserRole
        )
    
    # Error handlers
    @app.errorhandler(404)
    def not_found_error(error):
        return render_template('errors/404.html'), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return render_template('errors/500.html'), 500
    
    # Create tables and default admin
    with app.app_context():
        db.create_all()
        
        # Create default admin if not exists
        admin = User.query.filter_by(username='admin').first()
        if not admin:
            admin = User(
                username='admin',
                email='admin@example.com',
                full_name='Administrator',
                role=UserRole.ADMIN
            )
            admin.set_password('admin123')
            db.session.add(admin)
            db.session.commit()
            print('Default admin created: admin / admin123')
    
    return app

app = create_app()

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
