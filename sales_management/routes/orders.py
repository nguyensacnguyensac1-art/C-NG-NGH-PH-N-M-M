from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app, jsonify
from flask_login import login_required, current_user
from models import (db, Order, OrderItem, Product, Customer, CustomerType,
                   OrderStatus, PaymentMethod, Transaction, TransactionType, StockMovement, StockMovementType)
from utils import permission_required, log_activity, generate_order_code, generate_transaction_code, get_setting
from datetime import datetime

orders_bp = Blueprint('orders', __name__)

@orders_bp.route('/')
@login_required
def index():
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '')
    status = request.args.get('status', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    
    query = Order.query
    
    if search:
        query = query.filter(
            (Order.order_code.ilike(f'%{search}%')) |
            (Order.customer.has(Customer.name.ilike(f'%{search}%'))) |
            (Order.customer.has(Customer.phone.ilike(f'%{search}%')))
        )
    
    if status:
        query = query.filter_by(status=OrderStatus(status))
    
    if date_from:
        query = query.filter(Order.created_at >= datetime.strptime(date_from, '%Y-%m-%d'))
    
    if date_to:
        query = query.filter(Order.created_at <= datetime.strptime(date_to + ' 23:59:59', '%Y-%m-%d %H:%M:%S'))
    
    orders = query.order_by(Order.created_at.desc()).paginate(
        page=page, per_page=current_app.config.get('ITEMS_PER_PAGE', 20)
    )
    
    return render_template('orders/index.html', 
        orders=orders,
        search=search,
        selected_status=status,
        date_from=date_from,
        date_to=date_to,
        OrderStatus=OrderStatus
    )

@orders_bp.route('/create', methods=['GET', 'POST'])
@login_required
@permission_required('orders')
def create():
    """Trang lên đơn bán hàng - chức năng cốt lõi"""
    if request.method == 'POST':
        try:
            # Lấy dữ liệu từ form
            customer_id = request.form.get('customer_id') or None
            payment_method = PaymentMethod(request.form.get('payment_method', 'cash'))
            discount_percent = float(request.form.get('discount_percent', 0))
            discount_amount = float(request.form.get('discount_amount', 0))
            paid_amount = float(request.form.get('paid_amount', 0))
            note = request.form.get('note', '')
            
            # Lấy danh sách sản phẩm
            product_ids = request.form.getlist('product_ids[]')
            quantities = request.form.getlist('quantities[]')
            unit_prices = request.form.getlist('unit_prices[]')
            
            if not product_ids:
                flash('Vui lòng chọn ít nhất một sản phẩm!', 'warning')
                return redirect(url_for('orders.create'))
            
            # Lấy thông tin khách hàng nếu có
            customer = None
            if customer_id:
                customer = Customer.query.get(customer_id)
                # Áp dụng giảm giá theo hạng khách hàng
                if customer and discount_percent == 0:
                    discount_percent = customer.get_discount_rate()
            
            # Tạo đơn hàng
            order = Order(
                order_code=generate_order_code(),
                customer_id=customer_id,
                user_id=current_user.id,
                payment_method=payment_method,
                discount_percent=discount_percent,
                discount_amount=discount_amount,
                note=note
            )
            
            # Kiểm tra VAT
            vat_rate = float(get_setting('vat_rate', 0))
            allow_negative = get_setting('allow_negative_stock', 'false') == 'true'
            
            subtotal = 0
            
            # Thêm sản phẩm vào đơn
            for i, product_id in enumerate(product_ids):
                product = Product.query.get(product_id)
                if not product:
                    continue
                
                qty = int(quantities[i])
                price = float(unit_prices[i])
                
                # Kiểm tra tồn kho
                if not allow_negative and product.stock_quantity < qty:
                    flash(f'Sản phẩm {product.name} không đủ số lượng trong kho! (Còn {product.stock_quantity})', 'danger')
                    return redirect(url_for('orders.create'))
                
                item_subtotal = qty * price
                subtotal += item_subtotal
                
                order_item = OrderItem(
                    product_id=product.id,
                    product_name=product.name,
                    quantity=qty,
                    unit_price=price,
                    cost_price=product.cost_price,
                    subtotal=item_subtotal
                )
                order.items.append(order_item)
            
            # Tính toán tổng
            order.subtotal = subtotal
            total_discount = discount_amount + (subtotal * discount_percent / 100)
            order.tax_amount = (subtotal - total_discount) * vat_rate / 100
            order.total_amount = subtotal - total_discount + order.tax_amount
            order.paid_amount = paid_amount
            order.debt_amount = order.total_amount - paid_amount
            
            # Xác định trạng thái
            if paid_amount >= order.total_amount:
                order.status = OrderStatus.PAID
                order.paid_amount = order.total_amount
                order.debt_amount = 0
            elif payment_method == PaymentMethod.DEBT:
                order.status = OrderStatus.PAID  # Ghi nhận công nợ
            else:
                order.status = OrderStatus.PENDING
            
            db.session.add(order)
            db.session.flush()  # Để có order.id
            
            # Cập nhật công nợ khách hàng
            if customer and order.debt_amount > 0:
                customer.debt_amount += order.debt_amount
            
            # Cập nhật tổng chi tiêu khách hàng
            if customer:
                customer.total_spent += order.paid_amount
                # Tính điểm (1 điểm cho mỗi 10,000đ)
                points = int(order.paid_amount / 10000)
                customer.points += points
            
            # Trừ kho
            for item in order.items:
                product = Product.query.get(item.product_id)
                old_qty = product.stock_quantity
                product.stock_quantity -= item.quantity
                
                # Ghi log xuất kho
                movement = StockMovement(
                    product_id=product.id,
                    movement_type=StockMovementType.EXPORT,
                    quantity=item.quantity,
                    quantity_before=old_qty,
                    quantity_after=product.stock_quantity,
                    reference_code=order.order_code,
                    note=f'Xuất kho cho đơn hàng {order.order_code}',
                    user_id=current_user.id
                )
                db.session.add(movement)
            
            # Tạo phiếu thu nếu có thanh toán
            if order.paid_amount > 0:
                transaction = Transaction(
                    code=generate_transaction_code(True),
                    transaction_type=TransactionType.INCOME,
                    category='Bán hàng',
                    amount=order.paid_amount,
                    description=f'Thu tiền đơn hàng {order.order_code}',
                    reference_id=order.id,
                    reference_type='order',
                    user_id=current_user.id
                )
                db.session.add(transaction)
            
            db.session.commit()
            
            log_activity('Tạo đơn hàng', 'order', order.id, f'Mã: {order.order_code}, Tổng: {order.total_amount:,.0f}đ')
            flash(f'Tạo đơn hàng {order.order_code} thành công!', 'success')
            return redirect(url_for('orders.view', id=order.id))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Lỗi: {str(e)}', 'danger')
            import traceback
            traceback.print_exc()
    
    # GET request - hiển thị form lên đơn
    products = Product.query.filter_by(is_active=True).order_by(Product.name).all()
    customers = Customer.query.filter_by(is_active=True).order_by(Customer.name).all()
    
    return render_template('orders/create.html',
        products=products,
        customers=customers,
        PaymentMethod=PaymentMethod
    )

@orders_bp.route('/view/<int:id>')
@login_required
def view(id):
    order = Order.query.get_or_404(id)
    return render_template('orders/view.html', order=order)

@orders_bp.route('/cancel/<int:id>', methods=['POST'])
@login_required
@permission_required('orders')
def cancel(id):
    order = Order.query.get_or_404(id)
    
    if order.status == OrderStatus.CANCELLED:
        flash('Đơn hàng đã bị hủy trước đó!', 'warning')
        return redirect(url_for('orders.view', id=id))
    
    try:
        # Hoàn kho
        for item in order.items:
            product = Product.query.get(item.product_id)
            if product:
                old_qty = product.stock_quantity
                product.stock_quantity += item.quantity
                
                # Ghi log nhập kho hoàn trả
                movement = StockMovement(
                    product_id=product.id,
                    movement_type=StockMovementType.IMPORT,
                    quantity=item.quantity,
                    quantity_before=old_qty,
                    quantity_after=product.stock_quantity,
                    reference_code=order.order_code,
                    note=f'Hoàn kho do hủy đơn hàng {order.order_code}',
                    user_id=current_user.id
                )
                db.session.add(movement)
        
        # Hoàn công nợ khách hàng
        if order.customer and order.debt_amount > 0:
            order.customer.debt_amount -= order.debt_amount
        
        # Hoàn tổng chi tiêu và điểm
        if order.customer:
            order.customer.total_spent -= order.paid_amount
            points = int(order.paid_amount / 10000)
            order.customer.points -= points
        
        # Tạo phiếu chi hoàn tiền nếu đã thanh toán
        if order.paid_amount > 0:
            transaction = Transaction(
                code=generate_transaction_code(False),
                transaction_type=TransactionType.EXPENSE,
                category='Hoàn tiền',
                amount=order.paid_amount,
                description=f'Hoàn tiền do hủy đơn hàng {order.order_code}',
                reference_id=order.id,
                reference_type='order',
                user_id=current_user.id
            )
            db.session.add(transaction)
        
        order.status = OrderStatus.CANCELLED
        db.session.commit()
        
        log_activity('Hủy đơn hàng', 'order', order.id, f'Mã: {order.order_code}')
        flash(f'Đã hủy đơn hàng {order.order_code}!', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Lỗi: {str(e)}', 'danger')
    
    return redirect(url_for('orders.view', id=id))

@orders_bp.route('/pay/<int:id>', methods=['POST'])
@login_required
@permission_required('orders')
def pay(id):
    """Thanh toán thêm cho đơn hàng"""
    order = Order.query.get_or_404(id)
    
    if order.status == OrderStatus.CANCELLED:
        flash('Không thể thanh toán đơn hàng đã hủy!', 'warning')
        return redirect(url_for('orders.view', id=id))
    
    try:
        amount = float(request.form.get('amount', 0))
        
        if amount <= 0:
            flash('Số tiền thanh toán phải lớn hơn 0!', 'danger')
            return redirect(url_for('orders.view', id=id))
        
        if amount > order.debt_amount:
            flash('Số tiền thanh toán không được lớn hơn công nợ!', 'danger')
            return redirect(url_for('orders.view', id=id))
        
        # Cập nhật đơn hàng
        order.paid_amount += amount
        order.debt_amount -= amount
        
        if order.debt_amount <= 0:
            order.status = OrderStatus.PAID
            order.debt_amount = 0
        
        # Cập nhật công nợ khách hàng
        if order.customer:
            order.customer.debt_amount -= amount
            order.customer.total_spent += amount
        
        # Tạo phiếu thu
        transaction = Transaction(
            code=generate_transaction_code(True),
            transaction_type=TransactionType.INCOME,
            category='Thanh toán đơn hàng',
            amount=amount,
            description=f'Thu tiền đơn hàng {order.order_code}',
            reference_id=order.id,
            reference_type='order',
            user_id=current_user.id
        )
        db.session.add(transaction)
        
        db.session.commit()
        
        log_activity('Thanh toán đơn hàng', 'order', order.id, f'Số tiền: {amount:,.0f}đ')
        flash(f'Đã thanh toán {amount:,.0f}đ cho đơn hàng {order.order_code}!', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Lỗi: {str(e)}', 'danger')
    
    return redirect(url_for('orders.view', id=id))

@orders_bp.route('/print/<int:id>')
@login_required
def print_invoice(id):
    """In hóa đơn"""
    order = Order.query.get_or_404(id)
    return render_template('orders/print.html', order=order)

@orders_bp.route('/export-pdf/<int:id>')
@login_required
def export_pdf(id):
    """Xuất hóa đơn PDF"""
    from io import BytesIO
    from flask import send_file
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    
    order = Order.query.get_or_404(id)
    
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    elements = []
    styles = getSampleStyleSheet()
    
    # Title
    title_style = ParagraphStyle('Title', parent=styles['Heading1'], alignment=1)
    elements.append(Paragraph(f"HOA DON BAN HANG", title_style))
    elements.append(Paragraph(f"Ma don: {order.order_code}", styles['Normal']))
    elements.append(Paragraph(f"Ngay: {order.created_at.strftime('%d/%m/%Y %H:%M')}", styles['Normal']))
    elements.append(Spacer(1, 20))
    
    # Customer info
    if order.customer:
        elements.append(Paragraph(f"Khach hang: {order.customer.name}", styles['Normal']))
        elements.append(Paragraph(f"SDT: {order.customer.phone or 'N/A'}", styles['Normal']))
        elements.append(Spacer(1, 10))
    
    # Items table
    data = [['STT', 'San pham', 'SL', 'Don gia', 'Thanh tien']]
    for i, item in enumerate(order.items, 1):
        data.append([
            str(i),
            item.product_name,
            str(item.quantity),
            f"{item.unit_price:,.0f}",
            f"{item.subtotal:,.0f}"
        ])
    
    table = Table(data, colWidths=[30, 200, 50, 80, 80])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    elements.append(table)
    elements.append(Spacer(1, 20))
    
    # Totals
    elements.append(Paragraph(f"Tam tinh: {order.subtotal:,.0f} VND", styles['Normal']))
    if order.discount_amount > 0 or order.discount_percent > 0:
        elements.append(Paragraph(f"Giam gia: {order.discount_amount + (order.subtotal * order.discount_percent / 100):,.0f} VND", styles['Normal']))
    if order.tax_amount > 0:
        elements.append(Paragraph(f"Thue VAT: {order.tax_amount:,.0f} VND", styles['Normal']))
    elements.append(Paragraph(f"TONG CONG: {order.total_amount:,.0f} VND", styles['Heading2']))
    
    doc.build(elements)
    buffer.seek(0)
    
    return send_file(
        buffer,
        as_attachment=True,
        download_name=f'hoa_don_{order.order_code}.pdf',
        mimetype='application/pdf'
    )
