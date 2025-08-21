from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_required, current_user
from .models import Item, Sale, SaleItem, StockMovement, CreditAccount, CreditTxn, OnlinePayment, Customer, AuditLog
from .forms import QuickSaleForm
from . import db, cache
from sqlalchemy import func
from datetime import datetime, date
from decimal import Decimal
import json

sales_bp = Blueprint("sales", __name__, template_folder="templates")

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

def next_invoice_no():
    """Generate next invoice number"""
    today = datetime.utcnow().strftime("%Y%m%d")
    
    # Get the last invoice for today
    last_sale = db.session.query(func.max(Sale.invoice_no)).filter(
        Sale.invoice_no.like(f"{today}-%")
    ).scalar()
    
    if not last_sale:
        return f"{today}-0001"
    
    # Extract sequence number and increment
    try:
        seq = int(last_sale.split("-")[1]) + 1
        return f"{today}-{seq:04d}"
    except (IndexError, ValueError):
        return f"{today}-0001"

@sales_bp.route("/cart", methods=["GET", "POST"])
@login_required
def cart():
    if request.method == "POST":
        return process_sale()
    
    # Get search results for adding items
    q = request.args.get("q", "").strip()
    items = []
    if q and len(q) >= 2:
        items = Item.query.filter(
            Item.is_active == True,
            db.or_(
                Item.name.ilike(f"%{q}%"),
                Item.sku.ilike(f"%{q}%")
            )
        ).order_by(Item.name).limit(20).all()
    
    # Get customer suggestions for autocomplete
    customers = Customer.query.filter_by(is_active=True).order_by(Customer.name).limit(50).all()
    
    return render_template("sales/cart.html", items=items, customers=customers)

