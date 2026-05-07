from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app, jsonify
from flask_login import login_required, current_user
from models import db, Customer, CustomerType, Order, DebtPayment, PaymentMethod
from utils import permission_required, log_activity, generate_customer_code

# Tạo Blueprint cho module quản lý khách hàng
# Các route sẽ có prefix /customers (ví dụ: /customers/, /customers/create)
customers_bp = Blueprint('customers', __name__)

# ==================== QUẢN LÝ DANH SÁCH KHÁCH HÀNG ====================

@customers_bp.route('/')
@login_required  # Bắt buộc phải đăng nhập
def index():
    """
    Hiển thị danh sách khách hàng với các bộ lọc và phân trang
    URL: /customers/?search=...&type=...&debt=...&page=...
    """
    
    # Lấy các tham số từ URL (query string)
    page = request.args.get('page', 1, type=int)           # Trang hiện tại, mặc định = 1
    search = request.args.get('search', '')                # Từ khóa tìm kiếm
    customer_type = request.args.get('type', '')           # Lọc theo loại khách hàng
    has_debt = request.args.get('debt', '')                # Lọc khách hàng có công nợ
    
    # Khởi tạo query lấy tất cả khách hàng
    query = Customer.query
    
    # Lọc theo từ khóa tìm kiếm (tên, số điện thoại, mã khách hàng)
    if search:
        query = query.filter(
            (Customer.name.ilike(f'%{search}%')) |      # Tìm theo tên (không phân biệt hoa thường)
            (Customer.phone.ilike(f'%{search}%')) |     # Tìm theo số điện thoại
            (Customer.code.ilike(f'%{search}%'))       # Tìm theo mã khách hàng
        )
    
    # Lọc theo loại khách hàng (regular/vip/wholesale)
    if customer_type:
        query = query.filter_by(customer_type=CustomerType(customer_type))
    
    # Lọc khách hàng có công nợ (debt_amount > 0)
    if has_debt == 'yes':
        query = query.filter(Customer.debt_amount > 0)
    
    # Phân trang: sắp xếp theo ngày tạo mới nhất, mỗi trang 20 khách hàng
    customers = query.order_by(Customer.created_at.desc()).paginate(
        page=page, per_page=current_app.config.get('ITEMS_PER_PAGE', 20)
    )
    
    # Render template và truyền dữ liệu ra view
    return render_template('customers/index.html', 
        customers=customers,           # Danh sách khách hàng đã phân trang
        search=search,                 # Giữ giá trị tìm kiếm để hiển thị lại trên form
        selected_type=customer_type,   # Loại khách hàng đang chọn
        has_debt=has_debt,             # Trạng thái lọc công nợ
        CustomerType=CustomerType      # Truyền enum CustomerType để dùng trong template
    )

# ==================== THÊM MỚI KHÁCH HÀNG ====================

@customers_bp.route('/create', methods=['GET', 'POST'])
@login_required
@permission_required('customers')  # Kiểm tra quyền: yêu cầu quyền quản lý khách hàng
def create():
    """
    Xử lý thêm khách hàng mới
    - GET: Hiển thị form thêm khách hàng
    - POST: Xử lý dữ liệu từ form và lưu vào database
    """
    
    if request.method == 'POST':
        try:
            # Lấy số điện thoại từ form
            phone = request.form.get('phone')
            
            # Kiểm tra trùng số điện thoại (tránh trùng lặp)
            if phone:
                existing = Customer.query.filter_by(phone=phone).first()
                if existing:
                    flash('Số điện thoại đã tồn tại!', 'danger')
                    return render_template('customers/create.html', CustomerType=CustomerType)
            
            # Tạo đối tượng khách hàng mới từ dữ liệu form
            customer = Customer(
                code=request.form.get('code') or generate_customer_code(),  # Nếu không nhập mã thì tự sinh
                name=request.form.get('name'),                               # Tên khách hàng
                phone=phone,                                                 # Số điện thoại
                email=request.form.get('email'),                            # Email
                address=request.form.get('address'),                        # Địa chỉ
                customer_type=CustomerType(request.form.get('customer_type', 'regular')),  # Loại khách (mặc định: thường)
                note=request.form.get('note')                               # Ghi chú
            )
            
            # Thêm vào session database
            db.session.add(customer)
            db.session.commit()  # Lưu vào database
            
            # Ghi log hoạt động
            log_activity('Thêm khách hàng mới', 'customer', customer.id, f'Mã: {customer.code}')
            
            flash('Thêm khách hàng thành công!', 'success')
            return redirect(url_for('customers.index'))  # Về trang danh sách
            
        except Exception as e:
            db.session.rollback()  # Nếu có lỗi thì rollback (không lưu)
            flash(f'Lỗi: {str(e)}', 'danger')
    
    # GET request: hiển thị form thêm mới
    return render_template('customers/create.html', CustomerType=CustomerType)

