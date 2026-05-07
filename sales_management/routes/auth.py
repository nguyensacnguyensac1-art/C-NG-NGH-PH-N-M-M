from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from models import db, User
from utils import log_activity
from datetime import datetime

# Tạo Blueprint cho các route xác thực (đăng nhập, đăng xuất, ...)
# Blueprint giúp tổ chức code thành các module riêng biệt
auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """
    Xử lý đăng nhập cho người dùng
    - GET: Hiển thị form đăng nhập
    - POST: Xử lý dữ liệu đăng nhập từ form
    """
    
    # Nếu người dùng đã đăng nhập rồi thì chuyển thẳng vào dashboard
    # Không cần đăng nhập lại
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))
    
    # Xử lý khi người dùng gửi form đăng nhập (POST request)
    if request.method == 'POST':
        # Lấy dữ liệu từ form gửi lên
        username = request.form.get('username')      # Tên đăng nhập
        password = request.form.get('password')      # Mật khẩu
        remember = request.form.get('remember', False)  # Ghi nhớ đăng nhập? (checkbox)
        
        # Tìm người dùng trong database theo username
        user = User.query.filter_by(username=username).first()
        
        # Kiểm tra: có tồn tại user VÀ mật khẩu đúng không?
        if user and user.check_password(password):
            
            # Kiểm tra tài khoản có bị khóa không
            if not user.is_active:
                flash('Tài khoản đã bị khóa. Vui lòng liên hệ quản trị viên.', 'danger')
                return render_template('auth/login.html')
            
            # Đăng nhập người dùng
            # remember=True sẽ lưu session lâu hơn (dùng cookie)
            login_user(user, remember=remember)
            
            # Cập nhật thời gian đăng nhập lần cuối
            user.last_login = datetime.utcnow()
            db.session.commit()  # Lưu thay đổi vào database
            
            # Ghi log hoạt động (để theo dõi lịch sử)
            log_activity('Đăng nhập hệ thống', 'user', user.id)
            
            # Lấy trang 'next' nếu có (trang muốn truy cập trước khi đăng nhập)
            # Ví dụ: người dùng vào /profile nhưng chưa đăng nhập -> chuyển sang login?next=/profile
            next_page = request.args.get('next')
            
            # Hiển thị thông báo chào mừng
            flash(f'Chào mừng {user.full_name}!', 'success')
            
            # Chuyển hướng: nếu có next thì về next, không thì về dashboard
            return redirect(next_page or url_for('main.dashboard'))
        else:
            # Sai tên đăng nhập hoặc mật khẩu
            flash('Tên đăng nhập hoặc mật khẩu không đúng.', 'danger')
    
    # GET request: hiển thị form đăng nhập
    return render_template('auth/login.html')

@auth_bp.route('/logout')
@login_required  # Yêu cầu phải đăng nhập mới được đăng xuất
def logout():
    """Xử lý đăng xuất người dùng"""
    
    # Ghi log trước khi đăng xuất
    log_activity('Đăng xuất hệ thống', 'user', current_user.id)
    
    # Đăng xuất: xóa session người dùng
    logout_user()
    
    # Thông báo đăng xuất thành công
    flash('Bạn đã đăng xuất thành công.', 'info')
    
    # Chuyển về trang đăng nhập
    return redirect(url_for('auth.login'))

@auth_bp.route('/change-password', methods=['GET', 'POST'])
@login_required  # Bắt buộc phải đăng nhập mới được đổi mật khẩu
def change_password():
    """
    Xử lý đổi mật khẩu cho người dùng đã đăng nhập
    - GET: Hiển thị form đổi mật khẩu
    - POST: Xử lý dữ liệu đổi mật khẩu
    """
    
    # Xử lý khi người dùng gửi form đổi mật khẩu
    if request.method == 'POST':
        # Lấy dữ liệu từ form
        current_password = request.form.get('current_password')  # Mật khẩu hiện tại
        new_password = request.form.get('new_password')          # Mật khẩu mới
        confirm_password = request.form.get('confirm_password')  # Xác nhận mật khẩu mới
        
        # Kiểm tra mật khẩu hiện tại có đúng không
        if not current_user.check_password(current_password):
            flash('Mật khẩu hiện tại không đúng.', 'danger')
            
        # Kiểm tra mật khẩu mới và xác nhận có khớp không
        elif new_password != confirm_password:
            flash('Mật khẩu mới không khớp.', 'danger')
            
        # Kiểm tra độ dài mật khẩu mới (bảo mật: tối thiểu 6 ký tự)
        elif len(new_password) < 6:
            flash('Mật khẩu mới phải có ít nhất 6 ký tự.', 'danger')
            
        else:
            # Tất cả kiểm tra đều OK -> tiến hành đổi mật khẩu
            current_user.set_password(new_password)  # Mã hóa và lưu mật khẩu mới
            db.session.commit()  # Lưu vào database
            
            # Ghi log hoạt động
            log_activity('Đổi mật khẩu', 'user', current_user.id)
            
            # Thông báo thành công
            flash('Đổi mật khẩu thành công!', 'success')
            
            # Chuyển về trang dashboard
            return redirect(url_for('main.dashboard'))
    
    # GET request: hiển thị form đổi mật khẩu
    return render_template('auth/change_password.html')

@auth_bp.route('/profile', methods=['GET', 'POST'])
@login_required  # Yêu cầu đăng nhập mới xem/sửa được thông tin
def profile():
    """
    Xử lý xem và cập nhật thông tin cá nhân
    - GET: Hiển thị form thông tin cá nhân
    - POST: Xử lý cập nhật thông tin
    """
    
    # Xử lý khi người dùng gửi form cập nhật thông tin
    if request.method == 'POST':
        # Cập nhật các trường thông tin từ form gửi lên
        current_user.full_name = request.form.get('full_name')  # Họ tên đầy đủ
        current_user.email = request.form.get('email')          # Email
        current_user.phone = request.form.get('phone')          # Số điện thoại
        
        # Lưu thay đổi vào database
        db.session.commit()
        
        # Ghi log hoạt động
        log_activity('Cập nhật thông tin cá nhân', 'user', current_user.id)
        
        # Thông báo thành công
        flash('Cập nhật thông tin thành công!', 'success')
    
    # Cả GET và POST (sau khi cập nhật) đều hiển thị form profile
    # GET: hiển thị thông tin hiện tại
    # POST: hiển thị lại form với thông tin vừa cập nhật
    return render_template('auth/profile.html')