def process_sale():
    """Process the sale from cart form"""
    try:
        # Collect cart items
        cart_items = []
        subtotal = Decimal("0")
        
        # Parse form data to collect SKUs and quantities
        sku_qty_map = {}
        for key in request.form:
            if key.startswith("sku_"):
                sku = key.split("_", 1)[1]
                qty_key = f"qty_{sku}"
                if qty_key in request.form:
                    try:
                        qty = Decimal(request.form.get(qty_key, "0") or "0")
                        if qty > 0:
                            sku_qty_map[sku] = qty
                    except (ValueError, TypeError):
                        continue
        
        if not sku_qty_map:
            flash("No items in cart.", "warning")
            return redirect(url_for("sales.cart"))
        
        # Validate items and build cart
        for sku, qty in sku_qty_map.items():
            item = Item.query.filter_by(sku=sku, is_active=True).first()
            if not item:
                flash(f"Item {sku} not found.", "danger")
                return redirect(url_for("sales.cart"))
            
            # Check stock availability
            available_qty = Decimal(item.stock_qty or 0)
            if qty > available_qty:
                flash(f"Insufficient stock for {item.name}. Available: {available_qty}, Requested: {qty}", "danger")
                return redirect(url_for("sales.cart"))
            
            line_subtotal = Decimal(item.sale_price) * qty
            subtotal += line_subtotal
            
            cart_items.append({
                'item': item,
                'qty': qty,
                'unit_price': Decimal(item.sale_price),
                'tax_rate': Decimal(item.tax_rate),
                'line_subtotal': line_subtotal
            })
        
        if not cart_items:
            flash("No valid items in cart.", "warning")
            return redirect(url_for("sales.cart"))
        
        # Get sale details from form
        discount = Decimal(request.form.get("discount", "0") or "0")
        payment_method = request.form.get("payment_method", "cash")
        customer_name = request.form.get("customer_name", "").strip() or None
        paid_amount = Decimal(request.form.get("paid_amount", "0") or "0")
        provider = request.form.get("provider", "").strip() or None
        reference = request.form.get("reference", "").strip() or None
        notes = request.form.get("notes", "").strip() or None
        
        # Calculate totals
        tax = sum(
            item['line_subtotal'] * (item['tax_rate'] / Decimal("100"))
            for item in cart_items
        )
        total = subtotal + tax - discount
        
        if total < 0:
            flash("Total cannot be negative.", "danger")
            return redirect(url_for("sales.cart"))
        
        # Validate payment
        change_due = Decimal("0")
        
        if payment_method == "cash":
            if paid_amount < total:
                flash(f"Insufficient payment. Total: Rs {total:.2f}, Paid: Rs {paid_amount:.2f}", "danger")
                return redirect(url_for("sales.cart"))
            change_due = paid_amount - total
        elif payment_method == "online":
            if not provider:
                flash("Payment provider is required for online payments.", "danger")
                return redirect(url_for("sales.cart"))
            paid_amount = total  # Online payments are exact
        elif payment_method == "credit":
            if not customer_name:
                flash("Customer name is required for credit sales.", "danger")
                return redirect(url_for("sales.cart"))
            paid_amount = Decimal("0")  # Credit sales have no immediate payment
        
        # Create sale record
        sale = Sale(
            invoice_no=next_invoice_no(),
            customer_name=customer_name,
            payment_method=payment_method,
            subtotal=subtotal,
            tax=tax,
            discount=discount,
            total=total,
            paid_amount=paid_amount,
            change_due=change_due,
            notes=notes,
            created_by=current_user.id
        )
        
        # Link to customer if exists
        if customer_name:
            customer = Customer.query.filter_by(name=customer_name).first()
            if customer:
                sale.customer_id = customer.id
        
        db.session.add(sale)
        db.session.flush()  # Get sale ID
        
        # Create sale items and update stock
        for cart_item in cart_items:
            item = cart_item['item']
            qty = cart_item['qty']
            unit_price = cart_item['unit_price']
            tax_rate = cart_item['tax_rate']
            
            # Calculate line total with tax
            line_total = unit_price * qty * (1 + tax_rate / Decimal("100"))
            
            # Create sale item
            sale_item = SaleItem(
                sale_id=sale.id,
                item_id=item.id,
                qty=qty,
                unit_price=unit_price,
                tax_rate=tax_rate,
                line_total=line_total
            )
            db.session.add(sale_item)
            
            # Update stock
            item.stock_qty = Decimal(item.stock_qty) - qty
            
            # Create stock movement
            movement = StockMovement(
                item_id=item.id,
                type="sale",
                qty_change=-qty,
                unit_cost=item.cost_price,
                reason=f"Sale {sale.invoice_no}",
                reference_no=sale.invoice_no,
                user_id=current_user.id
            )
            db.session.add(movement)
        
        # Handle payment-specific processing
        if payment_method == "online":
            # Create online payment record
            online_payment = OnlinePayment(
                sale_id=sale.id,
                provider=provider,
                reference=reference,
                amount=total,
                status="captured"
            )
            db.session.add(online_payment)
            
        elif payment_method == "credit":
            # Handle credit account
            credit_account = CreditAccount.query.filter_by(customer_name=customer_name).first()
            if not credit_account:
                credit_account = CreditAccount(
                    customer_name=customer_name,
                    customer_id=sale.customer_id,
                    outstanding=Decimal("0")
                )
                db.session.add(credit_account)
                db.session.flush()
            
            # Create credit transaction
            credit_txn = CreditTxn(
                account_id=credit_account.id,
                sale_id=sale.id,
                type="debit",
                amount=total,
                notes=f"Sale {sale.invoice_no}",
                reference_no=sale.invoice_no,
                user_id=current_user.id
            )
            db.session.add(credit_txn)
            
            # Update outstanding balance
            credit_account.outstanding = Decimal(credit_account.outstanding) + total
        
        # Log audit
        log_audit("create_sale", "sale", sale.id, None, {
            "invoice_no": sale.invoice_no,
            "total": str(sale.total),
            "payment_method": sale.payment_method,
            "customer": sale.customer_name
        })
        
        db.session.commit()
        cache.clear()  # Clear any cached data
        
        flash(f"Sale completed successfully! Invoice: {sale.invoice_no}", "success")
        return redirect(url_for("sales.receipt", sale_id=sale.id))
    
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Error processing sale: {str(e)}")
        flash("An error occurred while processing the sale. Please try again.", "danger")
        return redirect(url_for("sales.cart"))

