from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app
from flask_login import login_required, current_user
from models import db, Product, StockMovement, StockMovementType
from utils import permission_required, log_activity, generate_stock_code, check_low_stock
from datetime import datetime

# Tạo Blueprint cho module quản lý kho (inventory)
# Các route sẽ có prefix /inventory (ví dụ: /inventory/, /inventory/import)
inventory_bp = Blueprint('inventory', __name__)

# ==================== DANH SÁCH & THỐNG KÊ TỒN KHO ====================

@inventory_bp.route('/')
@login_required
@permission_required('inventory')  # Yêu cầu có quyền quản lý kho
def index():
    """Hiển thị danh sách tồn kho với các bộ lọc và thống kê"""
    
    # Lấy các tham số từ URL
    page = request.args.get('page', 1, type=int)          # Trang hiện tại
    search = request.args.get('search', '')               # Từ khóa tìm kiếm
    stock_status = request.args.get('status', '')         # Trạng thái tồn kho (low/out/in)
    
    # Chỉ lấy sản phẩm đang hoạt động (kinh doanh)
    query = Product.query.filter_by(is_active=True)
    
    # Lọc theo từ khóa tìm kiếm (tên hoặc mã sản phẩm)
    if search:
        query = query.filter(
            (Product.name.ilike(f'%{search}%')) |
            (Product.code.ilike(f'%{search}%'))
        )
    
    # Lọc theo trạng thái tồn kho
    if stock_status == 'low':
        # Sắp hết hàng: tồn kho <= tồn kho tối thiểu
        query = query.filter(Product.stock_quantity <= Product.min_stock)
    elif stock_status == 'out':
        # Hết hàng: tồn kho <= 0
        query = query.filter(Product.stock_quantity <= 0)
    elif stock_status == 'in':
        # Còn hàng: tồn kho > tồn kho tối thiểu
        query = query.filter(Product.stock_quantity > Product.min_stock)
    
    # Phân trang, sắp xếp theo số lượng tồn kho tăng dần (hàng ít lên đầu)
    products = query.order_by(Product.stock_quantity.asc()).paginate(
        page=page, per_page=current_app.config.get('ITEMS_PER_PAGE', 20)
    )
    
    # === THỐNG KÊ ===
    # Tổng số sản phẩm đang kinh doanh
    total_products = Product.query.filter_by(is_active=True).count()
    
    # Số sản phẩm sắp hết hàng
    low_stock = Product.query.filter(
        Product.stock_quantity <= Product.min_stock,
        Product.is_active == True
    ).count()
    
    # Số sản phẩm hết hàng
    out_of_stock = Product.query.filter(
        Product.stock_quantity <= 0,
        Product.is_active == True
    ).count()
    
    # Tổng giá trị tồn kho (số lượng * giá vốn)
    total_value = db.session.query(
        db.func.sum(Product.stock_quantity * Product.cost_price)
    ).filter(Product.is_active == True).scalar() or 0
    
    # Render template với tất cả dữ liệu
    return render_template('inventory/index.html',
        products=products,           # Danh sách sản phẩm (đã phân trang)
        search=search,               # Giữ giá trị tìm kiếm
        selected_status=stock_status,# Trạng thái đang chọn
        total_products=total_products,   # Tổng số sản phẩm
        low_stock=low_stock,              # Số SP sắp hết
        out_of_stock=out_of_stock,        # Số SP hết hàng
        total_value=total_value           # Tổng giá trị tồn kho
    )

# ==================== NHẬP KHO ====================

