from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_required, current_user
from .models import Customer, Sale, CreditAccount, AuditLog
from .forms import CustomerForm
from . import db, cache
from sqlalchemy import func, desc
from datetime import datetime, date, timedelta
import json

customers_bp = Blueprint("customers", __name__, template_folder="templates")

def log_audit(action, table_name=None, record_id=None, old_values=None, new_values=None):
    """Helper function to log audit events"""
    audit_log = AuditLog(
        user_id=current_user.id,
        action=action,
        table_name=table_name,
        record_id=record_id,
        old_values=json.dumps(old_values) if old_values else None,
        new_values=json.dumps(new_values) if new_values else None,
        ip_address=request.remote_addr,
        user_agent=request.headers.get('User-Agent')
    )
    db.session.add(audit_log)

@customers_bp.route("/")
@login_required
def list_customers():
    """List all customers with search and pagination"""
    page = request.args.get('page', 1, type=int)
    per_page = current_app.config.get('ITEMS_PER_PAGE', 50)
    
    # Search and filters
    q = request.args.get("q", "").strip()
    city_filter = request.args.get("city", "")
    status_filter = request.args.get("status", "active")  # active, inactive, all
    
    # Base query
    customers_query = Customer.query
    
    # Apply filters
    if q:
        customers_query = customers_query.filter(
            db.or_(
                Customer.name.ilike(f"%{q}%"),
                Customer.email.ilike(f"%{q}%"),
                Customer.phone.ilike(f"%{q}%")
            )
        )
    
    if city_filter:
        customers_query = customers_query.filter(Customer.city.ilike(f"%{city_filter}%"))
    
    if status_filter == "active":
        customers_query = customers_query.filter(Customer.is_active == True)
    elif status_filter == "inactive":
        customers_query = customers_query.filter(Customer.is_active == False)
    
    # Pagination
    customers = customers_query.order_by(Customer.name).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    # Get filter options
    cities = db.session.query(Customer.city).distinct().filter(
        Customer.city.isnot(None)
    ).all()
    cities = [city[0] for city in cities if city[0]]
    
    # Calculate summary stats
    total_customers = Customer.query.filter_by(is_active=True).count()
    total_sales = db.session.query(func.coalesce(func.sum(Sale.total), 0)).join(
        Customer, Sale.customer_id == Customer.id
    ).scalar() or 0
    
    return render_template(
        "customers/list.html",
        customers=customers,
        cities=cities,
        total_customers=total_customers,
        total_sales=total_sales,
        current_filters={
            'q': q,
            'city': city_filter,
            'status': status_filter
        }
    )

@customers_bp.route("/create", methods=["GET", "POST"])
@login_required
def create_customer():
    """Create new customer"""
    form = CustomerForm()
    
    if form.validate_on_submit():
        # Check if customer with same name already exists
        existing = Customer.query.filter_by(name=form.name.data).first()
        if existing:
            flash("Customer with this name already exists.", "danger")
            return render_template("customers/create.html", form=form)
        
        # Check for duplicate email if provided
        if form.email.data:
            existing_email = Customer.query.filter_by(email=form.email.data).first()
            if existing_email:
                flash("Customer with this email already exists.", "danger")
                return render_template("customers/create.html", form=form)
        
        customer = Customer(
            name=form.name.data,
            email=form.email.data,
            phone=form.phone.data,
            address=form.address.data,
            city=form.city.data,
            postal_code=form.postal_code.data,
            tax_number=form.tax_number.data,
            credit_limit=form.credit_limit.data or 0,
            notes=form.notes.data
        )
        
        db.session.add(customer)
        db.session.flush()
        
        # Create credit account if credit limit is set
        if customer.credit_limit and customer.credit_limit > 0:
            credit_account = CreditAccount(
                customer_name=customer.name,
                customer_id=customer.id,
                email=customer.email,
                phone=customer.phone,
                credit_limit=customer.credit_limit,
                outstanding=0
            )
            db.session.add(credit_account)
        
        # Log audit
        log_audit("create_customer", "customer", customer.id, None, {
            "name": customer.name,
            "email": customer.email,
            "credit_limit": str(customer.credit_limit)
        })
        
        db.session.commit()
        cache.clear()
        
        flash(f"Customer '{customer.name}' created successfully.", "success")
        return redirect(url_for("customers.customer_detail", customer_id=customer.id))
    
    return render_template("customers/create.html", form=form)

