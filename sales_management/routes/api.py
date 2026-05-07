from flask import Blueprint, jsonify, request
from flask_login import login_required, current_user
from models import db, Product, Customer, Category, Order, CustomerType

# Tạo Blueprint cho các API, prefix mặc định sẽ là /api
api_bp = Blueprint('api', __name__)

@api_bp.route('/products/search')
@login_required  # Yêu cầu người dùng phải đăng nhập
def search_products():
    """Tìm kiếm sản phẩm (cho autocomplete)"""
    # Lấy tham số tìm kiếm 'q' từ URL (ví dụ: /api/products/search?q=điện)
    query = request.args.get('q', '')
    
    # Truy vấn sản phẩm đang hoạt động, tìm theo tên, mã sản phẩm hoặc mã vạch
    products = Product.query.filter(
        Product.is_active == True,  # Chỉ lấy sản phẩm còn kinh doanh
        (Product.name.ilike(f'%{query}%')) |      # Tìm theo tên (không phân biệt hoa thường)
        (Product.code.ilike(f'%{query}%')) |      # Tìm theo mã sản phẩm
        (Product.barcode.ilike(f'%{query}%'))     # Tìm theo mã vạch
    ).limit(20).all()  # Giới hạn 20 kết quả
    
    # Trả về danh sách sản phẩm dưới dạng JSON
    return jsonify([{
        'id': p.id,
        'code': p.code,
        'barcode': p.barcode,
        'name': p.name,
        'sale_price': p.sale_price,           # Giá bán lẻ
        'wholesale_price': p.wholesale_price, # Giá bán buôn
        'vip_price': p.vip_price,             # Giá cho khách VIP
        'stock_quantity': p.stock_quantity,   # Số lượng tồn kho
        'unit': p.unit,                       # Đơn vị tính (cái, hộp, kg...)
        'image': p.image                      # Đường dẫn ảnh sản phẩm
    } for p in products])

@api_bp.route('/products/<int:id>')
@login_required
def get_product(id):
    """Lấy thông tin chi tiết của một sản phẩm theo ID"""
    # Lấy sản phẩm theo ID, nếu không có trả về lỗi 404
    product = Product.query.get_or_404(id)
    
    return jsonify({
        'id': product.id,
        'code': product.code,
        'barcode': product.barcode,
        'name': product.name,
        'sale_price': product.sale_price,
        'wholesale_price': product.wholesale_price,
        'vip_price': product.vip_price,
        'cost_price': product.cost_price,     # Giá nhập vào (dùng cho tính lợi nhuận)
        'stock_quantity': product.stock_quantity,
        'unit': product.unit,
        'image': product.image
    })

@api_bp.route('/products/barcode/<barcode>')
@login_required
def get_product_by_barcode(barcode):
    """Lấy sản phẩm theo mã vạch - dùng cho quét mã vạch khi bán hàng"""
    # Tìm sản phẩm theo mã vạch và còn hoạt động
    product = Product.query.filter_by(barcode=barcode, is_active=True).first()
    
    if not product:
        return jsonify({'error': 'Không tìm thấy sản phẩm'}), 404
    
    return jsonify({
        'id': product.id,
        'code': product.code,
        'barcode': product.barcode,
        'name': product.name,
        'sale_price': product.sale_price,
        'stock_quantity': product.stock_quantity,
        'unit': product.unit
    })

@api_bp.route('/customers/search')
@login_required
def search_customers():
    """Tìm kiếm khách hàng (cho autocomplete khi lập đơn)"""
    query = request.args.get('q', '')
    
    # Tìm khách hàng theo tên, số điện thoại hoặc mã khách hàng
    customers = Customer.query.filter(
        Customer.is_active == True,
        (Customer.name.ilike(f'%{query}%')) |
        (Customer.phone.ilike(f'%{query}%')) |
        (Customer.code.ilike(f'%{query}%'))
    ).limit(20).all()
    
    return jsonify([{
        'id': c.id,
        'code': c.code,                      # Mã khách hàng tự sinh
        'name': c.name,
        'phone': c.phone,
        'customer_type': c.customer_type.value,  # Loại khách (regular/vip/wholesale)
        'type_display': c.get_type_display(),    # Tên hiển thị của loại khách
        'discount_rate': c.get_discount_rate(),  # Tỷ lệ chiết khấu được hưởng
        'points': c.points,                      # Điểm tích lũy
        'debt_amount': c.debt_amount             # Công nợ hiện tại
    } for c in customers])