@sales_bp.route("/quick", methods=["GET", "POST"])
@login_required
def quick_sell():
    form = QuickSaleForm()
    
    if form.validate_on_submit():
        sku = form.sku.data.strip()
        qty = form.qty.data
        payment_method = form.payment_method.data
        paid_amount = form.paid_amount.data or Decimal("0")
        
        # Find item
        item = Item.query.filter_by(sku=sku, is_active=True).first()
        if not item:
            flash(f"Item with SKU '{sku}' not found.", "danger")
            return render_template("sales/quick_sell.html", form=form)
        
        # Check stock
        available_qty = Decimal(item.stock_qty or 0)
        if qty > available_qty:
            flash(f"Insufficient stock. Available: {available_qty}", "danger")
            return render_template("sales/quick_sell.html", form=form)
        
        # Calculate totals
        unit_price = Decimal(item.sale_price)
        tax_rate = Decimal(item.tax_rate)
        subtotal = unit_price * qty
        tax = subtotal * (tax_rate / Decimal("100"))
        total = subtotal + tax
        
        # Get optional credit/customer name from form (credit flow)
        customer_name = request.form.get('credit_name', '').strip() or None

        # Validate payment for cash sales
        change_due = Decimal("0")
        if payment_method == "cash":
            if paid_amount < total:
                flash(f"Insufficient payment. Total: Rs {total:.2f}", "danger")
                form.paid_amount.data = total  # Suggest correct amount
                return render_template("sales/quick_sell.html", form=form)
            change_due = paid_amount - total
        elif payment_method == 'online':
            paid_amount = total
        elif payment_method == 'credit':
            # require a name for credit sales
            if not customer_name:
                flash("Customer name is required for credit sales.", "danger")
                return render_template("sales/quick_sell.html", form=form)
            paid_amount = Decimal("0")  # Credit sales have no immediate payment
        
        # Create sale
        sale = Sale(
            invoice_no=next_invoice_no(),
            customer_name=customer_name,
            payment_method=payment_method,
            subtotal=subtotal,
            tax=tax,
            total=total,
            paid_amount=paid_amount,
            change_due=change_due,
            created_by=current_user.id
        )
        db.session.add(sale)
        db.session.flush()
        
        # Create sale item
        sale_item = SaleItem(
            sale_id=sale.id,
            item_id=item.id,
            qty=qty,
            unit_price=unit_price,
            tax_rate=tax_rate,
            line_total=subtotal + tax
        )
        db.session.add(sale_item)
        
        # Update stock
        item.stock_qty = available_qty - qty
        
        # Create stock movement
        movement = StockMovement(
            item_id=item.id,
            type="sale",
            qty_change=-qty,
            unit_cost=item.cost_price,
            reason=f"Quick sale {sale.invoice_no}",
            reference_no=sale.invoice_no,
            user_id=current_user.id
        )
        db.session.add(movement)
        
        # Log audit
        log_audit("quick_sale", "sale", sale.id, None, {
            "invoice_no": sale.invoice_no,
            "item_sku": sku,
            "qty": str(qty),
            "total": str(total),
            "customer": customer_name
        })

        # Handle credit account records for credit sales
        if payment_method == 'credit':
            credit_account = CreditAccount.query.filter_by(customer_name=customer_name).first()
            if not credit_account:
                credit_account = CreditAccount(
                    customer_name=customer_name,
                    customer_id=sale.customer_id,
                    outstanding=Decimal("0")
                )
                db.session.add(credit_account)
                db.session.flush()

            credit_txn = CreditTxn(
                account_id=credit_account.id,
                sale_id=sale.id,
                type="debit",
                amount=total,
                notes=f"Quick sale {sale.invoice_no}",
                reference_no=sale.invoice_no,
                user_id=current_user.id
            )
            db.session.add(credit_txn)

            # Update outstanding balance
            credit_account.outstanding = Decimal(credit_account.outstanding) + total

        db.session.commit()
        cache.clear()
        
        flash(f"Quick sale completed! Invoice: {sale.invoice_no}", "success")
        return redirect(url_for("sales.receipt", sale_id=sale.id))
    
    return render_template("sales/quick_sell.html", form=form)

@sales_bp.route("/receipt/<int:sale_id>")
@login_required
def receipt(sale_id):
    sale = Sale.query.get_or_404(sale_id)
    
    return render_template("sales/receipt.html", sale=sale)

