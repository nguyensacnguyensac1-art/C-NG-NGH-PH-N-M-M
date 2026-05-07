from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app, send_file
from flask_login import login_required, current_user
from models import db, User, UserRole, StoreSetting, ActivityLog
from utils import role_required, log_activity, set_setting, get_setting
from datetime import datetime
import os
import json
from io import BytesIO

settings_bp = Blueprint('settings', __name__)

@settings_bp.route('/')
@login_required
@role_required(UserRole.ADMIN)
def index():
    """Trang cấu hình hệ thống"""
    # Lấy các cài đặt hiện tại
    settings = {
        'store_name': get_setting('store_name', 'Cửa hàng ABC'),
        'store_address': get_setting('store_address', ''),
        'store_phone': get_setting('store_phone', ''),
        'store_email': get_setting('store_email', ''),
        'vat_rate': get_setting('vat_rate', '0'),
        'allow_negative_stock': get_setting('allow_negative_stock', 'false'),
        'low_stock_threshold': get_setting('low_stock_threshold', '10'),
        'points_per_amount': get_setting('points_per_amount', '10000'),
    }
    
    return render_template('settings/index.html', settings=settings)

@settings_bp.route('/update', methods=['POST'])
@login_required
@role_required(UserRole.ADMIN)
def update():
    """Cập nhật cài đặt"""
    try:
        set_setting('store_name', request.form.get('store_name', ''))
        set_setting('store_address', request.form.get('store_address', ''))
        set_setting('store_phone', request.form.get('store_phone', ''))
        set_setting('store_email', request.form.get('store_email', ''))
        set_setting('vat_rate', request.form.get('vat_rate', '0'))
        set_setting('allow_negative_stock', 'true' if request.form.get('allow_negative_stock') else 'false')
        set_setting('low_stock_threshold', request.form.get('low_stock_threshold', '10'))
        set_setting('points_per_amount', request.form.get('points_per_amount', '10000'))
        
        log_activity('Cập nhật cài đặt hệ thống', 'settings')
        flash('Cập nhật cài đặt thành công!', 'success')
    except Exception as e:
        flash(f'Lỗi: {str(e)}', 'danger')
    
    return redirect(url_for('settings.index'))

# ==================== USER MANAGEMENT ====================
@settings_bp.route('/users')
@login_required
@role_required(UserRole.ADMIN)
def users():
    """Danh sách người dùng"""
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '')
    role = request.args.get('role', '')
    
    query = User.query
    
    if search:
        query = query.filter(
            (User.username.ilike(f'%{search}%')) |
            (User.full_name.ilike(f'%{search}%')) |
            (User.email.ilike(f'%{search}%'))
        )
    
    if role:
        query = query.filter_by(role=UserRole(role))
    
    users = query.order_by(User.created_at.desc()).paginate(
        page=page, per_page=current_app.config.get('ITEMS_PER_PAGE', 20)
    )
    
    return render_template('settings/users.html',
        users=users,
        search=search,
        selected_role=role,
        UserRole=UserRole
    )

