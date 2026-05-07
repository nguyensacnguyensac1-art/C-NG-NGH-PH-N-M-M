import os
from datetime import timedelta

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'your-secret-key-here-change-in-production'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or 'sqlite:///sales_management.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # Upload settings
    UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'uploads')
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB max file size
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
    
    # Session settings
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    
    # Pagination
    ITEMS_PER_PAGE = 20
    
    # Store settings (can be changed in admin)
    STORE_NAME = "Cửa hàng ABC"
    STORE_ADDRESS = "123 Đường ABC, Quận 1, TP.HCM"
    STORE_PHONE = "0123 456 789"
    VAT_RATE = 10  # %
    ALLOW_NEGATIVE_STOCK = False
    LOW_STOCK_THRESHOLD = 10
