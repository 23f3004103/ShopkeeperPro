from zoneinfo import ZoneInfo
from . import db, login_manager
from flask_login import UserMixin
from datetime import datetime, timezone, date
from zoneinfo import ZoneInfo
from config import TIMEZONE
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy.orm import relationship
from decimal import Decimal
from qrcode import QRCode
import io
import base64

def utcnow():
    # return datetime.now(timezone.utc)
    return datetime.now(ZoneInfo(TIMEZONE))

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(16), default="clerk", nullable=False)
    full_name = db.Column(db.String(100))
    phone = db.Column(db.String(20))
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    last_login = db.Column(db.DateTime)
    theme_preference = db.Column(db.String(10), default="light")
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    # Relationships
    sales = relationship("Sale", backref="creator", lazy="dynamic")
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def is_owner(self):
        return self.role == "owner"
    
    def is_manager(self):
        return self.role in ["owner", "manager"]
    
    def can_edit_cost(self):
        return self.role in ["owner", "manager"]
    
    def can_manage_users(self):
        return self.role == "owner"
    
    def __repr__(self):
        return f'<User {self.username}>'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

class Customer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    email = db.Column(db.String(120))
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    city = db.Column(db.String(100))
    postal_code = db.Column(db.String(20))
    tax_number = db.Column(db.String(50))
    credit_limit = db.Column(db.Numeric(12,2), default=0)
    notes = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)
    
    # Relationships
    sales = relationship("Sale", backref="customer_obj", lazy="dynamic")
    credit_account = relationship("CreditAccount", backref="customer_obj", uselist=False)
    
    @property
    def total_purchases(self):
        return db.session.query(db.func.coalesce(db.func.sum(Sale.total), 0)).filter(
            Sale.customer_name == self.name
        ).scalar() or 0
    
    @property
    def purchase_count(self):
        return Sale.query.filter_by(customer_name=self.name).count()
    
    def __repr__(self):
        return f'<Customer {self.name}>'

class Supplier(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    contact_person = db.Column(db.String(100))
    email = db.Column(db.String(120))
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    city = db.Column(db.String(100))
    postal_code = db.Column(db.String(20))
    tax_number = db.Column(db.String(50))
    payment_terms = db.Column(db.String(100))
    notes = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)
    
    # Relationships
    items = relationship("Item", backref="supplier_obj", lazy="dynamic")
    
    @property
    def total_items(self):
        return self.items.count()
    
    def __repr__(self):
        return f'<Supplier {self.name}>'

class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text)
    parent_id = db.Column(db.Integer, db.ForeignKey('category.id'))
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    
    # Self-referential relationship
    children = relationship("Category", backref=db.backref('parent', remote_side=[id]))
    items = relationship("Item", backref="category_obj", lazy="dynamic")
    
    def __repr__(self):
        return f'<Category {self.name}>'

