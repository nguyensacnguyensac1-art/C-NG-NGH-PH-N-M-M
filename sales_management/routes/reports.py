from flask import Blueprint, render_template, request, send_file, current_app
from flask_login import login_required
from models import db, Order, OrderItem, Product, Customer, Transaction, OrderStatus, TransactionType, CustomerType
from utils import permission_required, get_date_range
from sqlalchemy import func, and_
from datetime import datetime, timedelta
from io import BytesIO

reports_bp = Blueprint('reports', __name__)

@reports_bp.route('/')
@login_required
@permission_required('reports')
def index():
    """Trang tổng quan báo cáo"""
    return render_template('reports/index.html')

@reports_bp.route('/revenue')
@login_required
@permission_required('reports')
def revenue():
    """Báo cáo doanh thu"""
    period = request.args.get('period', 'this_month')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    
    if date_from and date_to:
        start_date = datetime.strptime(date_from, '%Y-%m-%d')
        end_date = datetime.strptime(date_to + ' 23:59:59', '%Y-%m-%d %H:%M:%S')
    else:
        start_date, end_date = get_date_range(period)
    
    # Doanh thu theo ngày
    daily_revenue = db.session.query(
        func.date(Order.created_at).label('date'),
        func.sum(Order.total_amount).label('revenue'),
        func.count(Order.id).label('orders')
    ).filter(
        Order.created_at >= start_date,
        Order.created_at < end_date,
        Order.status == OrderStatus.PAID
    ).group_by(func.date(Order.created_at)).all()
    
    # Tổng doanh thu
    total_revenue = sum(d.revenue or 0 for d in daily_revenue)
    total_orders = sum(d.orders for d in daily_revenue)
    
    # Lợi nhuận
    profit_data = db.session.query(
        func.sum(OrderItem.subtotal - (OrderItem.cost_price * OrderItem.quantity)).label('profit')
    ).join(Order).filter(
        Order.created_at >= start_date,
        Order.created_at < end_date,
        Order.status == OrderStatus.PAID
    ).scalar() or 0
    
    # Chuẩn bị dữ liệu cho biểu đồ
    chart_labels = [d.date.strftime('%d/%m') for d in daily_revenue]
    chart_data = [float(d.revenue or 0) for d in daily_revenue]
    
    return render_template('reports/revenue.html',
        daily_revenue=daily_revenue,
        total_revenue=total_revenue,
        total_orders=total_orders,
        total_profit=profit_data,
        period=period,
        date_from=date_from,
        date_to=date_to,
        chart_labels=chart_labels,
        chart_data=chart_data
    )

@reports_bp.route('/products')
@login_required
@permission_required('reports')
def products():
    """Báo cáo sản phẩm bán chạy"""
    period = request.args.get('period', 'this_month')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    
    if date_from and date_to:
        start_date = datetime.strptime(date_from, '%Y-%m-%d')
        end_date = datetime.strptime(date_to + ' 23:59:59', '%Y-%m-%d %H:%M:%S')
    else:
        start_date, end_date = get_date_range(period)
    
    # Top sản phẩm bán chạy
    top_products = db.session.query(
        Product.id,
        Product.code,
        Product.name,
        func.sum(OrderItem.quantity).label('total_qty'),
        func.sum(OrderItem.subtotal).label('total_revenue'),
        func.sum(OrderItem.subtotal - (OrderItem.cost_price * OrderItem.quantity)).label('profit')
    ).join(OrderItem).join(Order).filter(
        Order.created_at >= start_date,
        Order.created_at < end_date,
        Order.status == OrderStatus.PAID
    ).group_by(Product.id).order_by(func.sum(OrderItem.quantity).desc()).limit(20).all()
    
    # Sản phẩm không bán được
    sold_product_ids = [p.id for p in top_products] if top_products else []
    unsold_products = Product.query.filter(
        Product.is_active == True,
        ~Product.id.in_(sold_product_ids) if sold_product_ids else True
    ).limit(10).all()
    
    # Dữ liệu biểu đồ
    chart_labels = [p.name[:20] for p in top_products[:10]]
    chart_data = [int(p.total_qty) for p in top_products[:10]]
    
    return render_template('reports/products.html',
        top_products=top_products,
        unsold_products=unsold_products,
        period=period,
        date_from=date_from,
        date_to=date_to,
        chart_labels=chart_labels,
        chart_data=chart_data
    )

