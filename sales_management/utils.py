from functools import wraps
from flask import redirect, url_for, flash, request
from flask_login import current_user
from datetime import datetime
import os
import uuid
from models import db, ActivityLog, Notification, Product, StoreSetting

# ==================== DECORATORS ====================
def role_required(*roles):
    """Decorator để kiểm tra quyền truy cập theo role"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                flash('Vui lòng đăng nhập để truy cập.', 'warning')
                return redirect(url_for('auth.login'))
            if current_user.role.value not in [r.value if hasattr(r, 'value') else r for r in roles]:
                flash('Bạn không có quyền truy cập chức năng này.', 'danger')
                return redirect(url_for('main.dashboard'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

def permission_required(permission):
    """Decorator để kiểm tra quyền cụ thể"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                flash('Vui lòng đăng nhập để truy cập.', 'warning')
                return redirect(url_for('auth.login'))
            if not current_user.has_permission(permission):
                flash('Bạn không có quyền truy cập chức năng này.', 'danger')
                return redirect(url_for('main.dashboard'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# ==================== CODE GENERATORS ====================
def generate_code(prefix, model):
    """Tạo mã tự động với prefix và số thứ tự"""
    today = datetime.now().strftime('%Y%m%d')
    last_item = model.query.filter(
        model.code.like(f'{prefix}{today}%') if hasattr(model, 'code') else 
        model.order_code.like(f'{prefix}{today}%')
    ).order_by(model.id.desc()).first()
    
    if last_item:
        code_field = last_item.code if hasattr(last_item, 'code') else last_item.order_code
        last_num = int(code_field[-4:])
        new_num = last_num + 1
    else:
        new_num = 1
    
    return f'{prefix}{today}{new_num:04d}'

def generate_product_code():
    """Tạo mã sản phẩm"""
    from models import Product
    return generate_code('SP', Product)

def generate_order_code():
    """Tạo mã đơn hàng"""
    from models import Order
    return generate_code('DH', Order)

def generate_customer_code():
    """Tạo mã khách hàng"""
    from models import Customer
    return generate_code('KH', Customer)

def generate_transaction_code(is_income=True):
    """Tạo mã phiếu thu/chi"""
    from models import Transaction
    prefix = 'PT' if is_income else 'PC'
    return generate_code(prefix, Transaction)

def generate_stock_code(is_import=True):
    """Tạo mã phiếu nhập/xuất kho"""
    prefix = 'NK' if is_import else 'XK'
    today = datetime.now().strftime('%Y%m%d')
    return f'{prefix}{today}{uuid.uuid4().hex[:6].upper()}'

# ==================== FILE HANDLING ====================
def allowed_file(filename, allowed_extensions):
    """Kiểm tra file extension"""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in allowed_extensions

def save_uploaded_file(file, upload_folder, allowed_extensions):
    """Lưu file upload và trả về tên file"""
    if file and allowed_file(file.filename, allowed_extensions):
        # Tạo tên file unique
        ext = file.filename.rsplit('.', 1)[1].lower()
        filename = f"{uuid.uuid4().hex}.{ext}"
        
        # Tạo thư mục nếu chưa tồn tại
        os.makedirs(upload_folder, exist_ok=True)
        
        filepath = os.path.join(upload_folder, filename)
        file.save(filepath)
        return filename
    return None

# ==================== LOGGING ====================
def log_activity(action, entity_type=None, entity_id=None, details=None):
    """Ghi log hoạt động"""
    log = ActivityLog(
        user_id=current_user.id if current_user.is_authenticated else None,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details,
        ip_address=request.remote_addr if request else None
    )
    db.session.add(log)
    db.session.commit()

# ==================== NOTIFICATIONS ====================
def create_notification(title, message, notification_type='system', user_id=None):
    """Tạo thông báo"""
    notification = Notification(
        title=title,
        message=message,
        notification_type=notification_type,
        user_id=user_id
    )
    db.session.add(notification)
    db.session.commit()
    return notification

def check_low_stock():
    """Kiểm tra và tạo thông báo cho sản phẩm tồn kho thấp"""
    low_stock_products = Product.query.filter(
        Product.stock_quantity <= Product.min_stock,
        Product.is_active == True
    ).all()
    
    for product in low_stock_products:
        # Kiểm tra xem đã có thông báo chưa đọc cho sản phẩm này chưa
        existing = Notification.query.filter_by(
            notification_type='low_stock',
            is_read=False
        ).filter(Notification.message.contains(product.code)).first()
        
        if not existing:
            create_notification(
                title='⚠️ Cảnh báo tồn kho thấp',
                message=f'Sản phẩm {product.name} ({product.code}) chỉ còn {product.stock_quantity} {product.unit}',
                notification_type='low_stock'
            )

# ==================== SETTINGS ====================
def get_setting(key, default=None):
    """Lấy giá trị cài đặt"""
    setting = StoreSetting.query.filter_by(key=key).first()
    return setting.value if setting else default

def set_setting(key, value, description=None):
    """Cập nhật cài đặt"""
    setting = StoreSetting.query.filter_by(key=key).first()
    if setting:
        setting.value = value
        if description:
            setting.description = description
    else:
        setting = StoreSetting(key=key, value=value, description=description)
        db.session.add(setting)
    db.session.commit()

# ==================== FORMATTERS ====================
def format_currency(amount):
    """Format số tiền theo định dạng VN"""
    if amount is None:
        return '0 đ'
    return f"{amount:,.0f} đ".replace(',', '.')

def format_date(date, format_str='%d/%m/%Y'):
    """Format ngày tháng"""
    if date is None:
        return ''
    return date.strftime(format_str)

def format_datetime(dt, format_str='%d/%m/%Y %H:%M'):
    """Format ngày giờ"""
    if dt is None:
        return ''
    return dt.strftime(format_str)

# ==================== STATISTICS HELPERS ====================
def get_date_range(period='today'):
    """Lấy khoảng thời gian cho báo cáo"""
    from datetime import timedelta
    
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    
    if period == 'today':
        start_date = today
        end_date = today + timedelta(days=1)
    elif period == 'yesterday':
        start_date = today - timedelta(days=1)
        end_date = today
    elif period == 'this_week':
        start_date = today - timedelta(days=today.weekday())
        end_date = start_date + timedelta(days=7)
    elif period == 'this_month':
        start_date = today.replace(day=1)
        if today.month == 12:
            end_date = today.replace(year=today.year + 1, month=1, day=1)
        else:
            end_date = today.replace(month=today.month + 1, day=1)
    elif period == 'this_year':
        start_date = today.replace(month=1, day=1)
        end_date = today.replace(year=today.year + 1, month=1, day=1)
    else:
        start_date = today
        end_date = today + timedelta(days=1)
    
    return start_date, end_date