class Item(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sku = db.Column(db.String(64), unique=True, nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False, index=True)
    description = db.Column(db.Text)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'))
    category = db.Column(db.String(100))  # Keep for backward compatibility
    unit = db.Column(db.String(32), default="pcs")
    cost_price = db.Column(db.Numeric(12,2), default=0)
    sale_price = db.Column(db.Numeric(12,2), default=0)
    tax_rate = db.Column(db.Numeric(5,2), default=0)
    stock_qty = db.Column(db.Numeric(12,2), default=0)
    min_qty = db.Column(db.Numeric(12,2), default=0)
    max_qty = db.Column(db.Numeric(12,2))
    reorder_point = db.Column(db.Numeric(12,2))
    expiry_date = db.Column(db.Date)
    supplier_id = db.Column(db.Integer, db.ForeignKey('supplier.id'))
    supplier = db.Column(db.String(200))  # Keep for backward compatibility
    barcode = db.Column(db.String(100))
    location = db.Column(db.String(100))  # Storage location
    notes = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    # Relationships
    movements = relationship("StockMovement", backref="item", lazy="dynamic")
    sale_items = relationship("SaleItem", backref="item", lazy="dynamic")
    
    @property
    def stock_value(self):
        return float(self.stock_qty or 0) * float(self.cost_price or 0)
    
    @property
    def is_low_stock(self):
        return (self.stock_qty or 0) <= (self.min_qty or 0)
    
    @property
    def is_expired(self):
        if not self.expiry_date:
            return False
        return self.expiry_date < date.today()
    
    @property
    def days_until_expiry(self):
        if not self.expiry_date:
            return None
        delta = self.expiry_date - date.today()
        return delta.days
    
    def generate_qr_code(self):
        """Generate QR code for the item containing basic info"""
        qr_data = {
            'type': 'item',
            'sku': self.sku,
            'name': self.name,
            'price': str(self.sale_price),
            'stock': str(self.stock_qty)
        }
        
        qr = QRCode(version=1, box_size=10, border=5)
        qr.add_data(str(qr_data))
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        buf.seek(0)
        
        return base64.b64encode(buf.getvalue()).decode()
    
    def __repr__(self):
        return f'<Item {self.sku}: {self.name}>'

class StockMovement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("item.id"), nullable=False, index=True)
    type = db.Column(db.String(16), nullable=False)  # purchase|adjustment|sale|return
    qty_change = db.Column(db.Numeric(12,2), nullable=False)
    unit_cost = db.Column(db.Numeric(12,2), default=0)
    reason = db.Column(db.String(200))
    reference_no = db.Column(db.String(100))  # Invoice, PO number etc
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)
    
    user = relationship("User", backref="stock_movements")
    
    def __repr__(self):
        return f'<StockMovement {self.type}: {self.qty_change}>'

class Sale(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    invoice_no = db.Column(db.String(32), unique=True, nullable=False, index=True)
    customer_name = db.Column(db.String(200))
    customer_id = db.Column(db.Integer, db.ForeignKey('customer.id'))
    payment_method = db.Column(db.String(16), nullable=False)  # cash|online|credit|card
    subtotal = db.Column(db.Numeric(12,2), default=0)
    tax = db.Column(db.Numeric(12,2), default=0)
    discount = db.Column(db.Numeric(12,2), default=0)
    total = db.Column(db.Numeric(12,2), default=0)
    paid_amount = db.Column(db.Numeric(12,2), default=0)
    change_due = db.Column(db.Numeric(12,2), default=0)
    status = db.Column(db.String(16), default="completed")  # completed|pending|cancelled
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))

    # Relationships
    items = relationship("SaleItem", backref="sale", cascade="all, delete-orphan")
    online_payment = relationship("OnlinePayment", backref="sale", uselist=False)
    credit_txn = relationship("CreditTxn", backref="sale", uselist=False)
    
    def generate_qr_code(self):
        """Generate QR code for the receipt"""
        qr_data = {
            'type': 'receipt',
            'invoice': self.invoice_no,
            'total': str(self.total),
            'date': self.created_at.isoformat(),
            'customer': self.customer_name or 'Walk-in'
        }
        
        qr = QRCode(version=1, box_size=10, border=5)
        qr.add_data(str(qr_data))
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        buf.seek(0)
        
        return base64.b64encode(buf.getvalue()).decode()
    
    def __repr__(self):
        return f'<Sale {self.invoice_no}>'

class SaleItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey("sale.id"), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey("item.id"), nullable=False)
    qty = db.Column(db.Numeric(12,2), nullable=False)
    unit_price = db.Column(db.Numeric(12,2), nullable=False)
    tax_rate = db.Column(db.Numeric(5,2), default=0)
    discount = db.Column(db.Numeric(12,2), default=0)
    line_total = db.Column(db.Numeric(12,2), nullable=False)
    
    def __repr__(self):
        return f'<SaleItem {self.qty} x {self.unit_price}>'

