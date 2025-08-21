from flask import Blueprint, render_template, request, redirect, url_for, flash, send_file, jsonify, current_app
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from .models import Item, StockMovement, Category, Supplier, AuditLog
from .forms import ItemForm, ImportForm, CategoryForm
from . import db, cache, limiter
from datetime import date, datetime
import io
import csv
import os
import json
import logging

inventory_bp = Blueprint("inventory", __name__, template_folder="templates")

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

@inventory_bp.route("/")
@login_required
# Include query_string so that filter GET params produce distinct cache entries
@cache.cached(timeout=300, key_prefix='inventory_list', query_string=True)
def list_items():
    page = request.args.get('page', 1, type=int)
    per_page = current_app.config.get('ITEMS_PER_PAGE', 50)
    
    # Filters
    q = request.args.get("q", "").strip()
    category_filter = request.args.get("category", "")
    supplier_filter = request.args.get("supplier", "")
    stock_filter = request.args.get("stock", "")  # all, low, out
    expiry_filter = request.args.get("expiry", "")  # all, expired, expiring
    
    # Base query
    items_query = Item.query.filter_by(is_active=True)
    
    # Apply filters
    if q:
        items_query = items_query.filter(
            db.or_(
                Item.name.ilike(f"%{q}%"),
                Item.sku.ilike(f"%{q}%"),
                Item.description.ilike(f"%{q}%")
            )
        )
    
    if category_filter:
        items_query = items_query.filter(Item.category.ilike(f"%{category_filter}%"))
    
    if supplier_filter:
        items_query = items_query.filter(Item.supplier.ilike(f"%{supplier_filter}%"))
    
    if stock_filter == "low":
        items_query = items_query.filter(Item.stock_qty <= Item.min_qty)
    elif stock_filter == "out":
        items_query = items_query.filter(Item.stock_qty <= 0)
    
    if expiry_filter == "expired":
        items_query = items_query.filter(Item.expiry_date < date.today())
    elif expiry_filter == "expiring":
        from datetime import timedelta
        soon_date = date.today() + timedelta(days=30)
        items_query = items_query.filter(
            Item.expiry_date.isnot(None),
            Item.expiry_date <= soon_date,
            Item.expiry_date >= date.today()
        )
    
    # Pagination
    items = items_query.order_by(Item.name).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    # Get filter options
    categories = db.session.query(Item.category).distinct().filter(
        Item.category.isnot(None)
    ).all()
    categories = [cat[0] for cat in categories if cat[0]]
    
    suppliers = db.session.query(Item.supplier).distinct().filter(
        Item.supplier.isnot(None)
    ).all()
    suppliers = [sup[0] for sup in suppliers if sup[0]]
    
    return render_template(
        "inventory/list.html", 
        items=items,
        categories=categories,
        suppliers=suppliers,
        can_edit_cost=current_user.can_edit_cost(),
        current_filters={
            'q': q,
            'category': category_filter,
            'supplier': supplier_filter,
            'stock': stock_filter,
            'expiry': expiry_filter
        }
    )

@inventory_bp.route("/item/<int:item_id>")
@login_required
def item_detail(item_id):
    item = Item.query.get_or_404(item_id)
    
    # Get recent stock movements
    movements = item.movements.order_by(StockMovement.at.desc()).limit(20).all()
    
    # Get sales history
    sale_items = item.sale_items.order_by(db.desc('id')).limit(10).all()
    
    return render_template(
        "inventory/item_detail.html",
        item=item,
        movements=movements,
        sale_items=sale_items,
        can_edit_cost=current_user.can_edit_cost()
    )

