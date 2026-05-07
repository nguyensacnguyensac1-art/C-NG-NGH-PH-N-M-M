from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import enum

db = SQLAlchemy()

# ==================== ENUMS ====================
class UserRole(enum.Enum):
    ADMIN = 'admin'
    MANAGER = 'manager'
    SALES = 'sales'
    WAREHOUSE = 'warehouse'

class OrderStatus(enum.Enum):
    PENDING = 'pending'
    PAID = 'paid'
    CANCELLED = 'cancelled'

class PaymentMethod(enum.Enum):
    CASH = 'cash'
    TRANSFER = 'transfer'
    DEBT = 'debt'

class CustomerType(enum.Enum):
    REGULAR = 'regular'
    LOYAL = 'loyal'
    VIP = 'vip'

class TransactionType(enum.Enum):
    INCOME = 'income'
    EXPENSE = 'expense'

class StockMovementType(enum.Enum):
    IMPORT = 'import'
    EXPORT = 'export'
    ADJUSTMENT = 'adjustment'

# ==================== USER MODEL ====================
class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20))
    role = db.Column(db.Enum(UserRole), default=UserRole.SALES)
    is_active = db.Column(db.Boolean, default=True)
    avatar = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    
    # Relationships
    orders = db.relationship('Order', backref='cashier', lazy='dynamic')
    activity_logs = db.relationship('ActivityLog', backref='user', lazy='dynamic')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def get_role_display(self):
        role_names = {
            UserRole.ADMIN: 'Quản trị viên',
            UserRole.MANAGER: 'Quản lý',
            UserRole.SALES: 'Nhân viên bán hàng',
            UserRole.WAREHOUSE: 'Quản lý kho'
        }
        return role_names.get(self.role, 'Không xác định')
    
    def has_permission(self, permission):
        permissions = {
            UserRole.ADMIN: ['all'],
            UserRole.MANAGER: ['products', 'orders', 'customers', 'reports', 'inventory', 'transactions'],
            UserRole.SALES: ['products_view', 'orders', 'customers'],
            UserRole.WAREHOUSE: ['products', 'inventory']
        }
        user_perms = permissions.get(self.role, [])
        return 'all' in user_perms or permission in user_perms

# ==================== CATEGORY MODEL ====================
class Category(db.Model):
    __tablename__ = 'categories'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    parent_id = db.Column(db.Integer, db.ForeignKey('categories.id'))
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    products = db.relationship('Product', backref='category', lazy='dynamic')
    children = db.relationship('Category', backref=db.backref('parent', remote_side=[id]))

# ==================== PRODUCT MODEL ====================
class Product(db.Model):
    __tablename__ = 'products'
    
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(50), unique=True, nullable=False)
    barcode = db.Column(db.String(100), unique=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'))
    unit = db.Column(db.String(50), default='Cái')
    cost_price = db.Column(db.Float, default=0)  # Giá nhập
    sale_price = db.Column(db.Float, default=0)  # Giá bán
    wholesale_price = db.Column(db.Float, default=0)  # Giá sỉ
    vip_price = db.Column(db.Float, default=0)  # Giá VIP
    stock_quantity = db.Column(db.Integer, default=0)
    min_stock = db.Column(db.Integer, default=10)  # Cảnh báo tồn kho thấp
    image = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    variants = db.relationship('ProductVariant', backref='product', lazy='dynamic', cascade='all, delete-orphan')
    order_items = db.relationship('OrderItem', backref='product', lazy='dynamic')
    stock_movements = db.relationship('StockMovement', backref='product', lazy='dynamic')
    
    def get_price_for_customer(self, customer_type):
        if customer_type == CustomerType.VIP and self.vip_price > 0:
            return self.vip_price
        elif customer_type == CustomerType.LOYAL and self.wholesale_price > 0:
            return self.wholesale_price
        return self.sale_price
    
    def is_low_stock(self):
        return self.stock_quantity <= self.min_stock

# ==================== PRODUCT VARIANT MODEL ====================
class ProductVariant(db.Model):
    __tablename__ = 'product_variants'
    
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)  # e.g., "Size M - Màu Đỏ"
    sku = db.Column(db.String(50), unique=True)
    size = db.Column(db.String(20))
    color = db.Column(db.String(50))
    additional_price = db.Column(db.Float, default=0)  # Giá cộng thêm
    stock_quantity = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)

# ==================== CUSTOMER MODEL ====================
class Customer(db.Model):
    __tablename__ = 'customers'
    
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(50), unique=True)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), unique=True)
    email = db.Column(db.String(120))
    address = db.Column(db.Text)
    customer_type = db.Column(db.Enum(CustomerType), default=CustomerType.REGULAR)
    points = db.Column(db.Integer, default=0)  # Điểm tích lũy
    total_spent = db.Column(db.Float, default=0)  # Tổng chi tiêu
    debt_amount = db.Column(db.Float, default=0)  # Công nợ
    note = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    orders = db.relationship('Order', backref='customer', lazy='dynamic')
    debt_payments = db.relationship('DebtPayment', backref='customer', lazy='dynamic')
    
    def get_type_display(self):
        type_names = {
            CustomerType.REGULAR: 'Khách thường',
            CustomerType.LOYAL: 'Khách thân thiết',
            CustomerType.VIP: 'Khách VIP'
        }
        return type_names.get(self.customer_type, 'Không xác định')
    
    def get_discount_rate(self):
        discount_rates = {
            CustomerType.REGULAR: 0,
            CustomerType.LOYAL: 5,
            CustomerType.VIP: 10
        }
        return discount_rates.get(self.customer_type, 0)

