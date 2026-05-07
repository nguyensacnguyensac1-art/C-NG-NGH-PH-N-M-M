from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app
from flask_login import login_required, current_user
from models import db, Transaction, TransactionType
from utils import permission_required, log_activity, generate_transaction_code
from datetime import datetime
from sqlalchemy import func

transactions_bp = Blueprint('transactions', __name__)

# Các loại thu chi mặc định
INCOME_CATEGORIES = [
    'Bán hàng',
    'Thanh toán công nợ',
    'Thu khác'
]

EXPENSE_CATEGORIES = [
    'Nhập hàng',
    'Tiền thuê mặt bằng',
    'Tiền điện',
    'Tiền nước',
    'Tiền internet',
    'Lương nhân viên',
    'Chi phí vận chuyển',
    'Chi phí marketing',
    'Chi phí sửa chữa',
    'Chi khác'
]

@transactions_bp.route('/')
@login_required
@permission_required('transactions')
def index():
    """Sổ quỹ - danh sách thu chi"""
    page = request.args.get('page', 1, type=int)
    trans_type = request.args.get('type', '')
    category = request.args.get('category', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    
    query = Transaction.query
    
    if trans_type:
        query = query.filter_by(transaction_type=TransactionType(trans_type))
    
    if category:
        query = query.filter_by(category=category)
    
    if date_from:
        query = query.filter(Transaction.created_at >= datetime.strptime(date_from, '%Y-%m-%d'))
    
    if date_to:
        query = query.filter(Transaction.created_at <= datetime.strptime(date_to + ' 23:59:59', '%Y-%m-%d %H:%M:%S'))
    
    transactions = query.order_by(Transaction.created_at.desc()).paginate(
        page=page, per_page=current_app.config.get('ITEMS_PER_PAGE', 20)
    )
    
    # Tính tổng thu/chi theo filter
    total_income = query.filter_by(transaction_type=TransactionType.INCOME).with_entities(
        func.sum(Transaction.amount)
    ).scalar() or 0
    
    total_expense = query.filter_by(transaction_type=TransactionType.EXPENSE).with_entities(
        func.sum(Transaction.amount)
    ).scalar() or 0
    
    # Số dư = Thu - Chi
    balance = total_income - total_expense
    
    # Lấy danh sách categories
    all_categories = list(set(INCOME_CATEGORIES + EXPENSE_CATEGORIES))
    
    return render_template('transactions/index.html',
        transactions=transactions,
        selected_type=trans_type,
        selected_category=category,
        date_from=date_from,
        date_to=date_to,
        total_income=total_income,
        total_expense=total_expense,
        balance=balance,
        categories=all_categories,
        TransactionType=TransactionType
    )

@transactions_bp.route('/income', methods=['GET', 'POST'])
@login_required
@permission_required('transactions')
def income():
    """Tạo phiếu thu"""
    if request.method == 'POST':
        try:
            amount = float(request.form.get('amount', 0))
            category = request.form.get('category')
            description = request.form.get('description', '')
            
            if amount <= 0:
                flash('Số tiền phải lớn hơn 0!', 'danger')
                return redirect(url_for('transactions.income'))
            
            transaction = Transaction(
                code=generate_transaction_code(True),
                transaction_type=TransactionType.INCOME,
                category=category,
                amount=amount,
                description=description,
                user_id=current_user.id
            )
            
            db.session.add(transaction)
            db.session.commit()
            
            log_activity('Tạo phiếu thu', 'transaction', transaction.id, f'Số tiền: {amount:,.0f}đ')
            flash(f'Tạo phiếu thu thành công! Mã: {transaction.code}', 'success')
            return redirect(url_for('transactions.index'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Lỗi: {str(e)}', 'danger')
    
    return render_template('transactions/income.html', categories=INCOME_CATEGORIES)

@transactions_bp.route('/expense', methods=['GET', 'POST'])
@login_required
@permission_required('transactions')
def expense():
    """Tạo phiếu chi"""
    if request.method == 'POST':
        try:
            amount = float(request.form.get('amount', 0))
            category = request.form.get('category')
            description = request.form.get('description', '')
            
            if amount <= 0:
                flash('Số tiền phải lớn hơn 0!', 'danger')
                return redirect(url_for('transactions.expense'))
            
            transaction = Transaction(
                code=generate_transaction_code(False),
                transaction_type=TransactionType.EXPENSE,
                category=category,
                amount=amount,
                description=description,
                user_id=current_user.id
            )
            
            db.session.add(transaction)
            db.session.commit()
            
            log_activity('Tạo phiếu chi', 'transaction', transaction.id, f'Số tiền: {amount:,.0f}đ')
            flash(f'Tạo phiếu chi thành công! Mã: {transaction.code}', 'success')
            return redirect(url_for('transactions.index'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Lỗi: {str(e)}', 'danger')
    
    return render_template('transactions/expense.html', categories=EXPENSE_CATEGORIES)

@transactions_bp.route('/delete/<int:id>', methods=['POST'])
@login_required
@permission_required('transactions')
def delete(id):
    """Xóa phiếu thu/chi"""
    transaction = Transaction.query.get_or_404(id)
    
    # Không cho xóa phiếu tự động từ đơn hàng/nhập kho
    if transaction.reference_id:
        flash('Không thể xóa phiếu thu/chi được tạo tự động từ hệ thống!', 'warning')
        return redirect(url_for('transactions.index'))
    
    try:
        log_activity('Xóa phiếu thu/chi', 'transaction', transaction.id, f'Mã: {transaction.code}')
        db.session.delete(transaction)
        db.session.commit()
        flash('Xóa phiếu thu/chi thành công!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Lỗi: {str(e)}', 'danger')
    
    return redirect(url_for('transactions.index'))

@transactions_bp.route('/view/<int:id>')
@login_required
@permission_required('transactions')
def view(id):
    """Xem chi tiết phiếu thu/chi"""
    transaction = Transaction.query.get_or_404(id)
    return render_template('transactions/view.html', transaction=transaction)
