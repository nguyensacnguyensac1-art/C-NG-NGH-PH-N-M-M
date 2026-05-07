from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app, jsonify
from flask_login import login_required, current_user
from models import db, Product, Category, ProductVariant
from utils import permission_required, log_activity, generate_product_code, save_uploaded_file
import os

products_bp = Blueprint('products', __name__)

@products_bp.route('/')
@login_required
def index():
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '')
    category_id = request.args.get('category', type=int)
    status = request.args.get('status', '')
    
    query = Product.query
    
    if search:
        query = query.filter(
            (Product.name.ilike(f'%{search}%')) |
            (Product.code.ilike(f'%{search}%')) |
            (Product.barcode.ilike(f'%{search}%'))
        )
    
    if category_id:
        query = query.filter_by(category_id=category_id)
    
    if status == 'active':
        query = query.filter_by(is_active=True)
    elif status == 'inactive':
        query = query.filter_by(is_active=False)
    elif status == 'low_stock':
        query = query.filter(Product.stock_quantity <= Product.min_stock)
    
    products = query.order_by(Product.created_at.desc()).paginate(
        page=page, per_page=current_app.config.get('ITEMS_PER_PAGE', 20)
    )
    
    categories = Category.query.filter_by(is_active=True).all()
    
    return render_template('products/index.html', 
        products=products, 
        categories=categories,
        search=search,
        selected_category=category_id,
        selected_status=status
    )