@inventory_bp.route("/create", methods=["GET", "POST"])
@login_required
def create_item():
    form = ItemForm()
    
    # Populate category choices
    categories = Category.query.filter_by(is_active=True).all()
    form.category_id.choices = [(0, "Select Category")] + [(cat.id, cat.name) for cat in categories]
    
    # Populate supplier choices
    suppliers = Supplier.query.filter_by(is_active=True).all()
    form.supplier_id.choices = [(0, "Select Supplier")] + [(sup.id, sup.name) for sup in suppliers]
    
    if form.validate_on_submit():
        # Check if SKU already exists
        existing_item = Item.query.filter_by(sku=form.sku.data).first()
        if existing_item:
            flash("SKU already exists. Please use a different SKU.", "danger")
            return render_template("inventory/create.html", form=form)
        
        item = Item(
            sku=form.sku.data,
            name=form.name.data,
            description=form.description.data,
            category_id=form.category_id.data if form.category_id.data else None,
            category=form.category.data,  # Backward compatibility
            unit=form.unit.data,
            cost_price=form.cost_price.data or 0,
            sale_price=form.sale_price.data or 0,
            tax_rate=form.tax_rate.data or 0,
            stock_qty=form.stock_qty.data or 0,
            min_qty=form.min_qty.data or 0,
            max_qty=form.max_qty.data,
            reorder_point=form.reorder_point.data,
            expiry_date=form.expiry_date.data,
            supplier_id=form.supplier_id.data if form.supplier_id.data else None,
            supplier=form.supplier.data,  # Backward compatibility
            barcode=form.barcode.data,
            location=form.location.data,
            notes=form.notes.data
        )
        
        db.session.add(item)
        db.session.flush()  # Get the item ID
        
        # Create initial stock movement if stock quantity is provided
        if item.stock_qty and item.stock_qty > 0:
            movement = StockMovement(
                item_id=item.id,
                type="adjustment",
                qty_change=item.stock_qty,
                unit_cost=item.cost_price,
                reason="Initial stock",
                user_id=current_user.id
            )
            db.session.add(movement)
        
        # Log audit
        log_audit("create_item", "item", item.id, None, {
            "sku": item.sku,
            "name": item.name,
            "stock_qty": str(item.stock_qty)
        })
        
        db.session.commit()
        cache.clear()  # Clear cache after modification
        
        flash(f"Item '{item.name}' created successfully.", "success")
        return redirect(url_for("inventory.item_detail", item_id=item.id))
    
    return render_template("inventory/create.html", form=form)

@inventory_bp.route("/<int:item_id>/edit", methods=["GET", "POST"])
@login_required
def edit_item(item_id):
    item = Item.query.get_or_404(item_id)
    form = ItemForm(obj=item)
    
    # Store original values for audit
    original_values = {
        "sku": item.sku,
        "name": item.name,
        "stock_qty": str(item.stock_qty),
        "cost_price": str(item.cost_price),
        "sale_price": str(item.sale_price)
    }
    
    # Remove cost_price field if user cannot edit costs
    if not current_user.can_edit_cost():
        delattr(form, 'cost_price')
    
    # Populate choices
    categories = Category.query.filter_by(is_active=True).all()
    form.category_id.choices = [(0, "Select Category")] + [(cat.id, cat.name) for cat in categories]
    
    suppliers = Supplier.query.filter_by(is_active=True).all()
    form.supplier_id.choices = [(0, "Select Supplier")] + [(sup.id, sup.name) for sup in suppliers]
    
    if form.validate_on_submit():
        # Check if SKU is being changed and if new SKU exists
        if form.sku.data != item.sku:
            existing_item = Item.query.filter_by(sku=form.sku.data).first()
            if existing_item:
                flash("SKU already exists. Please use a different SKU.", "danger")
                return render_template("inventory/edit.html", form=form, item=item)
        
        # Track stock quantity change
        old_stock = float(item.stock_qty or 0)
        new_stock = float(form.stock_qty.data or 0)
        stock_change = new_stock - old_stock
        
        # Update item
        item.sku = form.sku.data
        item.name = form.name.data
        item.description = form.description.data
        item.category_id = form.category_id.data if form.category_id.data else None
        item.category = form.category.data
        item.unit = form.unit.data
        
        if current_user.can_edit_cost():
            item.cost_price = form.cost_price.data or 0
        
        item.sale_price = form.sale_price.data or 0
        item.tax_rate = form.tax_rate.data or 0
        item.stock_qty = form.stock_qty.data or 0
        item.min_qty = form.min_qty.data or 0
        item.max_qty = form.max_qty.data
        item.reorder_point = form.reorder_point.data
        item.expiry_date = form.expiry_date.data
        item.supplier_id = form.supplier_id.data if form.supplier_id.data else None
        item.supplier = form.supplier.data
        item.barcode = form.barcode.data
        item.location = form.location.data
        item.notes = form.notes.data
        
        # Create stock movement if quantity changed
        if stock_change != 0:
            movement = StockMovement(
                item_id=item.id,
                type="adjustment",
                qty_change=stock_change,
                unit_cost=item.cost_price,
                reason="Manual adjustment via edit",
                user_id=current_user.id
            )
            db.session.add(movement)
        
        # Log audit
        new_values = {
            "sku": item.sku,
            "name": item.name,
            "stock_qty": str(item.stock_qty),
            "cost_price": str(item.cost_price),
            "sale_price": str(item.sale_price)
        }
        log_audit("edit_item", "item", item.id, original_values, new_values)
        
        db.session.commit()
        cache.clear()
        
        flash(f"Item '{item.name}' updated successfully.", "success")
        return redirect(url_for("inventory.item_detail", item_id=item.id))
    
    return render_template("inventory/edit.html", form=form, item=item)