@sales_bp.route("/list")
@login_required
def sales_list():
    page = request.args.get('page', 1, type=int)
    per_page = current_app.config.get('ITEMS_PER_PAGE', 50)
    
    # Filters
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    payment_method = request.args.get('payment_method')
    customer = request.args.get('customer', '').strip()
    
    # Base query
    sales_query = Sale.query
    
    # Apply filters
    if start_date:
        try:
            start = datetime.strptime(start_date, '%Y-%m-%d').date()
            sales_query = sales_query.filter(func.date(Sale.created_at) >= start)
        except ValueError:
            flash("Invalid start date format.", "warning")
    
    if end_date:
        try:
            end = datetime.strptime(end_date, '%Y-%m-%d').date()
            sales_query = sales_query.filter(func.date(Sale.created_at) <= end)
        except ValueError:
            flash("Invalid end date format.", "warning")
    
    if payment_method:
        sales_query = sales_query.filter(Sale.payment_method == payment_method)
    
    if customer:
        sales_query = sales_query.filter(Sale.customer_name.ilike(f"%{customer}%"))
    
    # Pagination
    sales = sales_query.order_by(Sale.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    # Calculate summary for current filter
    total_sales = sales_query.with_entities(func.sum(Sale.total)).scalar() or 0
    count_sales = sales_query.count()
    
    summary = {
        'total_amount': total_sales,
        'count': count_sales,
        'average': total_sales / count_sales if count_sales > 0 else 0
    }
    
    return render_template(
        "sales/sales_list.html",
        sales=sales,
        summary=summary,
        current_filters={
            'start_date': start_date,
            'end_date': end_date,
            'payment_method': payment_method,
            'customer': customer
        }
    )

@sales_bp.route("/<int:sale_id>")
@login_required
def sale_detail(sale_id):
    sale = Sale.query.get_or_404(sale_id)
    
    # Get customer info if available
    customer = None
    if sale.customer_id:
        customer = Customer.query.get(sale.customer_id)
    
    return render_template("sales/sale_detail.html", sale=sale, customer=customer)

@sales_bp.route("/<int:sale_id>/void", methods=["POST"])
@login_required
def void_sale(sale_id):
    """Void a sale (Manager/Owner only)"""
    if not current_user.is_manager():
        flash("Permission denied.", "danger")
        return redirect(url_for("sales.sale_detail", sale_id=sale_id))
    
    sale = Sale.query.get_or_404(sale_id)
    
    if sale.status != "completed":
        flash("Sale is already voided or cancelled.", "warning")
        return redirect(url_for("sales.sale_detail", sale_id=sale_id))
    
    try:
        # Reverse stock movements
        for sale_item in sale.items:
            item = sale_item.item
            qty = sale_item.qty
            
            # Add stock back
            item.stock_qty = Decimal(item.stock_qty) + qty
            
            # Create reverse stock movement
            movement = StockMovement(
                item_id=item.id,
                type="adjustment",
                qty_change=qty,
                unit_cost=item.cost_price,
                reason=f"Void sale {sale.invoice_no}",
                reference_no=sale.invoice_no,
                user_id=current_user.id
            )
            db.session.add(movement)
        
        # Handle credit account reversal
        if sale.payment_method == "credit" and sale.credit_txn:
            credit_account = sale.credit_txn.account
            credit_account.outstanding = Decimal(credit_account.outstanding) - sale.total
            
            # Create reversal transaction
            reversal_txn = CreditTxn(
                account_id=credit_account.id,
                type="payment",
                amount=sale.total,
                notes=f"Void sale {sale.invoice_no}",
                reference_no=sale.invoice_no,
                user_id=current_user.id
            )
            db.session.add(reversal_txn)
        
        # Mark sale as cancelled
        sale.status = "cancelled"
        
        # Log audit
        log_audit("void_sale", "sale", sale.id, 
                 {"status": "completed"}, 
                 {"status": "cancelled"})
        
        db.session.commit()
        cache.clear()
        
        flash(f"Sale {sale.invoice_no} has been voided successfully.", "success")
    
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Error voiding sale {sale_id}: {str(e)}")
        flash("Error occurred while voiding the sale.", "danger")
    
    return redirect(url_for("sales.sale_detail", sale_id=sale_id))

@sales_bp.route("/today-summary")
@login_required
def today_summary():
    """Show today's sales summary"""
    today = date.today()
    
    # Get today's sales
    today_sales = Sale.query.filter(
        func.date(Sale.created_at) == today,
        Sale.status == "completed"
    ).all()
    
    # Calculate summary
    total_amount = sum(sale.total for sale in today_sales)
    total_count = len(today_sales)
    
    # Group by payment method
    payment_summary = {}
    for sale in today_sales:
        method = sale.payment_method
        if method not in payment_summary:
            payment_summary[method] = {'count': 0, 'amount': Decimal('0')}
        payment_summary[method]['count'] += 1
        payment_summary[method]['amount'] += sale.total
    
    # Top selling items today
    top_items_query = db.session.query(
        SaleItem.item_id,
        func.sum(SaleItem.qty).label('total_qty'),
        func.sum(SaleItem.line_total).label('total_amount')
    ).join(Sale).filter(
        func.date(Sale.created_at) == today,
        Sale.status == "completed"
    ).group_by(SaleItem.item_id).order_by(
        func.sum(SaleItem.qty).desc()
    ).limit(10).all()
    
    top_items = []
    for item_id, qty, amount in top_items_query:
        item = Item.query.get(item_id)
        if item:
            top_items.append({
                'item': item,
                'qty': qty,
                'amount': amount
            })
    
    return render_template(
        "sales/today_summary.html",
        today=today,
        total_amount=total_amount,
        total_count=total_count,
        payment_summary=payment_summary,
        top_items=top_items,
        recent_sales=today_sales[-10:]  # Last 10 sales
    )