@settings_bp.route('/users/create', methods=['GET', 'POST'])
@login_required
@role_required(UserRole.ADMIN)
def create_user():
    """Tạo người dùng mới"""
    if request.method == 'POST':
        try:
            username = request.form.get('username')
            email = request.form.get('email')
            
            # Check duplicate
            if User.query.filter_by(username=username).first():
                flash('Tên đăng nhập đã tồn tại!', 'danger')
                return render_template('settings/user_form.html', UserRole=UserRole)
            
            if User.query.filter_by(email=email).first():
                flash('Email đã tồn tại!', 'danger')
                return render_template('settings/user_form.html', UserRole=UserRole)
            
            user = User(
                username=username,
                email=email,
                full_name=request.form.get('full_name'),
                phone=request.form.get('phone'),
                role=UserRole(request.form.get('role', 'sales')),
                is_active=request.form.get('is_active') == 'on'
            )
            user.set_password(request.form.get('password'))
            
            db.session.add(user)
            db.session.commit()
            
            log_activity('Tạo người dùng mới', 'user', user.id, f'Username: {user.username}')
            flash('Tạo người dùng thành công!', 'success')
            return redirect(url_for('settings.users'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Lỗi: {str(e)}', 'danger')
    
    return render_template('settings/user_form.html', UserRole=UserRole)

@settings_bp.route('/users/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@role_required(UserRole.ADMIN)
def edit_user(id):
    """Sửa người dùng"""
    user = User.query.get_or_404(id)
    
    if request.method == 'POST':
        try:
            # Check duplicate
            if User.query.filter(User.username == request.form.get('username'), User.id != id).first():
                flash('Tên đăng nhập đã tồn tại!', 'danger')
                return render_template('settings/user_form.html', user=user, UserRole=UserRole)
            
            if User.query.filter(User.email == request.form.get('email'), User.id != id).first():
                flash('Email đã tồn tại!', 'danger')
                return render_template('settings/user_form.html', user=user, UserRole=UserRole)
            
            user.username = request.form.get('username')
            user.email = request.form.get('email')
            user.full_name = request.form.get('full_name')
            user.phone = request.form.get('phone')
            user.role = UserRole(request.form.get('role', 'sales'))
            user.is_active = request.form.get('is_active') == 'on'
            
            # Update password if provided
            new_password = request.form.get('password')
            if new_password:
                user.set_password(new_password)
            
            db.session.commit()
            
            log_activity('Cập nhật người dùng', 'user', user.id)
            flash('Cập nhật người dùng thành công!', 'success')
            return redirect(url_for('settings.users'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Lỗi: {str(e)}', 'danger')
    
    return render_template('settings/user_form.html', user=user, UserRole=UserRole)

@settings_bp.route('/users/toggle/<int:id>')
@login_required
@role_required(UserRole.ADMIN)
def toggle_user(id):
    """Khóa/mở khóa người dùng"""
    user = User.query.get_or_404(id)
    
    if user.id == current_user.id:
        flash('Không thể khóa chính mình!', 'warning')
        return redirect(url_for('settings.users'))
    
    user.is_active = not user.is_active
    db.session.commit()
    
    status = 'mở khóa' if user.is_active else 'khóa'
    log_activity(f'{status.capitalize()} người dùng', 'user', user.id)
    flash(f'Đã {status} tài khoản {user.username}!', 'success')
    
    return redirect(url_for('settings.users'))

@settings_bp.route('/users/delete/<int:id>', methods=['POST'])
@login_required
@role_required(UserRole.ADMIN)
def delete_user(id):
    """Xóa người dùng"""
    user = User.query.get_or_404(id)
    
    if user.id == current_user.id:
        flash('Không thể xóa chính mình!', 'warning')
        return redirect(url_for('settings.users'))
    
    if user.orders.count() > 0:
        flash('Không thể xóa người dùng đã tạo đơn hàng. Hãy khóa thay vì xóa.', 'warning')
        return redirect(url_for('settings.users'))
    
    try:
        log_activity('Xóa người dùng', 'user', user.id, f'Username: {user.username}')
        db.session.delete(user)
        db.session.commit()
        flash('Xóa người dùng thành công!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Lỗi: {str(e)}', 'danger')
    
    return redirect(url_for('settings.users'))

# ==================== ACTIVITY LOGS ====================
@settings_bp.route('/logs')
@login_required
@role_required(UserRole.ADMIN)
def logs():
    """Lịch sử hoạt động"""
    page = request.args.get('page', 1, type=int)
    user_id = request.args.get('user_id', type=int)
    action = request.args.get('action', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    
    query = ActivityLog.query
    
    if user_id:
        query = query.filter_by(user_id=user_id)
    
    if action:
        query = query.filter(ActivityLog.action.ilike(f'%{action}%'))
    
    if date_from:
        query = query.filter(ActivityLog.created_at >= datetime.strptime(date_from, '%Y-%m-%d'))
    
    if date_to:
        query = query.filter(ActivityLog.created_at <= datetime.strptime(date_to + ' 23:59:59', '%Y-%m-%d %H:%M:%S'))
    
    logs = query.order_by(ActivityLog.created_at.desc()).paginate(
        page=page, per_page=current_app.config.get('ITEMS_PER_PAGE', 20)
    )
    
    users = User.query.all()
    
    return render_template('settings/logs.html',
        logs=logs,
        users=users,
        selected_user=user_id,
        action=action,
        date_from=date_from,
        date_to=date_to
    )

# ==================== BACKUP ====================
@settings_bp.route('/backup')
@login_required
@role_required(UserRole.ADMIN)
def backup():
    """Sao lưu dữ liệu"""
    from models import Product, Category, Customer, Order, OrderItem, Transaction, StockMovement
    
    data = {
        'exported_at': datetime.now().isoformat(),
        'categories': [{'id': c.id, 'name': c.name, 'description': c.description} for c in Category.query.all()],
        'products': [{
            'id': p.id, 'code': p.code, 'name': p.name, 'description': p.description,
            'category_id': p.category_id, 'unit': p.unit, 'cost_price': p.cost_price,
            'sale_price': p.sale_price, 'stock_quantity': p.stock_quantity,
            'min_stock': p.min_stock, 'is_active': p.is_active
        } for p in Product.query.all()],
        'customers': [{
            'id': c.id, 'code': c.code, 'name': c.name, 'phone': c.phone,
            'email': c.email, 'address': c.address, 'customer_type': c.customer_type.value,
            'points': c.points, 'total_spent': c.total_spent, 'debt_amount': c.debt_amount
        } for c in Customer.query.all()],
        # ... add more as needed
    }
    
    buffer = BytesIO()
    buffer.write(json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8'))
    buffer.seek(0)
    
    filename = f'backup_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
    
    log_activity('Sao lưu dữ liệu', 'system')
    
    return send_file(
        buffer,
        as_attachment=True,
        download_name=filename,
        mimetype='application/json'
    )