@inventory_bp.route("/import", methods=["GET", "POST"])
@login_required
def import_items():
    form = ImportForm()
    
    if form.validate_on_submit() and form.file.data:
        file = form.file.data
        filename = secure_filename(file.filename)
        
        if not filename.lower().endswith('.csv'):
            flash("Please upload a CSV file.", "danger")
            return render_template("inventory/import.html", form=form)
        
        try:
            # Read CSV content
            stream = io.StringIO(file.stream.read().decode("utf-8"))
            reader = csv.DictReader(stream)
            
            imported_count = 0
            updated_count = 0
            errors = []
            
            for row_num, row in enumerate(reader, start=2):
                try:
                    sku = row.get("sku", "").strip()
                    if not sku:
                        continue
                    
                    name = row.get("name", "").strip()
                    if not name:
                        errors.append(f"Row {row_num}: Name is required")
                        continue
                    
                    # Check if item exists
                    item = Item.query.filter_by(sku=sku).first()
                    is_new = item is None
                    
                    if is_new:
                        item = Item(sku=sku)
                        db.session.add(item)
                        imported_count += 1
                    else:
                        updated_count += 1
                    
                    # Update item fields
                    item.name = name
                    item.description = row.get("description", "")
                    item.category = row.get("category") or None
                    item.unit = row.get("unit", "pcs")
                    item.cost_price = float(row.get("cost_price") or 0)
                    item.sale_price = float(row.get("sale_price") or 0)
                    item.tax_rate = float(row.get("tax_rate") or 0)
                    item.stock_qty = float(row.get("stock_qty") or 0)
                    item.min_qty = float(row.get("min_qty") or 0)
                    item.max_qty = float(row.get("max_qty") or 0) if row.get("max_qty") else None
                    item.reorder_point = float(row.get("reorder_point") or 0) if row.get("reorder_point") else None
                    item.supplier = row.get("supplier") or None
                    item.barcode = row.get("barcode") or None
                    item.location = row.get("location") or None
                    item.notes = row.get("notes") or None
                    
                    # Handle expiry date
                    expiry_str = (row.get("expiry_date") or "").strip()
                    if expiry_str:
                        try:
                            item.expiry_date = date.fromisoformat(expiry_str)
                        except ValueError:
                            try:
                                # Try common date formats
                                from datetime import datetime
                                item.expiry_date = datetime.strptime(expiry_str, "%m/%d/%Y").date()
                            except ValueError:
                                errors.append(f"Row {row_num}: Invalid expiry date format: {expiry_str}")
                    
                    # Create stock movement for new items with stock
                    if is_new and item.stock_qty > 0:
                        movement = StockMovement(
                            item=item,
                            type="adjustment",
                            qty_change=item.stock_qty,
                            unit_cost=item.cost_price,
                            reason="CSV Import",
                            user_id=current_user.id
                        )
                        db.session.add(movement)
                
                except Exception as e:
                    errors.append(f"Row {row_num}: {str(e)}")
                    continue
            
            db.session.commit()
            cache.clear()
            
            # Log audit
            log_audit("import_items", None, None, None, {
                "imported": imported_count,
                "updated": updated_count,
                "errors": len(errors)
            })
            
            success_msg = f"Import completed: {imported_count} items imported, {updated_count} items updated."
            if errors:
                success_msg += f" {len(errors)} errors occurred."
            
            flash(success_msg, "success")
            
            if errors:
                for error in errors[:10]:  # Show first 10 errors
                    flash(error, "warning")
                if len(errors) > 10:
                    flash(f"... and {len(errors) - 10} more errors", "warning")
            
            return redirect(url_for("inventory.list_items"))
        
        except Exception as e:
            flash(f"Import failed: {str(e)}", "danger")
    
    return render_template("inventory/import.html", form=form)