@reports_bp.route('/customers')
@login_required
@permission_required('reports')
def customers():
    """Báo cáo khách hàng"""
    period = request.args.get('period', 'this_month')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    
    if date_from and date_to:
        start_date = datetime.strptime(date_from, '%Y-%m-%d')
        end_date = datetime.strptime(date_to + ' 23:59:59', '%Y-%m-%d %H:%M:%S')
    else:
        start_date, end_date = get_date_range(period)
    
    # Top khách hàng mua nhiều nhất
    top_customers = db.session.query(
        Customer.id,
        Customer.code,
        Customer.name,
        Customer.phone,
        Customer.customer_type,
        func.count(Order.id).label('total_orders'),
        func.sum(Order.total_amount).label('total_spent')
    ).join(Order).filter(
        Order.created_at >= start_date,
        Order.created_at < end_date,
        Order.status == OrderStatus.PAID
    ).group_by(Customer.id).order_by(func.sum(Order.total_amount).desc()).limit(20).all()
    
    # Thống kê theo loại khách hàng
    customer_types = db.session.query(
        Customer.customer_type,
        func.count(Customer.id).label('count')
    ).group_by(Customer.customer_type).all()
    
    # Khách hàng mới
    new_customers = Customer.query.filter(
        Customer.created_at >= start_date,
        Customer.created_at < end_date
    ).count()
    
    return render_template('reports/customers.html',
        top_customers=top_customers,
        customer_types=customer_types,
        new_customers=new_customers,
        period=period,
        date_from=date_from,
        date_to=date_to,
        CustomerType=CustomerType
    )

@reports_bp.route('/inventory')
@login_required
@permission_required('reports')
def inventory():
    """Báo cáo tồn kho"""
    # Tổng quan tồn kho
    total_products = Product.query.filter_by(is_active=True).count()
    
    low_stock = Product.query.filter(
        Product.stock_quantity <= Product.min_stock,
        Product.stock_quantity > 0,
        Product.is_active == True
    ).all()
    
    out_of_stock = Product.query.filter(
        Product.stock_quantity <= 0,
        Product.is_active == True
    ).all()
    
    # Giá trị tồn kho
    stock_value = db.session.query(
        func.sum(Product.stock_quantity * Product.cost_price)
    ).filter(Product.is_active == True).scalar() or 0
    
    # Giá trị bán ra (nếu bán hết)
    potential_revenue = db.session.query(
        func.sum(Product.stock_quantity * Product.sale_price)
    ).filter(Product.is_active == True).scalar() or 0
    
    # Top sản phẩm tồn kho nhiều
    high_stock = Product.query.filter(
        Product.is_active == True
    ).order_by(Product.stock_quantity.desc()).limit(10).all()
    
    return render_template('reports/inventory.html',
        total_products=total_products,
        low_stock=low_stock,
        out_of_stock=out_of_stock,
        stock_value=stock_value,
        potential_revenue=potential_revenue,
        high_stock=high_stock
    )

@reports_bp.route('/cashflow')
@login_required
@permission_required('reports')
def cashflow():
    """Báo cáo thu chi"""
    period = request.args.get('period', 'this_month')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    
    if date_from and date_to:
        start_date = datetime.strptime(date_from, '%Y-%m-%d')
        end_date = datetime.strptime(date_to + ' 23:59:59', '%Y-%m-%d %H:%M:%S')
    else:
        start_date, end_date = get_date_range(period)
    
    # Tổng thu theo danh mục
    income_by_category = db.session.query(
        Transaction.category,
        func.sum(Transaction.amount).label('total')
    ).filter(
        Transaction.created_at >= start_date,
        Transaction.created_at < end_date,
        Transaction.transaction_type == TransactionType.INCOME
    ).group_by(Transaction.category).all()
    
    # Tổng chi theo danh mục
    expense_by_category = db.session.query(
        Transaction.category,
        func.sum(Transaction.amount).label('total')
    ).filter(
        Transaction.created_at >= start_date,
        Transaction.created_at < end_date,
        Transaction.transaction_type == TransactionType.EXPENSE
    ).group_by(Transaction.category).all()
    
    total_income = sum(i.total or 0 for i in income_by_category)
    total_expense = sum(e.total or 0 for e in expense_by_category)
    balance = total_income - total_expense
    
    # Thu chi theo ngày
    daily_cashflow = db.session.query(
        func.date(Transaction.created_at).label('date'),
        Transaction.transaction_type,
        func.sum(Transaction.amount).label('total')
    ).filter(
        Transaction.created_at >= start_date,
        Transaction.created_at < end_date
    ).group_by(func.date(Transaction.created_at), Transaction.transaction_type).all()
    
    return render_template('reports/cashflow.html',
        income_by_category=income_by_category,
        expense_by_category=expense_by_category,
        total_income=total_income,
        total_expense=total_expense,
        balance=balance,
        daily_cashflow=daily_cashflow,
        period=period,
        date_from=date_from,
        date_to=date_to
    )