@inventory_bp.route('/import', methods=['GET', 'POST'])
@login_required
@permission_required('inventory')
def import_stock():
    """Xử lý nhập kho (tăng số lượng, ghi nhận chi phí)"""
    
    if request.method == 'POST':
        try:
            # Lấy dữ liệu từ form
            product_id = request.form.get('product_id')
            quantity = int(request.form.get('quantity', 0))           # Số lượng nhập
            unit_price = float(request.form.get('unit_price', 0))    # Đơn giá nhập
            note = request.form.get('note', '')                       # Ghi chú
            
            # Kiểm tra số lượng hợp lệ
            if quantity <= 0:
                flash('Số lượng phải lớn hơn 0!', 'danger')
                return redirect(url_for('inventory.import_stock'))
            
            # Lấy thông tin sản phẩm
            product = Product.query.get_or_404(product_id)
            old_qty = product.stock_quantity
            
            # Cập nhật số lượng tồn kho (tăng lên)
            product.stock_quantity += quantity
            
            # Nếu có giá nhập, cập nhật lại giá vốn trung bình (hoặc giá mới nhất)
            if unit_price > 0:
                product.cost_price = unit_price
            
            # === TẠO BẢN GHI NHẬP KHO ===
            reference_code = generate_stock_code(True)  # Tạo mã phiếu nhập (IMP-xxx)
            movement = StockMovement(
                product_id=product.id,
                movement_type=StockMovementType.IMPORT,  # Loại: nhập kho
                quantity=quantity,
                quantity_before=old_qty,      # Số lượng trước khi nhập
                quantity_after=product.stock_quantity,  # Số lượng sau khi nhập
                unit_price=unit_price,        # Đơn giá nhập
                reference_code=reference_code,  # Mã phiếu tham chiếu
                note=note,
                user_id=current_user.id       # Người thực hiện nhập kho
            )
            db.session.add(movement)
            
            # === TẠO GIAO DỊCH TÀI CHÍNH (PHIẾU CHI) ===
            # Nếu có giá nhập, tạo phiếu chi để theo dõi dòng tiền
            if unit_price > 0:
                from models import Transaction, TransactionType
                from utils import generate_transaction_code
                
                total_cost = quantity * unit_price  # Tổng tiền nhập hàng
                transaction = Transaction(
                    code=generate_transaction_code(False),  # Mã giao dịch (THU-xxx/CHI-xxx)
                    transaction_type=TransactionType.EXPENSE,  # Chi tiền
                    category='Nhập hàng',
                    amount=total_cost,
                    description=f'Chi tiền nhập kho: {product.name} x {quantity}',
                    reference_id=movement.id,        # Liên kết với bản ghi nhập kho
                    reference_type='stock_import',
                    user_id=current_user.id
                )
                db.session.add(transaction)
            
            # Lưu tất cả vào database
            db.session.commit()
            
            # Ghi log hoạt động
            log_activity('Nhập kho', 'product', product.id, f'SL: {quantity}, Mã phiếu: {reference_code}')
            flash(f'Nhập kho thành công! Mã phiếu: {reference_code}', 'success')
            return redirect(url_for('inventory.index'))
            
        except Exception as e:
            db.session.rollback()  # Nếu có lỗi thì rollback
            flash(f'Lỗi: {str(e)}', 'danger')
    
    # GET request: Hiển thị form nhập kho
    # Lấy danh sách sản phẩm đang hoạt động để chọn
    products = Product.query.filter_by(is_active=True).order_by(Product.name).all()
    return render_template('inventory/import.html', products=products)

# ==================== XUẤT KHO (THỦ CÔNG) ====================

