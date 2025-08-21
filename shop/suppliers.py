from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_required, current_user
from .models import Supplier, Item, AuditLog
from .forms import SupplierForm
from . import db, cache
from sqlalchemy import func, desc
from datetime import datetime, date, timedelta
import json

suppliers_bp = Blueprint("suppliers", __name__, template_folder="templates")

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

@suppliers_bp.route("/")
@login_required
def list_suppliers():
    """List all suppliers with search and pagination"""
    page = request.args.get('page', 1, type=int)
    per_page = current_app.config.get('ITEMS_PER_PAGE', 50)
    
    # Search and filters
    q = request.args.get("q", "").strip()
    city_filter = request.args.get("city", "")
    status_filter = request.args.get("status", "active")  # active, inactive, all
    
    # Base query
    suppliers_query = Supplier.query
    
    # Apply filters
    if q:
        suppliers_query = suppliers_query.filter(
            db.or_(
                Supplier.name.ilike(f"%{q}%"),
                Supplier.contact_person.ilike(f"%{q}%"),
                Supplier.email.ilike(f"%{q}%"),
                Supplier.phone.ilike(f"%{q}%")
            )
        )
    
    if city_filter:
        suppliers_query = suppliers_query.filter(Supplier.city.ilike(f"%{city_filter}%"))
    
    if status_filter == "active":
        suppliers_query = suppliers_query.filter(Supplier.is_active == True)
    elif status_filter == "inactive":
        suppliers_query = suppliers_query.filter(Supplier.is_active == False)
    
    # Pagination
    suppliers = suppliers_query.order_by(Supplier.name).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    # Get filter options
    cities = db.session.query(Supplier.city).distinct().filter(
        Supplier.city.isnot(None)
    ).all()
    cities = [city[0] for city in cities if city[0]]
    
    # Calculate summary stats
    total_suppliers = Supplier.query.filter_by(is_active=True).count()
    total_items_supplied = db.session.query(func.count(Item.id)).join(
        Supplier, Item.supplier_id == Supplier.id
    ).filter(Supplier.is_active == True).scalar() or 0
    
    return render_template(
        "suppliers/list.html",
        suppliers=suppliers,
        cities=cities,
        total_suppliers=total_suppliers,
        total_items_supplied=total_items_supplied,
        current_filters={
            'q': q,
            'city': city_filter,
            'status': status_filter
        }
    )

@suppliers_bp.route("/create", methods=["GET", "POST"])
@login_required
def create_supplier():
    """Create new supplier"""
    if not current_user.is_manager():
        flash("Permission denied.", "danger")
        return redirect(url_for("suppliers.list_suppliers"))
    
    form = SupplierForm()
    
    if form.validate_on_submit():
        # Check if supplier with same name already exists
        existing = Supplier.query.filter_by(name=form.name.data).first()
        if existing:
            flash("Supplier with this name already exists.", "danger")
            return render_template("suppliers/create.html", form=form)
        
        # Check for duplicate email if provided
        if form.email.data:
            existing_email = Supplier.query.filter_by(email=form.email.data).first()
            if existing_email:
                flash("Supplier with this email already exists.", "danger")
                return render_template("suppliers/create.html", form=form)
        
        supplier = Supplier(
            name=form.name.data,
            contact_person=form.contact_person.data,
            email=form.email.data,
            phone=form.phone.data,
            address=form.address.data,
            city=form.city.data,
            postal_code=form.postal_code.data,
            tax_number=form.tax_number.data,
            payment_terms=form.payment_terms.data,
            notes=form.notes.data
        )
        
        db.session.add(supplier)
        db.session.flush()
        
        # Log audit
        log_audit("create_supplier", "supplier", supplier.id, None, {
            "name": supplier.name,
            "contact_person": supplier.contact_person,
            "email": supplier.email
        })
        
        db.session.commit()
        cache.clear()
        
        flash(f"Supplier '{supplier.name}' created successfully.", "success")
        return redirect(url_for("suppliers.supplier_detail", supplier_id=supplier.id))
    
    return render_template("suppliers/create.html", form=form)

