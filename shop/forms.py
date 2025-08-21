from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import (
    StringField, PasswordField, SubmitField, DecimalField, SelectField, 
    TextAreaField, DateField, BooleanField, IntegerField, EmailField,
    HiddenField, FloatField
)
from wtforms.validators import (
    DataRequired, Length, NumberRange, Optional, Email, EqualTo, ValidationError
)
from .models import User, Item, Customer, Supplier, Category

class LoginForm(FlaskForm):
    username = StringField("Username", validators=[DataRequired(), Length(max=64)])
    password = PasswordField("Password", validators=[DataRequired()])
    remember = BooleanField("Remember Me")
    submit = SubmitField("Login")

class ChangePasswordForm(FlaskForm):
    current_password = PasswordField("Current Password", validators=[DataRequired()])
    new_password = PasswordField("New Password", validators=[
        DataRequired(), 
        Length(min=6, message="Password must be at least 6 characters long")
    ])
    confirm_password = PasswordField("Confirm New Password", validators=[
        DataRequired(), 
        EqualTo('new_password', message="Passwords must match")
    ])
    submit = SubmitField("Change Password")

class ProfileForm(FlaskForm):
    full_name = StringField("Full Name", validators=[Optional(), Length(max=100)])
    email = EmailField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    phone = StringField("Phone", validators=[Optional(), Length(max=20)])
    theme_preference = SelectField("Theme", choices=[
        ('light', 'Light'),
        ('dark', 'Dark')
    ], default='light')
    submit = SubmitField("Update Profile")

class ItemForm(FlaskForm):
    sku = StringField("SKU", validators=[DataRequired(), Length(max=64)])
    name = StringField("Name", validators=[DataRequired(), Length(max=200)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=500)])
    category_id = SelectField("Category", coerce=int, default=0)
    category = StringField("Category (Manual)", validators=[Optional(), Length(max=100)])
    unit = StringField("Unit", validators=[Optional(), Length(max=32)], default="pcs")
    cost_price = DecimalField("Cost Price", places=2, validators=[Optional(), NumberRange(min=0)])
    sale_price = DecimalField("Sale Price", places=2, validators=[Optional(), NumberRange(min=0)])
    tax_rate = DecimalField("Tax Rate (%)", places=2, validators=[Optional(), NumberRange(min=0, max=100)])
    stock_qty = DecimalField("Stock Quantity", places=2, validators=[Optional(), NumberRange(min=0)])
    min_qty = DecimalField("Minimum Quantity", places=2, validators=[Optional(), NumberRange(min=0)])
    max_qty = DecimalField("Maximum Quantity", places=2, validators=[Optional(), NumberRange(min=0)])
    reorder_point = DecimalField("Reorder Point", places=2, validators=[Optional(), NumberRange(min=0)])
    expiry_date = DateField("Expiry Date", validators=[Optional()])
    supplier_id = SelectField("Supplier", coerce=int, default=0)
    supplier = StringField("Supplier (Manual)", validators=[Optional(), Length(max=200)])
    barcode = StringField("Barcode", validators=[Optional(), Length(max=100)])
    location = StringField("Storage Location", validators=[Optional(), Length(max=100)])
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=500)])
    submit = SubmitField("Save")

class ImportForm(FlaskForm):
    file = FileField("CSV File", validators=[
        DataRequired(),
        FileAllowed(['csv'], 'CSV files only!')
    ])
    submit = SubmitField("Import")

class CategoryForm(FlaskForm):
    name = StringField("Category Name", validators=[DataRequired(), Length(max=100)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=500)])
    parent_id = SelectField("Parent Category", coerce=int, default=0)
    submit = SubmitField("Save")

class CustomerForm(FlaskForm):
    name = StringField("Customer Name", validators=[DataRequired(), Length(max=200)])
    email = EmailField("Email", validators=[Optional(), Email(), Length(max=120)])
    phone = StringField("Phone", validators=[Optional(), Length(max=20)])
    address = TextAreaField("Address", validators=[Optional(), Length(max=500)])
    city = StringField("City", validators=[Optional(), Length(max=100)])
    postal_code = StringField("Postal Code", validators=[Optional(), Length(max=20)])
    tax_number = StringField("Tax Number", validators=[Optional(), Length(max=50)])
    credit_limit = DecimalField("Credit Limit", places=2, validators=[Optional(), NumberRange(min=0)])
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=500)])
    submit = SubmitField("Save")

class SupplierForm(FlaskForm):
    name = StringField("Supplier Name", validators=[DataRequired(), Length(max=200)])
    contact_person = StringField("Contact Person", validators=[Optional(), Length(max=100)])
    email = EmailField("Email", validators=[Optional(), Email(), Length(max=120)])
    phone = StringField("Phone", validators=[Optional(), Length(max=20)])
    address = TextAreaField("Address", validators=[Optional(), Length(max=500)])
    city = StringField("City", validators=[Optional(), Length(max=100)])
    postal_code = StringField("Postal Code", validators=[Optional(), Length(max=20)])
    tax_number = StringField("Tax Number", validators=[Optional(), Length(max=50)])
    payment_terms = StringField("Payment Terms", validators=[Optional(), Length(max=100)])
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=500)])
    submit = SubmitField("Save")

class QuickSaleForm(FlaskForm):
    sku = StringField("Item SKU", validators=[DataRequired(), Length(max=64)])
    qty = DecimalField("Quantity", places=2, validators=[DataRequired(), NumberRange(min=0.01)], default=1)
    payment_method = SelectField("Payment Method", choices=[
        ('cash', 'Cash'),
        ('online', 'Online'),
        ('credit', 'Credit')
    ], default='cash')
    paid_amount = DecimalField("Paid Amount", places=2, validators=[Optional(), NumberRange(min=0)])
    submit = SubmitField("Complete Sale")