@products_bp.route('/create', methods=['GET', 'POST'])
@login_required
@permission_required('products')
def create():
    if request.method == 'POST':
        try:
            product = Product(
                code=request.form.get('code') or generate_product_code(),
                barcode=request.form.get('barcode') or None,
                name=request.form.get('name'),
                description=request.form.get('description'),
                category_id=request.form.get('category_id') or None,
                unit=request.form.get('unit', 'Cái'),
                cost_price=float(request.form.get('cost_price', 0)),
                sale_price=float(request.form.get('sale_price', 0)),
                wholesale_price=float(request.form.get('wholesale_price', 0)),
                vip_price=float(request.form.get('vip_price', 0)),
                stock_quantity=int(request.form.get('stock_quantity', 0)),
                min_stock=int(request.form.get('min_stock', 10)),
                is_active=request.form.get('is_active') == 'on'
            )
            
            # Handle image upload
            if 'image' in request.files:
                file = request.files['image']
                if file.filename:
                    filename = save_uploaded_file(
                        file, 
                        current_app.config['UPLOAD_FOLDER'],
                        current_app.config['ALLOWED_EXTENSIONS']
                    )
                    if filename:
                        product.image = filename
            
            db.session.add(product)
            db.session.commit()
            
            log_activity('Thêm sản phẩm mới', 'product', product.id, f'Mã: {product.code}')
            flash('Thêm sản phẩm thành công!', 'success')
            return redirect(url_for('products.index'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Lỗi: {str(e)}', 'danger')
    
    categories = Category.query.filter_by(is_active=True).all()
    return render_template('products/create.html', categories=categories)

@products_bp.route('/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@permission_required('products')
def edit(id):
    product = Product.query.get_or_404(id)
    
    if request.method == 'POST':
        try:
            product.code = request.form.get('code')
            product.barcode = request.form.get('barcode') or None
            product.name = request.form.get('name')
            product.description = request.form.get('description')
            product.category_id = request.form.get('category_id') or None
            product.unit = request.form.get('unit', 'Cái')
            product.cost_price = float(request.form.get('cost_price', 0))
            product.sale_price = float(request.form.get('sale_price', 0))
            product.wholesale_price = float(request.form.get('wholesale_price', 0))
            product.vip_price = float(request.form.get('vip_price', 0))
            product.min_stock = int(request.form.get('min_stock', 10))
            product.is_active = request.form.get('is_active') == 'on'
            
            # Handle image upload
            if 'image' in request.files:
                file = request.files['image']
                if file.filename:
                    # Delete old image
                    if product.image:
                        old_path = os.path.join(current_app.config['UPLOAD_FOLDER'], product.image)
                        if os.path.exists(old_path):
                            os.remove(old_path)
                    
                    filename = save_uploaded_file(
                        file, 
                        current_app.config['UPLOAD_FOLDER'],
                        current_app.config['ALLOWED_EXTENSIONS']
                    )
                    if filename:
                        product.image = filename
            
            db.session.commit()
            
            log_activity('Cập nhật sản phẩm', 'product', product.id, f'Mã: {product.code}')
            flash('Cập nhật sản phẩm thành công!', 'success')
            return redirect(url_for('products.index'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Lỗi: {str(e)}', 'danger')
    
    categories = Category.query.filter_by(is_active=True).all()
    return render_template('products/edit.html', product=product, categories=categories)

@products_bp.route('/delete/<int:id>', methods=['POST'])
@login_required
@permission_required('products')
def delete(id):
    product = Product.query.get_or_404(id)
    
    # Check if product has orders
    if product.order_items.count() > 0:
        flash('Không thể xóa sản phẩm đã có đơn hàng. Hãy ẩn sản phẩm thay vì xóa.', 'warning')
        return redirect(url_for('products.index'))
    
    try:
        # Delete image
        if product.image:
            image_path = os.path.join(current_app.config['UPLOAD_FOLDER'], product.image)
            if os.path.exists(image_path):
                os.remove(image_path)
        
        log_activity('Xóa sản phẩm', 'product', product.id, f'Mã: {product.code}')
        db.session.delete(product)
        db.session.commit()
        flash('Xóa sản phẩm thành công!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Lỗi: {str(e)}', 'danger')
    
    return redirect(url_for('products.index'))

@products_bp.route('/toggle/<int:id>')
@login_required
@permission_required('products')
def toggle(id):
    product = Product.query.get_or_404(id)
    product.is_active = not product.is_active
    db.session.commit()
    
    status = 'kích hoạt' if product.is_active else 'ẩn'
    log_activity(f'Thay đổi trạng thái sản phẩm ({status})', 'product', product.id)
    flash(f'Đã {status} sản phẩm {product.name}', 'success')
    
    return redirect(url_for('products.index'))

@products_bp.route('/view/<int:id>')
@login_required
def view(id):
    product = Product.query.get_or_404(id)
    return render_template('products/view.html', product=product)

# ==================== CATEGORIES ====================
@products_bp.route('/categories')
@login_required
@permission_required('products')
def categories():
    categories = Category.query.order_by(Category.name).all()
    return render_template('products/categories.html', categories=categories)

@products_bp.route('/categories/create', methods=['POST'])
@login_required
@permission_required('products')
def create_category():
    try:
        category = Category(
            name=request.form.get('name'),
            description=request.form.get('description'),
            parent_id=request.form.get('parent_id') or None
        )
        db.session.add(category)
        db.session.commit()
        
        log_activity('Thêm danh mục sản phẩm', 'category', category.id)
        flash('Thêm danh mục thành công!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Lỗi: {str(e)}', 'danger')
    
    return redirect(url_for('products.categories'))

@products_bp.route('/categories/edit/<int:id>', methods=['POST'])
@login_required
@permission_required('products')
def edit_category(id):
    category = Category.query.get_or_404(id)
    
    try:
        category.name = request.form.get('name')
        category.description = request.form.get('description')
        category.parent_id = request.form.get('parent_id') or None
        category.is_active = request.form.get('is_active') == 'on'
        
        db.session.commit()
        log_activity('Cập nhật danh mục sản phẩm', 'category', category.id)
        flash('Cập nhật danh mục thành công!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Lỗi: {str(e)}', 'danger')
    
    return redirect(url_for('products.categories'))

@products_bp.route('/categories/delete/<int:id>', methods=['POST'])
@login_required
@permission_required('products')
def delete_category(id):
    category = Category.query.get_or_404(id)
    
    if category.products.count() > 0:
        flash('Không thể xóa danh mục có sản phẩm. Hãy chuyển sản phẩm sang danh mục khác trước.', 'warning')
        return redirect(url_for('products.categories'))
    
    try:
        log_activity('Xóa danh mục sản phẩm', 'category', category.id)
        db.session.delete(category)
        db.session.commit()
        flash('Xóa danh mục thành công!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Lỗi: {str(e)}', 'danger')
    
    return redirect(url_for('products.categories'))