@suppliers_bp.route("/<int:supplier_id>")
@login_required
def supplier_detail(supplier_id):
    """Show supplier details with supplied items"""
    supplier = Supplier.query.get_or_404(supplier_id)
    
    # Get supplied items
    page = request.args.get('page', 1, type=int)
    items = supplier.items.filter_by(is_active=True).order_by(Item.name).paginate(
        page=page, per_page=20, error_out=False
    )
    
    # Calculate supplier statistics
    total_items = supplier.items.filter_by(is_active=True).count()
    
    # Calculate total inventory value for this supplier
    inventory_value = db.session.query(
        func.coalesce(func.sum(Item.stock_qty * Item.cost_price), 0)
    ).filter(
        Item.supplier_id == supplier.id,
        Item.is_active == True
    ).scalar() or 0
    
    # Low stock items from this supplier
    low_stock_items = supplier.items.filter(
        Item.is_active == True,
        Item.stock_qty <= Item.min_qty
    ).count()
    
    # Items by category
    category_breakdown = db.session.query(
        Item.category,
        func.count(Item.id).label('count'),
        func.sum(Item.stock_qty * Item.cost_price).label('value')
    ).filter(
        Item.supplier_id == supplier.id,
        Item.is_active == True,
        Item.category.isnot(None)
    ).group_by(Item.category).order_by(func.count(Item.id).desc()).all()
    
    # Recent items added from this supplier
    recent_items = supplier.items.filter_by(is_active=True).order_by(
        desc(Item.created_at)
    ).limit(5).all()
    
    return render_template(
        "suppliers/detail.html",
        supplier=supplier,
        items=items,
        total_items=total_items,
        inventory_value=inventory_value,
        low_stock_items=low_stock_items,
        category_breakdown=category_breakdown,
        recent_items=recent_items
    )

@suppliers_bp.route("/<int:supplier_id>/edit", methods=["GET", "POST"])
@login_required
def edit_supplier(supplier_id):
    """Edit supplier information"""
    if not current_user.is_manager():
        flash("Permission denied.", "danger")
        return redirect(url_for("suppliers.supplier_detail", supplier_id=supplier_id))
    
    supplier = Supplier.query.get_or_404(supplier_id)
    form = SupplierForm(obj=supplier)
    
    # Store original values for audit
    original_values = {
        "name": supplier.name,
        "contact_person": supplier.contact_person,
        "email": supplier.email,
        "phone": supplier.phone
    }
    
    if form.validate_on_submit():
        # Check for duplicate name (excluding current supplier)
        existing = Supplier.query.filter(
            Supplier.name == form.name.data,
            Supplier.id != supplier.id
        ).first()
        if existing:
            flash("Another supplier with this name already exists.", "danger")
            return render_template("suppliers/edit.html", form=form, supplier=supplier)
        
        # Check for duplicate email if provided
        if form.email.data:
            existing_email = Supplier.query.filter(
                Supplier.email == form.email.data,
                Supplier.id != supplier.id
            ).first()
            if existing_email:
                flash("Another supplier with this email already exists.", "danger")
                return render_template("suppliers/edit.html", form=form, supplier=supplier)
        
        # Update supplier
        supplier.name = form.name.data
        supplier.contact_person = form.contact_person.data
        supplier.email = form.email.data
        supplier.phone = form.phone.data
        supplier.address = form.address.data
        supplier.city = form.city.data
        supplier.postal_code = form.postal_code.data
        supplier.tax_number = form.tax_number.data
        supplier.payment_terms = form.payment_terms.data
        supplier.notes = form.notes.data
        
        # Update supplier name in items (backward compatibility)
        Item.query.filter_by(supplier_id=supplier.id).update(
            {"supplier": supplier.name}
        )
        
        # Log audit
        new_values = {
            "name": supplier.name,
            "contact_person": supplier.contact_person,
            "email": supplier.email,
            "phone": supplier.phone
        }
        log_audit("edit_supplier", "supplier", supplier.id, original_values, new_values)
        
        db.session.commit()
        cache.clear()
        
        flash(f"Supplier '{supplier.name}' updated successfully.", "success")
        return redirect(url_for("suppliers.supplier_detail", supplier_id=supplier.id))
    
    return render_template("suppliers/edit.html", form=form, supplier=supplier)

@suppliers_bp.route("/<int:supplier_id>/deactivate", methods=["POST"])
@login_required
def deactivate_supplier(supplier_id):
    """Deactivate supplier (soft delete)"""
    if not current_user.is_manager():
        flash("Permission denied.", "danger")
        return redirect(url_for("suppliers.supplier_detail", supplier_id=supplier_id))
    
    supplier = Supplier.query.get_or_404(supplier_id)
    
    if supplier.is_active:
        supplier.is_active = False
        
        # Log audit
        log_audit("deactivate_supplier", "supplier", supplier.id,
                 {"is_active": True}, {"is_active": False})
        
        db.session.commit()
        cache.clear()
        
        flash(f"Supplier '{supplier.name}' has been deactivated.", "success")
    else:
        flash("Supplier is already inactive.", "warning")
    
    return redirect(url_for("suppliers.supplier_detail", supplier_id=supplier_id))