class CreditAccount(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_name = db.Column(db.String(200), nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey('customer.id'))
    phone = db.Column(db.String(32))
    email = db.Column(db.String(200))
    credit_limit = db.Column(db.Numeric(12,2), default=0)
    outstanding = db.Column(db.Numeric(12,2), default=0)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    # Relationships
    txns = relationship("CreditTxn", backref="account", cascade="all, delete-orphan")
    
    @property
    def available_credit(self):
        return float(self.credit_limit or 0) - float(self.outstanding or 0)
    
    @property
    def is_over_limit(self):
        return float(self.outstanding or 0) > float(self.credit_limit or 0)
    
    def __repr__(self):
        return f'<CreditAccount {self.customer_name}>'

class CreditTxn(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    account_id = db.Column(db.Integer, db.ForeignKey("credit_account.id"), nullable=False)
    sale_id = db.Column(db.Integer, db.ForeignKey("sale.id"))
    type = db.Column(db.String(16), nullable=False)  # debit|payment|adjustment
    amount = db.Column(db.Numeric(12,2), nullable=False)
    notes = db.Column(db.String(200))
    reference_no = db.Column(db.String(100))
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    at = db.Column(db.DateTime, default=utcnow, nullable=False)
    
    user = relationship("User", backref="credit_transactions")
    
    def __repr__(self):
        return f'<CreditTxn {self.type}: {self.amount}>'

class OnlinePayment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey("sale.id"), nullable=False)
    provider = db.Column(db.String(64))  # eSewa, Khalti, Bank Transfer etc
    reference = db.Column(db.String(128))
    transaction_id = db.Column(db.String(128))
    amount = db.Column(db.Numeric(12,2), nullable=False)
    status = db.Column(db.String(16), default="captured")  # captured|pending|failed
    fee = db.Column(db.Numeric(12,2), default=0)
    at = db.Column(db.DateTime, default=utcnow, nullable=False)
    
    def __repr__(self):
        return f'<OnlinePayment {self.provider}: {self.amount}>'

class Alert(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(32), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.String(500), nullable=False)
    severity = db.Column(db.String(16), default="info")  # info|warning|danger|success
    item_id = db.Column(db.Integer, db.ForeignKey("item.id"))
    account_id = db.Column(db.Integer, db.ForeignKey("credit_account.id"))
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    due_date = db.Column(db.Date)
    is_resolved = db.Column(db.Boolean, default=False)
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)
    resolved_at = db.Column(db.DateTime)
    resolved_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    
    # Relationships
    item = relationship("Item", backref="alerts")
    account = relationship("CreditAccount", backref="alerts")
    user = relationship("User", foreign_keys=[user_id], backref="user_alerts")
    resolver = relationship("User", foreign_keys=[resolved_by], backref="resolved_alerts")
    
    def __repr__(self):
        return f'<Alert {self.type}: {self.title}>'

class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    action = db.Column(db.String(100), nullable=False)
    table_name = db.Column(db.String(50))
    record_id = db.Column(db.Integer)
    old_values = db.Column(db.Text)  # JSON
    new_values = db.Column(db.Text)  # JSON
    ip_address = db.Column(db.String(45))
    user_agent = db.Column(db.String(500))
    at = db.Column(db.DateTime, default=utcnow, nullable=False)
    
    user = relationship("User", backref="audit_logs")
    
    def __repr__(self):
        return f'<AuditLog {self.action} by {self.user_id}>'

class SystemSetting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), unique=True, nullable=False)
    value = db.Column(db.Text)
    description = db.Column(db.Text)
    data_type = db.Column(db.String(20), default="string")  # string|integer|boolean|json
    is_public = db.Column(db.Boolean, default=False)  # Can be accessed by non-admin users
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)
    
    @staticmethod
    def get_setting(key, default=None):
        setting = SystemSetting.query.filter_by(key=key).first()
        if not setting:
            return default
        
        if setting.data_type == "boolean":
            return setting.value.lower() in ("true", "1", "yes")
        elif setting.data_type == "integer":
            try:
                return int(setting.value)
            except (ValueError, TypeError):
                return default
        elif setting.data_type == "json":
            import json
            try:
                return json.loads(setting.value)
            except (ValueError, TypeError):
                return default
        else:
            return setting.value
    
    @staticmethod
    def set_setting(key, value, description=None, data_type="string"):
        setting = SystemSetting.query.filter_by(key=key).first()
        if not setting:
            setting = SystemSetting()
            setting.key = key
            db.session.add(setting)
        
        if data_type == "json":
            import json
            setting.value = json.dumps(value)
        else:
            setting.value = str(value)
            
        setting.data_type = data_type
        if description:
            setting.description = description
        
        db.session.commit()
        return setting
    
    def __repr__(self):
        return f'<SystemSetting {self.key}>'