@customers_bp.route("/<int:customer_id>")
@login_required
def customer_detail(customer_id):
    """Show customer details with purchase history"""
    customer = Customer.query.get_or_404(customer_id)
    
    # Get purchase history
    page = request.args.get('page', 1, type=int)
    sales = customer.sales.order_by(desc(Sale.created_at)).paginate(
        page=page, per_page=20, error_out=False
    )
    
    # Calculate customer statistics
    total_purchases = db.session.query(func.coalesce(func.sum(Sale.total), 0)).filter(
        Sale.customer_id == customer.id,
        Sale.status == "completed"
    ).scalar() or 0
    
    purchase_count = Sale.query.filter(
        Sale.customer_id == customer.id,
        Sale.status == "completed"
    ).count()
    
    # Average order value
    avg_order_value = total_purchases / purchase_count if purchase_count > 0 else 0
    
    # Last purchase date
    last_purchase = Sale.query.filter(
        Sale.customer_id == customer.id,
        Sale.status == "completed"
    ).order_by(desc(Sale.created_at)).first()
    
    # Get credit account if exists
    credit_account = CreditAccount.query.filter_by(customer_id=customer.id).first()
    
    # Monthly purchase trend (last 12 months)
    monthly_purchases = []
    for i in range(12):
        target_date = date.today().replace(day=1) - timedelta(days=30*i)
        month_start = target_date.replace(day=1)
        if i == 0:
            month_end = date.today()
        else:
            month_end = (month_start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        
        month_total = db.session.query(func.coalesce(func.sum(Sale.total), 0)).filter(
            Sale.customer_id == customer.id,
            Sale.status == "completed",
            func.date(Sale.created_at) >= month_start,
            func.date(Sale.created_at) <= month_end
        ).scalar() or 0
        
        monthly_purchases.append({
            'month': month_start.strftime('%Y-%m'),
            'amount': float(month_total)
        })
    
    monthly_purchases.reverse()
    
    return render_template(
        "customers/detail.html",
        customer=customer,
        sales=sales,
        total_purchases=total_purchases,
        purchase_count=purchase_count,
        avg_order_value=avg_order_value,
        last_purchase=last_purchase,
        credit_account=credit_account,
        monthly_purchases=json.dumps(monthly_purchases)
    )

@customers_bp.route("/<int:customer_id>/edit", methods=["GET", "POST"])
@login_required
def edit_customer(customer_id):
    """Edit customer information"""
    customer = Customer.query.get_or_404(customer_id)
    form = CustomerForm(obj=customer)
    
    # Store original values for audit
    original_values = {
        "name": customer.name,
        "email": customer.email,
        "phone": customer.phone,
        "credit_limit": str(customer.credit_limit)
    }
    
    if form.validate_on_submit():
        # Check for duplicate name (excluding current customer)
        existing = Customer.query.filter(
            Customer.name == form.name.data,
            Customer.id != customer.id
        ).first()
        if existing:
            flash("Another customer with this name already exists.", "danger")
            return render_template("customers/edit.html", form=form, customer=customer)
        
        # Check for duplicate email if provided
        if form.email.data:
            existing_email = Customer.query.filter(
                Customer.email == form.email.data,
                Customer.id != customer.id
            ).first()
            if existing_email:
                flash("Another customer with this email already exists.", "danger")
                return render_template("customers/edit.html", form=form, customer=customer)
        
        # Update customer
        customer.name = form.name.data
        customer.email = form.email.data
        customer.phone = form.phone.data
        customer.address = form.address.data
        customer.city = form.city.data
        customer.postal_code = form.postal_code.data
        customer.tax_number = form.tax_number.data
        customer.credit_limit = form.credit_limit.data or 0
        customer.notes = form.notes.data
        
        # Update credit account if exists
        credit_account = CreditAccount.query.filter_by(customer_id=customer.id).first()
        if credit_account:
            credit_account.customer_name = customer.name
            credit_account.email = customer.email
            credit_account.phone = customer.phone
            credit_account.credit_limit = customer.credit_limit
        elif customer.credit_limit and customer.credit_limit > 0:
            # Create credit account if credit limit is set and none exists
            credit_account = CreditAccount(
                customer_name=customer.name,
                customer_id=customer.id,
                email=customer.email,
                phone=customer.phone,
                credit_limit=customer.credit_limit,
                outstanding=0
            )
            db.session.add(credit_account)
        
        # Log audit
        new_values = {
            "name": customer.name,
            "email": customer.email,
            "phone": customer.phone,
            "credit_limit": str(customer.credit_limit)
        }
        log_audit("edit_customer", "customer", customer.id, original_values, new_values)
        
        db.session.commit()
        cache.clear()
        
        flash(f"Customer '{customer.name}' updated successfully.", "success")
        return redirect(url_for("customers.customer_detail", customer_id=customer.id))
    
    return render_template("customers/edit.html", form=form, customer=customer)

@customers_bp.route("/<int:customer_id>/deactivate", methods=["POST"])
@login_required
def deactivate_customer(customer_id):
    """Deactivate customer (soft delete)"""
    if not current_user.is_manager():
        flash("Permission denied.", "danger")
        return redirect(url_for("customers.customer_detail", customer_id=customer_id))
    
    customer = Customer.query.get_or_404(customer_id)
    
    if customer.is_active:
        customer.is_active = False
        
        # Also deactivate credit account if exists
        credit_account = CreditAccount.query.filter_by(customer_id=customer.id).first()
        if credit_account:
            credit_account.is_active = False
        
        # Log audit
        log_audit("deactivate_customer", "customer", customer.id, 
                 {"is_active": True}, {"is_active": False})
        
        db.session.commit()
        cache.clear()
        
        flash(f"Customer '{customer.name}' has been deactivated.", "success")
    else:
        flash("Customer is already inactive.", "warning")
    
    return redirect(url_for("customers.customer_detail", customer_id=customer_id))

@customers_bp.route("/<int:customer_id>/activate", methods=["POST"])
@login_required
def activate_customer(customer_id):
    """Reactivate customer"""
    if not current_user.is_manager():
        flash("Permission denied.", "danger")
        return redirect(url_for("customers.customer_detail", customer_id=customer_id))
    
    customer = Customer.query.get_or_404(customer_id)
    
    if not customer.is_active:
        customer.is_active = True
        
        # Also activate credit account if exists
        credit_account = CreditAccount.query.filter_by(customer_id=customer.id).first()
        if credit_account:
            credit_account.is_active = True
        
        # Log audit
        log_audit("activate_customer", "customer", customer.id,
                 {"is_active": False}, {"is_active": True})
        
        db.session.commit()
        cache.clear()
        
        flash(f"Customer '{customer.name}' has been reactivated.", "success")
    else:
        flash("Customer is already active.", "info")
    
    return redirect(url_for("customers.customer_detail", customer_id=customer_id))

@customers_bp.route("/top-customers")
@login_required
def top_customers():
    """Show top customers by revenue"""
    # Date range filter
    days = request.args.get('days', 30, type=int)
    start_date = date.today() - timedelta(days=days)
    
    # Get top customers by revenue
    top_customers_query = db.session.query(
        Customer.id,
        Customer.name,
        Customer.email,
        Customer.phone,
        func.count(Sale.id).label('purchase_count'),
        func.sum(Sale.total).label('total_spent'),
        func.max(Sale.created_at).label('last_purchase')
    ).join(Sale, Customer.id == Sale.customer_id).filter(
        Sale.status == "completed",
        func.date(Sale.created_at) >= start_date
    ).group_by(Customer.id).order_by(
        func.sum(Sale.total).desc()
    ).limit(50).all()
    
    # Get total revenue for percentage calculation
    total_revenue = db.session.query(func.coalesce(func.sum(Sale.total), 0)).filter(
        Sale.status == "completed",
        func.date(Sale.created_at) >= start_date
    ).scalar() or 0
    
    # Format results
    top_customers = []
    for row in top_customers_query:
        customer = Customer.query.get(row.id)
        percentage = (float(row.total_spent) / float(total_revenue) * 100) if total_revenue > 0 else 0
        
        top_customers.append({
            'customer': customer,
            'purchase_count': row.purchase_count,
            'total_spent': row.total_spent,
            'last_purchase': row.last_purchase,
            'percentage': percentage
        })
    
    return render_template(
        "customers/top_customers.html",
        top_customers=top_customers,
        days=days,
        total_revenue=total_revenue
    )

@customers_bp.route("/export")
@login_required
def export_customers():
    """Export customers data to CSV"""
    customers = Customer.query.filter_by(is_active=True).order_by(Customer.name).all()
    
    import io
    import csv
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Headers
    headers = [
        "name", "email", "phone", "address", "city", "postal_code",
        "tax_number", "credit_limit", "total_purchases", "purchase_count",
        "created_date", "notes"
    ]
    writer.writerow(headers)
    
    # Data
    for customer in customers:
        # Calculate totals
        total_purchases = db.session.query(func.coalesce(func.sum(Sale.total), 0)).filter(
            Sale.customer_id == customer.id,
            Sale.status == "completed"
        ).scalar() or 0
        
        purchase_count = Sale.query.filter(
            Sale.customer_id == customer.id,
            Sale.status == "completed"
        ).count()
        
        writer.writerow([
            customer.name,
            customer.email or "",
            customer.phone or "",
            customer.address or "",
            customer.city or "",
            customer.postal_code or "",
            customer.tax_number or "",
            float(customer.credit_limit or 0),
            float(total_purchases),
            purchase_count,
            customer.created_at.strftime('%Y-%m-%d'),
            (customer.notes or "").replace("\n", " ")
        ])
    
    output.seek(0)
    
    from flask import send_file
    filename = f"customers_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    
    return send_file(
        io.BytesIO(output.getvalue().encode()),
        mimetype="text/csv",
        as_attachment=True,
        download_name=filename
    )