@inventory_bp.route('/export', methods=['GET', 'POST'])
@login_required
@permission_required('inventory')
def export_stock():
    """
    Xuất kho thủ công (không qua đơn hàng)
    Ví dụ: xuất hàng mẫu, hàng hỏng, tiêu hao nội bộ
    """
    
    if request.method == 'POST':
        try:
            # Lấy dữ liệu từ form
            product_id = request.form.get('product_id')
            quantity = int(request.form.get('quantity', 0))
            note = request.form.get('note', '')
            
            # Kiểm tra số lượng
            if quantity <= 0:
                flash('Số lượng phải lớn hơn 0!', 'danger')
                return redirect(url_for('inventory.export_stock'))
            
            product = Product.query.get_or_404(product_id)
            
            # Kiểm tra tồn kho đủ để xuất không
            if product.stock_quantity < quantity:
                flash(f'Không đủ hàng trong kho! Còn: {product.stock_quantity}', 'danger')
                return redirect(url_for('inventory.export_stock'))
            
            # Lưu số lượng cũ và cập nhật số lượng mới (giảm đi)
            old_qty = product.stock_quantity
            product.stock_quantity -= quantity
            
            # Tạo bản ghi xuất kho
            reference_code = generate_stock_code(False)  # Tạo mã phiếu xuất (EXP-xxx)
            movement = StockMovement(
                product_id=product.id,
                movement_type=StockMovementType.EXPORT,  # Loại: xuất kho
                quantity=quantity,
                quantity_before=old_qty,
                quantity_after=product.stock_quantity,
                reference_code=reference_code,
                note=note,
                user_id=current_user.id
            )
            db.session.add(movement)
            db.session.commit()
            
            # Kiểm tra và gửi cảnh báo nếu sản phẩm sắp hết hàng
            check_low_stock()
            
            # Ghi log
            log_activity('Xuất kho', 'product', product.id, f'SL: {quantity}, Mã phiếu: {reference_code}')
            flash(f'Xuất kho thành công! Mã phiếu: {reference_code}', 'success')
            return redirect(url_for('inventory.index'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Lỗi: {str(e)}', 'danger')
    
    # GET request: Hiển thị form xuất kho
    # Chỉ hiển thị sản phẩm có tồn kho > 0
    products = Product.query.filter(
        Product.is_active == True,
        Product.stock_quantity > 0
    ).order_by(Product.name).all()
    return render_template('inventory/export.html', products=products)

# ==================== ĐIỀU CHỈNH / KIỂM KHO ====================

@inventory_bp.route('/adjust', methods=['GET', 'POST'])
@login_required
@permission_required('inventory')
def adjust_stock():
    """
    Điều chỉnh/kiểm kho - Dùng để sửa số lượng thực tế sau khi kiểm kê
    Ví dụ: phát hiện hao hụt, thừa hàng, điều chỉnh sổ sách
    """
    
    if request.method == 'POST':
        try:
            # Lấy dữ liệu
            product_id = request.form.get('product_id')
            new_quantity = int(request.form.get('new_quantity', 0))  # Số lượng thực tế kiểm kê
            note = request.form.get('note', '')
            
            # Kiểm tra số lượng không âm
            if new_quantity < 0:
                flash('Số lượng không được âm!', 'danger')
                return redirect(url_for('inventory.adjust_stock'))
            
            product = Product.query.get_or_404(product_id)
            old_qty = product.stock_quantity
            diff = new_quantity - old_qty  # Chênh lệch (dương: thừa, âm: thiếu)
            
            # Nếu không có chênh lệch thì không làm gì
            if diff == 0:
                flash('Số lượng không thay đổi!', 'warning')
                return redirect(url_for('inventory.adjust_stock'))
            
            # Cập nhật số lượng mới
            product.stock_quantity = new_quantity
            
            # Tạo bản ghi điều chỉnh (lưu cả chênh lệch)
            movement = StockMovement(
                product_id=product.id,
                movement_type=StockMovementType.ADJUSTMENT,  # Loại: điều chỉnh
                quantity=abs(diff),  # Lưu giá trị tuyệt đối của chênh lệch
                quantity_before=old_qty,
                quantity_after=new_quantity,
                note=f'Điều chỉnh kiểm kho. {note}',
                user_id=current_user.id
            )
            db.session.add(movement)
            db.session.commit()
            
            # Kiểm tra cảnh báo tồn kho
            check_low_stock()
            
            # Hiển thị thông báo với dấu +/- của thay đổi
            change = f'+{diff}' if diff > 0 else str(diff)
            log_activity('Điều chỉnh kho', 'product', product.id, f'Thay đổi: {change}')
            flash(f'Điều chỉnh kho thành công! Thay đổi: {change}', 'success')
            return redirect(url_for('inventory.index'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Lỗi: {str(e)}', 'danger')
    
    # GET request: Hiển thị form điều chỉnh
    products = Product.query.filter_by(is_active=True).order_by(Product.name).all()
    return render_template('inventory/adjust.html', products=products)

# ==================== LỊCH SỬ NHẬP XUẤT KHO ====================

@inventory_bp.route('/history')
@login_required
@permission_required('inventory')
def history():
    """Xem lịch sử nhập - xuất - điều chỉnh kho với nhiều bộ lọc"""
    
    # Lấy các tham số lọc từ URL
    page = request.args.get('page', 1, type=int)
    product_id = request.args.get('product_id', type=int)      # Lọc theo sản phẩm
    movement_type = request.args.get('type', '')               # Lọc theo loại (import/export/adjust)
    date_from = request.args.get('date_from', '')              # Từ ngày
    date_to = request.args.get('date_to', '')                  # Đến ngày
    
    # Khởi tạo query
    query = StockMovement.query
    
    # Lọc theo sản phẩm
    if product_id:
        query = query.filter_by(product_id=product_id)
    
    # Lọc theo loại phiếu
    if movement_type:
        query = query.filter_by(movement_type=StockMovementType(movement_type))
    
    # Lọc theo ngày (từ ngày)
    if date_from:
        query = query.filter(StockMovement.created_at >= datetime.strptime(date_from, '%Y-%m-%d'))
    
    # Lọc theo ngày (đến ngày) - đến cuối ngày nên cộng thêm 23:59:59
    if date_to:
        query = query.filter(StockMovement.created_at <= datetime.strptime(date_to + ' 23:59:59', '%Y-%m-%d %H:%M:%S'))
    
    # Phân trang, sắp xếp mới nhất lên đầu
    movements = query.order_by(StockMovement.created_at.desc()).paginate(
        page=page, per_page=current_app.config.get('ITEMS_PER_PAGE', 20)
    )
    
    # Lấy danh sách sản phẩm để hiển thị trên dropdown lọc
    products = Product.query.filter_by(is_active=True).order_by(Product.name).all()
    
    return render_template('inventory/history.html',
        movements=movements,              # Danh sách phiếu nhập/xuất
        products=products,                # Danh sách sản phẩm (cho combobox)
        selected_product=product_id,      # Giữ giá trị sản phẩm đã chọn
        selected_type=movement_type,      # Giữ giá trị loại đã chọn
        date_from=date_from,              # Giữ giá trị ngày bắt đầu
        date_to=date_to,                  # Giữ giá trị ngày kết thúc
        StockMovementType=StockMovementType  # Truyền enum ra template
    )