# ==================== CHỈNH SỬA KHÁCH HÀNG ====================

@customers_bp.route('/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@permission_required('customers')
def edit(id):
    """
    Xử lý chỉnh sửa thông tin khách hàng
    - GET: Hiển thị form với thông tin hiện tại
    - POST: Cập nhật dữ liệu
    """
    
    # Lấy khách hàng theo ID, nếu không có trả về lỗi 404
    customer = Customer.query.get_or_404(id)
    
    if request.method == 'POST':
        try:
            # Lấy số điện thoại mới
            phone = request.form.get('phone')
            
            # Kiểm tra trùng số điện thoại (nhưng bỏ qua chính khách hàng đang sửa)
            if phone:
                existing = Customer.query.filter(
                    Customer.phone == phone,
                    Customer.id != id  # Loại trừ chính bản ghi hiện tại
                ).first()
                if existing:
                    flash('Số điện thoại đã tồn tại!', 'danger')
                    return render_template('customers/edit.html', customer=customer, CustomerType=CustomerType)
            
            # Cập nhật các trường thông tin
            customer.code = request.form.get('code')
            customer.name = request.form.get('name')
            customer.phone = phone
            customer.email = request.form.get('email')
            customer.address = request.form.get('address')
            customer.customer_type = CustomerType(request.form.get('customer_type', 'regular'))
            customer.note = request.form.get('note')
            
            # Xử lý checkbox is_active (trạng thái hoạt động)
            # 'on' nếu được check, ngược lại là False
            customer.is_active = request.form.get('is_active') == 'on'
            
            db.session.commit()  # Lưu thay đổi
            
            log_activity('Cập nhật khách hàng', 'customer', customer.id)
            flash('Cập nhật khách hàng thành công!', 'success')
            return redirect(url_for('customers.index'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Lỗi: {str(e)}', 'danger')
    
    # GET request: hiển thị form với dữ liệu hiện tại
    return render_template('customers/edit.html', customer=customer, CustomerType=CustomerType)

# ==================== XÓA KHÁCH HÀNG ====================

@customers_bp.route('/delete/<int:id>', methods=['POST'])  # Chỉ nhận POST (bảo mật hơn)
@login_required
@permission_required('customers')
def delete(id):
    """
    Xóa khách hàng (chỉ xóa được nếu chưa có đơn hàng nào)
    """
    
    customer = Customer.query.get_or_404(id)
    
    # Kiểm tra xem khách hàng đã có đơn hàng chưa
    if customer.orders.count() > 0:
        flash('Không thể xóa khách hàng đã có đơn hàng. Hãy ẩn thay vì xóa.', 'warning')
        return redirect(url_for('customers.index'))
    
    try:
        # Ghi log trước khi xóa
        log_activity('Xóa khách hàng', 'customer', customer.id, f'Mã: {customer.code}')
        
        # Xóa khách hàng khỏi database
        db.session.delete(customer)
        db.session.commit()
        
        flash('Xóa khách hàng thành công!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Lỗi: {str(e)}', 'danger')
    
    return redirect(url_for('customers.index'))

# ==================== XEM CHI TIẾT KHÁCH HÀNG ====================

@customers_bp.route('/view/<int:id>')
@login_required
def view(id):
    """
    Hiển thị chi tiết khách hàng: thông tin cá nhân, lịch sử đơn hàng, lịch sử thanh toán
    """
    
    # Lấy khách hàng
    customer = Customer.query.get_or_404(id)
    
    # Lấy 10 đơn hàng gần nhất của khách hàng (sắp xếp mới nhất lên đầu)
    orders = customer.orders.order_by(Order.created_at.desc()).limit(10).all()
    
    # Lấy 10 lần thanh toán công nợ gần nhất
    debt_payments = customer.debt_payments.order_by(DebtPayment.created_at.desc()).limit(10).all()
    
    return render_template('customers/view.html', 
        customer=customer,      # Thông tin khách hàng
        orders=orders,          # Danh sách đơn hàng
        debt_payments=debt_payments  # Danh sách thanh toán công nợ
    )

# ==================== QUẢN LÝ CÔNG NỢ ====================

@customers_bp.route('/debts')
@login_required
@permission_required('customers')
def debts():
    """
    Hiển thị danh sách khách hàng đang có công nợ
    URL: /customers/debts
    """
    
    page = request.args.get('page', 1, type=int)
    
    # Lấy danh sách khách hàng có công nợ > 0, sắp xếp theo số nợ giảm dần (nợ nhiều lên đầu)
    customers = Customer.query.filter(
        Customer.debt_amount > 0
    ).order_by(Customer.debt_amount.desc()).paginate(
        page=page, per_page=current_app.config.get('ITEMS_PER_PAGE', 20)
    )
    
    # Tính tổng công nợ của tất cả khách hàng
    total_debt = db.session.query(db.func.sum(Customer.debt_amount)).filter(
        Customer.debt_amount > 0
    ).scalar() or 0  # Nếu không có thì trả về 0
    
    return render_template('customers/debts.html', 
        customers=customers,  # Danh sách khách hàng nợ
        total_debt=total_debt  # Tổng nợ
    )

@customers_bp.route('/pay-debt/<int:id>', methods=['POST'])
@login_required
@permission_required('customers')
def pay_debt(id):
    """
    Xử lý thanh toán công nợ từ khách hàng
    URL: /customers/pay-debt/<id>
    """
    
    customer = Customer.query.get_or_404(id)
    
    try:
        # Lấy dữ liệu từ form
        amount = float(request.form.get('amount', 0))                    # Số tiền thanh toán
        payment_method = PaymentMethod(request.form.get('payment_method', 'cash'))  # Phương thức thanh toán
        note = request.form.get('note', '')                              # Ghi chú
        
        # Kiểm tra số tiền hợp lệ
        if amount <= 0:
            flash('Số tiền thanh toán phải lớn hơn 0!', 'danger')
            return redirect(url_for('customers.view', id=id))
        
        # Kiểm tra không thanh toán quá số nợ
        if amount > customer.debt_amount:
            flash('Số tiền thanh toán không được lớn hơn công nợ!', 'danger')
            return redirect(url_for('customers.view', id=id))
        
        # Tạo bản ghi thanh toán công nợ
        payment = DebtPayment(
            customer_id=customer.id,
            amount=amount,
            payment_method=payment_method,
            note=note,
            user_id=current_user.id  # Người thực hiện thanh toán
        )
        db.session.add(payment)
        
        # Cập nhật công nợ của khách hàng (giảm đi số tiền đã thanh toán)
        customer.debt_amount -= amount
        
        # Tạo giao dịch thu tiền (cho sổ quỹ / báo cáo tài chính)
        from models import Transaction, TransactionType
        from utils import generate_transaction_code
        
        transaction = Transaction(
            code=generate_transaction_code(True),  # Tạo mã giao dịch tự động
            transaction_type=TransactionType.INCOME,  # Loại: thu tiền
            category='Thanh toán công nợ',
            amount=amount,
            description=f'Thu công nợ từ khách hàng {customer.name} ({customer.code})',
            user_id=current_user.id
        )
        db.session.add(transaction)
        
        # Lưu tất cả vào database
        db.session.commit()
        
        # Ghi log
        log_activity('Thu công nợ', 'customer', customer.id, f'Số tiền: {amount:,.0f}đ')
        flash(f'Đã thu công nợ {amount:,.0f}đ từ {customer.name}!', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Lỗi: {str(e)}', 'danger')
    
    return redirect(url_for('customers.view', id=id))

# ==================== QUẢN LÝ ĐIỂM TÍCH LŨY ====================

@customers_bp.route('/add-points/<int:id>', methods=['POST'])
@login_required
@permission_required('customers')
def add_points(id):
    """
    Cộng hoặc trừ điểm tích lũy cho khách hàng
    (Dùng cho chương trình khách hàng thân thiết)
    """
    
    customer = Customer.query.get_or_404(id)
    
    try:
        # Lấy số điểm từ form (có thể âm để trừ điểm)
        points = int(request.form.get('points', 0))
        
        if points == 0:
            flash('Số điểm phải khác 0!', 'danger')
            return redirect(url_for('customers.view', id=id))
        
        # Cập nhật điểm (cộng nếu dương, trừ nếu âm)
        customer.points += points
        db.session.commit()
        
        # Xác định hành động để hiển thị và ghi log
        action = 'Cộng' if points > 0 else 'Trừ'
        log_activity(f'{action} điểm khách hàng', 'customer', customer.id, f'Điểm: {points}')
        flash(f'Đã {action.lower()} {abs(points)} điểm cho {customer.name}!', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Lỗi: {str(e)}', 'danger')
    
    return redirect(url_for('customers.view', id=id))