class CreditAccountForm(FlaskForm):
    customer_name = StringField("Customer Name", validators=[DataRequired(), Length(max=200)])
    customer_id = SelectField("Link to Customer", coerce=int, default=0)
    phone = StringField("Phone", validators=[Optional(), Length(max=20)])
    email = EmailField("Email", validators=[Optional(), Email(), Length(max=120)])
    credit_limit = DecimalField("Credit Limit", places=2, validators=[Optional(), NumberRange(min=0)], default=0)
    submit = SubmitField("Save")

class CreditPaymentForm(FlaskForm):
    amount = DecimalField("Payment Amount", places=2, validators=[DataRequired(), NumberRange(min=0.01)])
    notes = StringField("Notes", validators=[Optional(), Length(max=200)], default="Payment received")
    reference = StringField("Reference No.", validators=[Optional(), Length(max=100)])
    submit = SubmitField("Record Payment")

class AlertForm(FlaskForm):
    title = StringField("Alert Title", validators=[DataRequired(), Length(max=200)])
    message = TextAreaField("Message", validators=[DataRequired(), Length(max=500)])
    severity = SelectField("Severity", choices=[
        ('info', 'Info'),
        ('warning', 'Warning'),
        ('danger', 'Critical')
    ], default='info')
    due_date = DateField("Due Date", validators=[Optional()])
    submit = SubmitField("Create Alert")

class UserForm(FlaskForm):
    username = StringField("Username", validators=[DataRequired(), Length(max=64)])
    email = EmailField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    full_name = StringField("Full Name", validators=[Optional(), Length(max=100)])
    phone = StringField("Phone", validators=[Optional(), Length(max=20)])
    role = SelectField("Role", choices=[
        ('clerk', 'Clerk'),
        ('manager', 'Manager'),
        ('owner', 'Owner')
    ], default='clerk')
    is_active = BooleanField("Active", default=True)
    password = PasswordField("Password", validators=[
        DataRequired(), 
        Length(min=6, message="Password must be at least 6 characters long")
    ])
    confirm_password = PasswordField("Confirm Password", validators=[
        DataRequired(), 
        EqualTo('password', message="Passwords must match")
    ])
    submit = SubmitField("Save")

class EditUserForm(FlaskForm):
    username = StringField("Username", validators=[DataRequired(), Length(max=64)])
    email = EmailField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    full_name = StringField("Full Name", validators=[Optional(), Length(max=100)])
    phone = StringField("Phone", validators=[Optional(), Length(max=20)])
    role = SelectField("Role", choices=[
        ('clerk', 'Clerk'),
        ('manager', 'Manager'),
        ('owner', 'Owner')
    ], default='clerk')
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Update")

class SystemSettingsForm(FlaskForm):
    shop_name = StringField("Shop Name", validators=[Optional(), Length(max=200)])
    shop_address = TextAreaField("Shop Address", validators=[Optional(), Length(max=500)])
    shop_phone = StringField("Shop Phone", validators=[Optional(), Length(max=20)])
    shop_email = EmailField("Shop Email", validators=[Optional(), Email(), Length(max=120)])
    tax_number = StringField("Tax Number", validators=[Optional(), Length(max=50)])
    currency_symbol = StringField("Currency Symbol", validators=[Optional(), Length(max=5)], default="Rs")
    timezone = StringField("Timezone", validators=[Optional(), Length(max=50)])
    date_format = SelectField("Date Format", choices=[
        ('%Y-%m-%d', 'YYYY-MM-DD'),
        ('%d/%m/%Y', 'DD/MM/YYYY'),
        ('%m/%d/%Y', 'MM/DD/YYYY')
    ], default='%Y-%m-%d')
    low_stock_threshold = IntegerField("Low Stock Alert Threshold", validators=[Optional(), NumberRange(min=0)])
    backup_enabled = BooleanField("Enable Automatic Backups")
    backup_interval = IntegerField("Backup Interval (hours)", validators=[Optional(), NumberRange(min=1, max=168)])
    submit = SubmitField("Save Settings")

class SearchForm(FlaskForm):
    query = StringField("Search", validators=[Optional(), Length(max=200)])
    submit = SubmitField("Search")

class StockAdjustmentForm(FlaskForm):
    adjustment_type = SelectField("Type", choices=[
        ('adjustment', 'Manual Adjustment'),
        ('purchase', 'Purchase'),
        ('return', 'Return'),
        ('damage', 'Damage/Loss')
    ], default='adjustment')
    quantity = DecimalField("Quantity", places=2, validators=[DataRequired()])
    unit_cost = DecimalField("Unit Cost", places=2, validators=[Optional(), NumberRange(min=0)])
    reason = StringField("Reason", validators=[DataRequired(), Length(max=200)])
    reference_no = StringField("Reference No.", validators=[Optional(), Length(max=100)])
    submit = SubmitField("Apply Adjustment")

class BackupForm(FlaskForm):
    backup_name = StringField("Backup Name", validators=[Optional(), Length(max=100)])
    include_uploads = BooleanField("Include Upload Files", default=True)
    submit = SubmitField("Create Backup")

class RestoreForm(FlaskForm):
    backup_file = FileField("Backup File", validators=[
        DataRequired(),
        FileAllowed(['db', 'sql'], 'Database files only!')
    ])
    confirm = BooleanField("I understand this will overwrite current data", validators=[DataRequired()])
    submit = SubmitField("Restore Database")