@api_bp.route('/customers/<int:id>')
@login_required
def get_customer(id):
    """Lấy thông tin chi tiết của một khách hàng"""
    customer = Customer.query.get_or_404(id)
    
    return jsonify({
        'id': customer.id,
        'code': customer.code,
        'name': customer.name,
        'phone': customer.phone,
        'email': customer.email,
        'address': customer.address,
        'customer_type': customer.customer_type.value,
        'type_display': customer.get_type_display(),
        'discount_rate': customer.get_discount_rate(),
        'points': customer.points,
        'total_spent': customer.total_spent,  # Tổng tiền đã mua từ trước đến nay
        'debt_amount': customer.debt_amount
    })

@api_bp.route('/customers/quick-create', methods=['POST'])
@login_required
def quick_create_customer():
    """Tạo khách hàng nhanh từ form lên đơn (không cần nhập đầy đủ thông tin)"""
    try:
        from utils import generate_customer_code
        
        # Lấy dữ liệu từ request JSON
        name = request.json.get('name')
        phone = request.json.get('phone')
        
        # Validate dữ liệu đầu vào
        if not name or not phone:
            return jsonify({'error': 'Vui lòng nhập tên và số điện thoại'}), 400
        
        # Kiểm tra trùng số điện thoại
        existing = Customer.query.filter_by(phone=phone).first()
        if existing:
            return jsonify({'error': 'Số điện thoại đã tồn tại'}), 400
        
        # Tạo khách hàng mới với loại mặc định là REGULAR (khách thường)
        customer = Customer(
            code=generate_customer_code(),  # Tạo mã tự động
            name=name,
            phone=phone,
            customer_type=CustomerType.REGULAR
        )
        
        db.session.add(customer)
        db.session.commit()  # Lưu vào database
        
        return jsonify({
            'id': customer.id,
            'code': customer.code,
            'name': customer.name,
            'phone': customer.phone,
            'customer_type': customer.customer_type.value,
            'type_display': customer.get_type_display(),
            'discount_rate': customer.get_discount_rate()
        })
        
    except Exception as e:
        db.session.rollback()  # Rollback nếu có lỗi
        return jsonify({'error': str(e)}), 500

@api_bp.route('/categories')
@login_required
def get_categories():
    """Lấy danh sách danh mục sản phẩm (dùng cho dropdown/cây danh mục)"""
    categories = Category.query.filter_by(is_active=True).all()
    
    return jsonify([{
        'id': c.id,
        'name': c.name,
        'parent_id': c.parent_id  # ID của danh mục cha (null nếu là danh mục gốc)
    } for c in categories])

@api_bp.route('/dashboard/stats')
@login_required
def dashboard_stats():
    """API lấy thống kê cho dashboard (dùng cho refresh real-time)"""
    from utils import get_date_range
    from sqlalchemy import func
    from models import OrderStatus
    
    # Lấy đầu ngày và cuối ngày hôm nay
    today_start, today_end = get_date_range('today')
    
    # Tính doanh thu hôm nay (chỉ tính đơn đã thanh toán)
    today_revenue = db.session.query(func.sum(Order.total_amount)).filter(
        Order.created_at >= today_start,
        Order.created_at < today_end,
        Order.status == OrderStatus.PAID
    ).scalar() or 0  # Nếu không có thì trả về 0
    
    # Đếm số đơn hàng hôm nay (tất cả các trạng thái)
    today_orders = Order.query.filter(
        Order.created_at >= today_start,
        Order.created_at < today_end
    ).count()
    
    # Đếm số sản phẩm sắp hết hàng (tồn kho <= tồn kho tối thiểu)
    low_stock_count = Product.query.filter(
        Product.stock_quantity <= Product.min_stock,
        Product.is_active == True
    ).count()
    
    # Đếm tổng số khách hàng đang hoạt động
    total_customers = Customer.query.filter_by(is_active=True).count()
    
    return jsonify({
        'today_revenue': today_revenue,
        'today_orders': today_orders,
        'low_stock_count': low_stock_count,
        'total_customers': total_customers
    })

@api_bp.route('/price/<int:product_id>/<customer_type>')
@login_required
def get_price_for_customer_type(product_id, customer_type):
    """Lấy giá sản phẩm theo loại khách hàng (dùng để tính giá khi lập đơn)"""
    product = Product.query.get_or_404(product_id)
    
    # Chuyển đổi string sang Enum CustomerType, nếu sai thì mặc định là REGULAR
    try:
        ctype = CustomerType(customer_type)
    except:
        ctype = CustomerType.REGULAR
    
    # Gọi phương thức lấy giá phù hợp với loại khách hàng
    price = product.get_price_for_customer(ctype)
    
    return jsonify({
        'price': price,
        'customer_type': customer_type
    })