@reports_bp.route('/export/<report_type>')
@login_required
@permission_required('reports')
def export(report_type):
    """Xuất báo cáo Excel"""
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    
    period = request.args.get('period', 'this_month')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    
    if date_from and date_to:
        start_date = datetime.strptime(date_from, '%Y-%m-%d')
        end_date = datetime.strptime(date_to + ' 23:59:59', '%Y-%m-%d %H:%M:%S')
    else:
        start_date, end_date = get_date_range(period)
    
    wb = Workbook()
    ws = wb.active
    
    # Styles
    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
    thin_border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    if report_type == 'revenue':
        ws.title = 'Doanh thu'
        
        # Header
        headers = ['Ngày', 'Số đơn', 'Doanh thu']
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.border = thin_border
        
        # Data
        daily_revenue = db.session.query(
            func.date(Order.created_at).label('date'),
            func.sum(Order.total_amount).label('revenue'),
            func.count(Order.id).label('orders')
        ).filter(
            Order.created_at >= start_date,
            Order.created_at < end_date,
            Order.status == OrderStatus.PAID
        ).group_by(func.date(Order.created_at)).all()
        
        for row, d in enumerate(daily_revenue, 2):
            ws.cell(row=row, column=1, value=d.date.strftime('%d/%m/%Y')).border = thin_border
            ws.cell(row=row, column=2, value=d.orders).border = thin_border
            ws.cell(row=row, column=3, value=d.revenue or 0).border = thin_border
        
    elif report_type == 'products':
        ws.title = 'San pham ban chay'
        
        headers = ['Ma SP', 'Ten SP', 'SL ban', 'Doanh thu', 'Loi nhuan']
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
        
        top_products = db.session.query(
            Product.code,
            Product.name,
            func.sum(OrderItem.quantity).label('total_qty'),
            func.sum(OrderItem.subtotal).label('total_revenue'),
            func.sum(OrderItem.subtotal - (OrderItem.cost_price * OrderItem.quantity)).label('profit')
        ).join(OrderItem).join(Order).filter(
            Order.created_at >= start_date,
            Order.created_at < end_date,
            Order.status == OrderStatus.PAID
        ).group_by(Product.id).order_by(func.sum(OrderItem.quantity).desc()).all()
        
        for row, p in enumerate(top_products, 2):
            ws.cell(row=row, column=1, value=p.code)
            ws.cell(row=row, column=2, value=p.name)
            ws.cell(row=row, column=3, value=p.total_qty)
            ws.cell(row=row, column=4, value=p.total_revenue or 0)
            ws.cell(row=row, column=5, value=p.profit or 0)
    
    elif report_type == 'inventory':
        ws.title = 'Ton kho'
        
        headers = ['Ma SP', 'Ten SP', 'Ton kho', 'Gia nhap', 'Gia tri']
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
        
        products = Product.query.filter_by(is_active=True).all()
        
        for row, p in enumerate(products, 2):
            ws.cell(row=row, column=1, value=p.code)
            ws.cell(row=row, column=2, value=p.name)
            ws.cell(row=row, column=3, value=p.stock_quantity)
            ws.cell(row=row, column=4, value=p.cost_price)
            ws.cell(row=row, column=5, value=p.stock_quantity * p.cost_price)
    
    # Save to buffer
    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    
    filename = f'bao_cao_{report_type}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    
    return send_file(
        buffer,
        as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