@suppliers_bp.route("/<int:supplier_id>/activate", methods=["POST"])
@login_required
def activate_supplier(supplier_id):
    """Reactivate supplier"""
    if not current_user.is_manager():
        flash("Permission denied.", "danger")
        return redirect(url_for("suppliers.supplier_detail", supplier_id=supplier_id))
    
    supplier = Supplier.query.get_or_404(supplier_id)
    
    if not supplier.is_active:
        supplier.is_active = True
        
        # Log audit
        log_audit("activate_supplier", "supplier", supplier.id,
                 {"is_active": False}, {"is_active": True})
        
        db.session.commit()
        cache.clear()
        
        flash(f"Supplier '{supplier.name}' has been reactivated.", "success")
    else:
        flash("Supplier is already active.", "info")
    
    return redirect(url_for("suppliers.supplier_detail", supplier_id=supplier_id))

@suppliers_bp.route("/performance")
@login_required
def supplier_performance():
    """Show supplier performance analytics"""
    # Date range filter
    days = request.args.get('days', 90, type=int)
    start_date = date.today() - timedelta(days=days)
    
    # Get supplier performance data
    performance_data = db.session.query(
        Supplier.id,
        Supplier.name,
        func.count(Item.id).label('total_items'),
        func.sum(Item.stock_qty).label('total_stock'),
        func.sum(Item.stock_qty * Item.cost_price).label('inventory_value'),
        func.count(func.case([(Item.stock_qty <= Item.min_qty, 1)])).label('low_stock_count')
    ).outerjoin(Item, Supplier.id == Item.supplier_id).filter(
        Supplier.is_active == True
    ).group_by(Supplier.id).order_by(func.count(Item.id).desc()).all()
    
    # Format results
    suppliers_performance = []
    for row in performance_data:
        supplier = Supplier.query.get(row.id)
        suppliers_performance.append({
            'supplier': supplier,
            'total_items': row.total_items or 0,
            'total_stock': float(row.total_stock or 0),
            'inventory_value': float(row.inventory_value or 0),
            'low_stock_count': row.low_stock_count or 0
        })
    
    return render_template(
        "suppliers/performance.html",
        suppliers_performance=suppliers_performance,
        days=days
    )

@suppliers_bp.route("/export")
@login_required
def export_suppliers():
    """Export suppliers data to CSV"""
    suppliers = Supplier.query.filter_by(is_active=True).order_by(Supplier.name).all()
    
    import io
    import csv
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Headers
    headers = [
        "name", "contact_person", "email", "phone", "address", "city",
        "postal_code", "tax_number", "payment_terms", "total_items",
        "inventory_value", "created_date", "notes"
    ]
    writer.writerow(headers)
    
    # Data
    for supplier in suppliers:
        # Calculate totals
        total_items = supplier.items.filter_by(is_active=True).count()
        
        inventory_value = db.session.query(
            func.coalesce(func.sum(Item.stock_qty * Item.cost_price), 0)
        ).filter(
            Item.supplier_id == supplier.id,
            Item.is_active == True
        ).scalar() or 0
        
        writer.writerow([
            supplier.name,
            supplier.contact_person or "",
            supplier.email or "",
            supplier.phone or "",
            supplier.address or "",
            supplier.city or "",
            supplier.postal_code or "",
            supplier.tax_number or "",
            supplier.payment_terms or "",
            total_items,
            float(inventory_value),
            supplier.created_at.strftime('%Y-%m-%d'),
            (supplier.notes or "").replace("\n", " ")
        ])
    
    output.seek(0)
    
    from flask import send_file
    filename = f"suppliers_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    
    return send_file(
        io.BytesIO(output.getvalue().encode()),
        mimetype="text/csv",
        as_attachment=True,
        download_name=filename
    )

@suppliers_bp.route("/<int:supplier_id>/items/export")
@login_required
def export_supplier_items(supplier_id):
    """Export items from specific supplier"""
    supplier = Supplier.query.get_or_404(supplier_id)
    items = supplier.items.filter_by(is_active=True).order_by(Item.name).all()
    
    import io
    import csv
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Headers
    headers = [
        "sku", "name", "category", "unit", "cost_price", "sale_price",
        "stock_qty", "min_qty", "expiry_date", "location", "notes"
    ]
    writer.writerow(headers)
    
    # Data
    for item in items:
        writer.writerow([
            item.sku,
            item.name,
            item.category or "",
            item.unit,
            float(item.cost_price or 0),
            float(item.sale_price or 0),
            float(item.stock_qty or 0),
            float(item.min_qty or 0),
            item.expiry_date.isoformat() if item.expiry_date else "",
            item.location or "",
            (item.notes or "").replace("\n", " ")
        ])
    
    output.seek(0)
    
    from flask import send_file
    filename = f"supplier_{supplier.name}_items_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    
    return send_file(
        io.BytesIO(output.getvalue().encode()),
        mimetype="text/csv",
        as_attachment=True,
        download_name=filename
    )