# ==================== ORDER MODEL ====================
class Order(db.Model):
    __tablename__ = 'orders'
    
    id = db.Column(db.Integer, primary_key=True)
    order_code = db.Column(db.String(50), unique=True, nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey('customers.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    subtotal = db.Column(db.Float, default=0)  # Tổng tiền hàng
    discount_amount = db.Column(db.Float, default=0)  # Giảm giá
    discount_percent = db.Column(db.Float, default=0)  # % giảm giá
    tax_amount = db.Column(db.Float, default=0)  # Thuế
    total_amount = db.Column(db.Float, default=0)  # Tổng thanh toán
    paid_amount = db.Column(db.Float, default=0)  # Đã thanh toán
    debt_amount = db.Column(db.Float, default=0)  # Công nợ
    
    payment_method = db.Column(db.Enum(PaymentMethod), default=PaymentMethod.CASH)
    status = db.Column(db.Enum(OrderStatus), default=OrderStatus.PENDING)
    note = db.Column(db.Text)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    items = db.relationship('OrderItem', backref='order', lazy='dynamic', cascade='all, delete-orphan')
    
    def get_status_display(self):
        status_names = {
            OrderStatus.PENDING: 'Đang xử lý',
            OrderStatus.PAID: 'Đã thanh toán',
            OrderStatus.CANCELLED: 'Đã hủy'
        }
        return status_names.get(self.status, 'Không xác định')
    
    def get_payment_display(self):
        payment_names = {
            PaymentMethod.CASH: 'Tiền mặt',
            PaymentMethod.TRANSFER: 'Chuyển khoản',
            PaymentMethod.DEBT: 'Công nợ'
        }
        return payment_names.get(self.payment_method, 'Không xác định')
    
    def calculate_total(self):
        self.subtotal = sum(item.subtotal for item in self.items)
        discount = self.discount_amount + (self.subtotal * self.discount_percent / 100)
        self.total_amount = self.subtotal - discount + self.tax_amount
        self.debt_amount = self.total_amount - self.paid_amount

# ==================== ORDER ITEM MODEL ====================
class OrderItem(db.Model):
    __tablename__ = 'order_items'
    
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False)
    variant_id = db.Column(db.Integer, db.ForeignKey('product_variants.id'))
    
    product_name = db.Column(db.String(200))  # Lưu tên sản phẩm tại thời điểm bán
    quantity = db.Column(db.Integer, default=1)
    unit_price = db.Column(db.Float, default=0)  # Giá bán
    cost_price = db.Column(db.Float, default=0)  # Giá vốn (để tính lợi nhuận)
    discount = db.Column(db.Float, default=0)
    subtotal = db.Column(db.Float, default=0)
    
    def calculate_subtotal(self):
        self.subtotal = (self.unit_price * self.quantity) - self.discount

# ==================== STOCK MOVEMENT MODEL ====================
class StockMovement(db.Model):
    __tablename__ = 'stock_movements'
    
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False)
    variant_id = db.Column(db.Integer, db.ForeignKey('product_variants.id'))
    movement_type = db.Column(db.Enum(StockMovementType), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    quantity_before = db.Column(db.Integer, default=0)
    quantity_after = db.Column(db.Integer, default=0)
    unit_price = db.Column(db.Float, default=0)  # Giá nhập (nếu là nhập kho)
    reference_code = db.Column(db.String(50))  # Mã phiếu nhập/xuất
    note = db.Column(db.Text)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    user = db.relationship('User')
    
    def get_type_display(self):
        type_names = {
            StockMovementType.IMPORT: 'Nhập kho',
            StockMovementType.EXPORT: 'Xuất kho',
            StockMovementType.ADJUSTMENT: 'Điều chỉnh'
        }
        return type_names.get(self.movement_type, 'Không xác định')

# ==================== DEBT PAYMENT MODEL ====================
class DebtPayment(db.Model):
    __tablename__ = 'debt_payments'
    
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('customers.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    payment_method = db.Column(db.Enum(PaymentMethod), default=PaymentMethod.CASH)
    note = db.Column(db.Text)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    user = db.relationship('User')

# ==================== TRANSACTION MODEL (Thu/Chi) ====================
class Transaction(db.Model):
    __tablename__ = 'transactions'
    
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(50), unique=True)
    transaction_type = db.Column(db.Enum(TransactionType), nullable=False)
    category = db.Column(db.String(100))  # Loại thu/chi: Bán hàng, Nhập hàng, Tiền điện, etc.
    amount = db.Column(db.Float, nullable=False)
    description = db.Column(db.Text)
    reference_id = db.Column(db.Integer)  # ID đơn hàng hoặc phiếu nhập
    reference_type = db.Column(db.String(50))  # 'order', 'stock_import', etc.
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    user = db.relationship('User')
    
    def get_type_display(self):
        return 'Thu' if self.transaction_type == TransactionType.INCOME else 'Chi'

# ==================== ACTIVITY LOG MODEL ====================
class ActivityLog(db.Model):
    __tablename__ = 'activity_logs'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    action = db.Column(db.String(100), nullable=False)
    entity_type = db.Column(db.String(50))  # 'order', 'product', 'customer', etc.
    entity_id = db.Column(db.Integer)
    details = db.Column(db.Text)
    ip_address = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# ==================== STORE SETTINGS MODEL ====================
class StoreSetting(db.Model):
    __tablename__ = 'store_settings'
    
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), unique=True, nullable=False)
    value = db.Column(db.Text)
    description = db.Column(db.String(255))
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

# ==================== NOTIFICATION MODEL ====================
class Notification(db.Model):
    __tablename__ = 'notifications'
    
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text)
    notification_type = db.Column(db.String(50))  # 'low_stock', 'debt', 'system'
    is_read = db.Column(db.Boolean, default=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))  # NULL = all users
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    user = db.relationship('User')