@inventory_bp.route("/export")
@login_required
def export_items():
    # Get all active items
    items = Item.query.filter_by(is_active=True).order_by(Item.name).all()
    
    # Create CSV
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Headers
    headers = [
        "sku", "name", "description", "category", "unit", "cost_price", 
        "sale_price", "tax_rate", "stock_qty", "min_qty", "max_qty", 
        "reorder_point", "expiry_date", "supplier", "barcode", "location", "notes"
    ]
    writer.writerow(headers)
    
    # Data rows
    for item in items:
        writer.writerow([
            item.sku,
            item.name,
            item.description or "",
            item.category or "",
            item.unit,
            float(item.cost_price or 0),
            float(item.sale_price or 0),
            float(item.tax_rate or 0),
            float(item.stock_qty or 0),
            float(item.min_qty or 0),
            float(item.max_qty or 0) if item.max_qty else "",
            float(item.reorder_point or 0) if item.reorder_point else "",
            item.expiry_date.isoformat() if item.expiry_date else "",
            item.supplier or "",
            item.barcode or "",
            item.location or "",
            (item.notes or "").replace("\n", " ").replace("\r", "")
        ])
    
    output.seek(0)
    
    # Log audit
    log_audit("export_items", None, None, None, {"count": len(items)})
    
    return send_file(
        io.BytesIO(output.getvalue().encode()),
        mimetype="text/csv",
        as_attachment=True,
        download_name=f"inventory_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    )

@inventory_bp.route('/api/items')
@login_required
@limiter.limit("100 per hour")
def items_api():
    """API endpoint for item autocomplete"""
    q = request.args.get('q', '').strip()
    limit = min(int(request.args.get('limit', 50)), 100)
    
    if not q or len(q) < 2:
        return jsonify([])
    
    items_query = Item.query.filter(
        Item.is_active == True,
        db.or_(
            Item.name.ilike(f"%{q}%"),
            Item.sku.ilike(f"%{q}%")
        )
    ).order_by(Item.name).limit(limit)
    
    items = []
    for item in items_query:
        items.append({
            'id': item.id,
            'sku': item.sku,
            'name': item.name,
            'supplier': item.supplier or '',
            'sale_price': float(item.sale_price or 0),
            'tax_rate': float(item.tax_rate or 0),
            'stock_qty': float(item.stock_qty or 0),
            'unit': item.unit,
            'qr_code': item.generate_qr_code()
        })
    
    return jsonify(items)

@inventory_bp.route('/api/items/delete', methods=['POST'])
@login_required
def delete_items():
    """Bulk delete items (Owner/Manager only)"""
    if not current_user.is_manager():
        return jsonify({"error": "Permission denied"}), 403
    
    try:
        data = request.get_json()
        ids = data.get('ids', [])
        
        if not ids:
            return jsonify({"error": "No items selected"}), 400
        
        deleted_count = 0
        for item_id in ids:
            item = Item.query.get(item_id)
            if item:
                # Soft delete - mark as inactive
                item.is_active = False
                deleted_count += 1
                
                # Log audit
                log_audit("delete_item", "item", item.id, {"name": item.name}, None)
        
        db.session.commit()
        cache.clear()
        
        return jsonify({
            "success": True,
            "message": f"{deleted_count} items deleted successfully"
        }), 200
    
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Error deleting items: {str(e)}")
        return jsonify({"error": "Failed to delete items"}), 500

@inventory_bp.route('/stock-adjustment/<int:item_id>', methods=['POST'])
@login_required
def stock_adjustment(item_id):
    """Quick stock adjustment"""
    item = Item.query.get_or_404(item_id)
    
    try:
        data = request.get_json()
        adjustment = float(data.get('adjustment', 0))
        reason = data.get('reason', 'Manual adjustment')
        
        if adjustment == 0:
            return jsonify({"error": "Adjustment cannot be zero"}), 400
        
        # Update stock
        old_stock = float(item.stock_qty or 0)
        item.stock_qty = old_stock + adjustment
        
        # Create stock movement
        movement = StockMovement(
            item_id=item.id,
            type="adjustment",
            qty_change=adjustment,
            unit_cost=item.cost_price,
            reason=reason,
            user_id=current_user.id
        )
        db.session.add(movement)
        
        # Log audit
        log_audit("stock_adjustment", "item", item.id, 
                 {"stock_qty": str(old_stock)}, 
                 {"stock_qty": str(item.stock_qty)})
        
        db.session.commit()
        cache.clear()
        
        return jsonify({
            "success": True,
            "new_stock": float(item.stock_qty),
            "message": f"Stock adjusted by {adjustment}"
        }), 200
    
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500

@inventory_bp.route('/categories')
@login_required
def categories():
    categories = Category.query.filter_by(is_active=True).order_by(Category.name).all()
    return render_template('inventory/categories.html', categories=categories)

@inventory_bp.route('/categories/create', methods=['GET', 'POST'])
@login_required
def create_category():
    if not current_user.is_manager():
        flash("Permission denied.", "danger")
        return redirect(url_for('inventory.categories'))
    
    form = CategoryForm()
    
    # Populate parent choices
    categories = Category.query.filter_by(is_active=True).all()
    form.parent_id.choices = [(0, "No Parent")] + [(cat.id, cat.name) for cat in categories]
    
    if form.validate_on_submit():
        category = Category(
            name=form.name.data,
            description=form.description.data,
            parent_id=form.parent_id.data if form.parent_id.data else None
        )
        db.session.add(category)
        db.session.commit()
        
        flash(f"Category '{category.name}' created successfully.", "success")
        return redirect(url_for('inventory.categories'))
    
    return render_template('inventory/create_category.html', form=form)

@inventory_bp.route('/low-stock')
@login_required
def low_stock():
    """Show items with low stock"""
    items = Item.query.filter(
        Item.is_active == True,
        Item.stock_qty <= Item.min_qty
    ).order_by(Item.name).all()
    
    return render_template('inventory/low_stock.html', items=items)
