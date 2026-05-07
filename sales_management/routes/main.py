from flask import Blueprint, render_template, jsonify
from flask_login import login_required, current_user
from models import db, Order, Product, Customer, Transaction, OrderStatus, TransactionType, Notification
from sqlalchemy import func, and_
from datetime import datetime, timedelta
from utils import get_date_range

# Tạo Blueprint cho các route chính (trang chủ, dashboard, thông báo)
# Các route sẽ có prefix / (gốc) hoặc /main (tùy theo đăng ký)
main_bp = Blueprint('main', __name__)

# ==================== TRANG CHỦ ====================

@main_bp.route('/')
def index():
    """
    Trang chủ của ứng dụng
    Thường là trang giới thiệu hoặc landing page
    Không yêu cầu đăng nhập
    """
    return render_template('main/index.html')

# ==================== DASHBOARD (BẢNG ĐIỀU KHIỂN) ====================

@main_bp.route('/dashboard')
@login_required  # Bắt buộc phải đăng nhập để xem dashboard
def dashboard():
    """
    Bảng điều khiển chính hiển thị các chỉ số KPI quan trọng:
    - Thống kê hôm nay
    - Biểu đồ 7 ngày
    - Đơn hàng gần đây
    - Sản phẩm bán chạy
    - Cảnh báo tồn kho
    """
    
    # === 1. THỐNG KÊ HÔM NAY ===
    # Lấy đầu ngày và cuối ngày hôm nay (00:00:00 đến 23:59:59)
    today_start, today_end = get_date_range('today')
    
    # Doanh thu hôm nay (chỉ tính đơn đã thanh toán - PAID)
    today_revenue = db.session.query(func.sum(Order.total_amount)).filter(
        Order.created_at >= today_start,
        Order.created_at < today_end,
        Order.status == OrderStatus.PAID  # Chỉ tính đơn đã thu tiền
    ).scalar() or 0  # Nếu không có đơn nào thì trả về 0
    
    # Số lượng đơn hàng hôm nay (tất cả trạng thái, bao gồm cả đơn tạm, đã thanh toán)
    today_orders = Order.query.filter(
        Order.created_at >= today_start,
        Order.created_at < today_end
    ).count()
    
    # Số lượng sản phẩm sắp hết hàng (tồn kho <= tồn kho tối thiểu)
    low_stock_count = Product.query.filter(
        Product.stock_quantity <= Product.min_stock,
        Product.is_active == True  # Chỉ tính sản phẩm đang kinh doanh
    ).count()
    
    # Tổng số khách hàng đang hoạt động
    total_customers = Customer.query.filter_by(is_active=True).count()
    
    # === 2. DỮ LIỆU BIỂU ĐỒ 7 NGÀY GẦN NHẤT ===
    # Tạo mảng dữ liệu cho 7 ngày (từ 6 ngày trước đến hôm nay)
    chart_data = []
    for i in range(6, -1, -1):  # Chạy từ 6 ngày trước đến 0 (hôm nay)
        # Tính ngày trong vòng lặp
        date = datetime.now() - timedelta(days=i)
        start = date.replace(hour=0, minute=0, second=0, microsecond=0)  # Đầu ngày
        end = start + timedelta(days=1)  # Đầu ngày hôm sau (để so sánh < end)
        
        # Doanh thu của ngày đó
        revenue = db.session.query(func.sum(Order.total_amount)).filter(
            Order.created_at >= start,
            Order.created_at < end,
            Order.status == OrderStatus.PAID
        ).scalar() or 0
        
        # Số đơn hàng của ngày đó
        orders_count = Order.query.filter(
            Order.created_at >= start,
            Order.created_at < end
        ).count()
        
        # Thêm vào mảng dữ liệu
        chart_data.append({
            'date': date.strftime('%d/%m'),  # Định dạng ngày: DD/MM
            'revenue': revenue,
            'orders': orders_count
        })
    
    # === 3. ĐƠN HÀNG GẦN ĐÂY NHẤT ===
    # Lấy 5 đơn hàng mới nhất (sắp xếp giảm dần theo thời gian)
    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(5).all()
    
    # === 4. TOP SẢN PHẨM BÁN CHẠY TRONG 30 NGÀY ===
    from models import OrderItem
    
    top_products = db.session.query(
        Product.name,  # Tên sản phẩm
        func.sum(OrderItem.quantity).label('total_sold')  # Tổng số lượng đã bán
    ).join(OrderItem).join(Order).filter(
        Order.status == OrderStatus.PAID,  # Chỉ tính đơn đã thanh toán
        Order.created_at >= datetime.now() - timedelta(days=30)  # Trong 30 ngày gần đây
    ).group_by(Product.id).order_by(
        func.sum(OrderItem.quantity).desc()  # Sắp xếp theo số lượng bán giảm dần
    ).limit(5).all()  # Lấy top 5
    
    # === 5. SẢN PHẨM TỒN KHO THẤP ===
    # Lấy 5 sản phẩm có tồn kho thấp nhất (để hiển thị cảnh báo)
    low_stock_products = Product.query.filter(
        Product.stock_quantity <= Product.min_stock,
        Product.is_active == True
    ).order_by(Product.stock_quantity.asc()).limit(5).all()
    
    # === RENDER TEMPLATE VỚI TẤT CẢ DỮ LIỆU ===
    return render_template('main/dashboard.html',
        # Thống kê các chỉ số chính
        today_revenue=today_revenue,      # Doanh thu hôm nay
        today_orders=today_orders,        # Số đơn hôm nay
        low_stock_count=low_stock_count,  # Số SP sắp hết hàng
        total_customers=total_customers,  # Tổng KH
        
        # Dữ liệu biểu đồ
        chart_data=chart_data,            # Data cho biểu đồ 7 ngày
        
        # Danh sách gần đây
        recent_orders=recent_orders,      # 5 đơn hàng mới nhất
        top_products=top_products,        # Top 5 SP bán chạy
        low_stock_products=low_stock_products  # 5 SP tồn kho thấp nhất
    )

# ==================== QUẢN LÝ THÔNG BÁO ====================

@main_bp.route('/notifications/mark-read/<int:id>')
@login_required
def mark_notification_read(id):
    """
    Đánh dấu một thông báo là đã đọc
    API trả về JSON để sử dụng với AJAX
    """
    # Tìm thông báo theo ID, nếu không có trả về 404
    notification = Notification.query.get_or_404(id)
    
    # Đánh dấu đã đọc
    notification.is_read = True
    db.session.commit()
    
    # Trả về JSON success
    return jsonify({'success': True})

@main_bp.route('/notifications/mark-all-read')
@login_required
def mark_all_notifications_read():
    """
    Đánh dấu tất cả thông báo của người dùng hiện tại là đã đọc
    API trả về JSON để sử dụng với AJAX
    """
    
    # Cập nhật tất cả thông báo chưa đọc của user hiện tại
    # Hoặc thông báo toàn hệ thống (user_id == None)
    Notification.query.filter(
        (Notification.user_id == current_user.id) | (Notification.user_id == None),  # Thông báo của user hoặc toàn hệ thống
        Notification.is_read == False  # Chưa đọc
    ).update({'is_read': True})  # Set thành đã đọc
    
    db.session.commit()
    
    return jsonify({'success': True})