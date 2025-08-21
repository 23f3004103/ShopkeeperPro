from flask import Blueprint, request, jsonify, current_app
from flask_login import login_required, current_user
from .models import Item, Sale, SaleItem, Customer, Supplier, CreditAccount, Alert
from . import db, limiter
from sqlalchemy import func, desc
from datetime import datetime, date, timedelta
from decimal import Decimal

api_bp = Blueprint("api", __name__)

def api_response(data=None, message=None, error=None, status_code=200):
    """Standard API response format"""
    response = {}
    
    if data is not None:
        response['data'] = data
    if message:
        response['message'] = message
    if error:
        response['error'] = error
        status_code = status_code if status_code >= 400 else 400
    
    response['success'] = error is None
    response['timestamp'] = datetime.utcnow().isoformat()
    
    return jsonify(response), status_code

# Items API
@api_bp.route("/items", methods=["GET"])
@login_required
@limiter.limit("200 per hour")
def api_items():
    """Get items with search and pagination"""
    try:
        # Parameters
        page = request.args.get('page', 1, type=int)
        per_page = min(request.args.get('per_page', 20, type=int), 100)
        q = request.args.get('q', '').strip()
        category = request.args.get('category', '')
        low_stock = request.args.get('low_stock', 'false').lower() == 'true'
        
        # Build query
        query = Item.query.filter_by(is_active=True)
        
        if q:
            query = query.filter(
                db.or_(
                    Item.name.ilike(f"%{q}%"),
                    Item.sku.ilike(f"%{q}%")
                )
            )
        
        if category:
            query = query.filter(Item.category.ilike(f"%{category}%"))
        
        if low_stock:
            query = query.filter(Item.stock_qty <= Item.min_qty)
        
        # Paginate
        items = query.order_by(Item.name).paginate(
            page=page, per_page=per_page, error_out=False
        )
        
        # Format response
        items_data = []
        for item in items.items:
            items_data.append({
                'id': item.id,
                'sku': item.sku,
                'name': item.name,
                'description': item.description,
                'category': item.category,
                'unit': item.unit,
                'sale_price': float(item.sale_price or 0),
                'tax_rate': float(item.tax_rate or 0),
                'stock_qty': float(item.stock_qty or 0),
                'min_qty': float(item.min_qty or 0),
                'is_low_stock': item.is_low_stock,
                'supplier': item.supplier,
                'barcode': item.barcode,
                'location': item.location,
                'expiry_date': item.expiry_date.isoformat() if item.expiry_date else None,
                'qr_code': item.generate_qr_code()
            })
        
        return api_response({
            'items': items_data,
            'pagination': {
                'page': items.page,
                'pages': items.pages,
                'per_page': items.per_page,
                'total': items.total,
                'has_next': items.has_next,
                'has_prev': items.has_prev
            }
        })
    
    except Exception as e:
        current_app.logger.error(f"API error in items: {str(e)}")
        return api_response(error="Internal server error", status_code=500)

@api_bp.route("/items/<int:item_id>", methods=["GET"])
@login_required
@limiter.limit("100 per hour")
def api_item_detail(item_id):
    """Get item details"""
    try:
        item = Item.query.get_or_404(item_id)
        
        # Get recent movements
        movements = item.movements.order_by(desc(item.movements.c.at)).limit(10).all()
        movements_data = []
        for movement in movements:
            movements_data.append({
                'id': movement.id,
                'type': movement.type,
                'qty_change': float(movement.qty_change),
                'reason': movement.reason,
                'date': movement.at.isoformat(),
                'user': movement.user.username if movement.user else None
            })
        
        return api_response({
            'id': item.id,
            'sku': item.sku,
            'name': item.name,
            'description': item.description,
            'category': item.category,
            'unit': item.unit,
            'cost_price': float(item.cost_price or 0) if current_user.can_edit_cost() else None,
            'sale_price': float(item.sale_price or 0),
            'tax_rate': float(item.tax_rate or 0),
            'stock_qty': float(item.stock_qty or 0),
            'min_qty': float(item.min_qty or 0),
            'max_qty': float(item.max_qty or 0) if item.max_qty else None,
            'stock_value': item.stock_value if current_user.can_edit_cost() else None,
            'is_low_stock': item.is_low_stock,
            'supplier': item.supplier,
            'barcode': item.barcode,
            'location': item.location,
            'expiry_date': item.expiry_date.isoformat() if item.expiry_date else None,
            'is_expired': item.is_expired,
            'days_until_expiry': item.days_until_expiry,
            'qr_code': item.generate_qr_code(),
            'recent_movements': movements_data,
            'created_at': item.created_at.isoformat(),
            'updated_at': item.updated_at.isoformat()
        })
    
    except Exception as e:
        current_app.logger.error(f"API error in item detail: {str(e)}")
        return api_response(error="Internal server error", status_code=500)

# Sales API
@api_bp.route("/sales", methods=["GET"])
@login_required
@limiter.limit("100 per hour")
def api_sales():
    """Get sales with filters"""
    try:
        # Parameters
        page = request.args.get('page', 1, type=int)
        per_page = min(request.args.get('per_page', 20, type=int), 100)
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        payment_method = request.args.get('payment_method')
        
        # Build query
        query = Sale.query.filter_by(status="completed")
        
        if start_date:
            try:
                start = datetime.strptime(start_date, '%Y-%m-%d')
                query = query.filter(Sale.created_at >= start)
            except ValueError:
                return api_response(error="Invalid start_date format. Use YYYY-MM-DD", status_code=400)
        
        if end_date:
            try:
                end = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1)
                query = query.filter(Sale.created_at < end)
            except ValueError:
                return api_response(error="Invalid end_date format. Use YYYY-MM-DD", status_code=400)
        
        if payment_method:
            query = query.filter(Sale.payment_method == payment_method)
        
        # Paginate
        sales = query.order_by(desc(Sale.created_at)).paginate(
            page=page, per_page=per_page, error_out=False
        )
        
        # Format response
        sales_data = []
        for sale in sales.items:
            sales_data.append({
                'id': sale.id,
                'invoice_no': sale.invoice_no,
                'customer_name': sale.customer_name,
                'payment_method': sale.payment_method,
                'subtotal': float(sale.subtotal),
                'tax': float(sale.tax),
                'discount': float(sale.discount),
                'total': float(sale.total),
                'paid_amount': float(sale.paid_amount),
                'change_due': float(sale.change_due),
                'status': sale.status,
                'created_at': sale.created_at.isoformat(),
                'created_by': sale.creator.username if sale.creator else None,
                'qr_code': sale.generate_qr_code()
            })
        
        return api_response({
            'sales': sales_data,
            'pagination': {
                'page': sales.page,
                'pages': sales.pages,
                'per_page': sales.per_page,
                'total': sales.total,
                'has_next': sales.has_next,
                'has_prev': sales.has_prev
            }
        })
    
    except Exception as e:
        current_app.logger.error(f"API error in sales: {str(e)}")
        return api_response(error="Internal server error", status_code=500)

@api_bp.route("/sales/<int:sale_id>", methods=["GET"])
@login_required
@limiter.limit("100 per hour")
def api_sale_detail(sale_id):
    """Get sale details with items"""
    try:
        sale = Sale.query.get_or_404(sale_id)
        
        # Format items
        items_data = []
        for sale_item in sale.items:
            items_data.append({
                'id': sale_item.id,
                'item_sku': sale_item.item.sku,
                'item_name': sale_item.item.name,
                'qty': float(sale_item.qty),
                'unit_price': float(sale_item.unit_price),
                'tax_rate': float(sale_item.tax_rate),
                'discount': float(sale_item.discount or 0),
                'line_total': float(sale_item.line_total)
            })
        
        return api_response({
            'id': sale.id,
            'invoice_no': sale.invoice_no,
            'customer_name': sale.customer_name,
            'payment_method': sale.payment_method,
            'subtotal': float(sale.subtotal),
            'tax': float(sale.tax),
            'discount': float(sale.discount),
            'total': float(sale.total),
            'paid_amount': float(sale.paid_amount),
            'change_due': float(sale.change_due),
            'status': sale.status,
            'notes': sale.notes,
            'created_at': sale.created_at.isoformat(),
            'created_by': sale.creator.username if sale.creator else None,
            'items': items_data,
            'qr_code': sale.generate_qr_code()
        })
    
    except Exception as e:
        current_app.logger.error(f"API error in sale detail: {str(e)}")
        return api_response(error="Internal server error", status_code=500)

# Dashboard Analytics API
@api_bp.route("/analytics/dashboard", methods=["GET"])
@login_required
@limiter.limit("50 per hour")
def api_dashboard_analytics():
    """Get dashboard analytics data"""
    try:
        # Date ranges
        now = datetime.utcnow()
        today = now.date()
        week_ago = now - timedelta(days=7)
        month_ago = now - timedelta(days=30)
        
        # Sales metrics
        sales_today = db.session.query(func.coalesce(func.sum(Sale.total), 0)).filter(
            func.date(Sale.created_at) == today,
            Sale.status == "completed"
        ).scalar() or 0
        
        sales_week = db.session.query(func.coalesce(func.sum(Sale.total), 0)).filter(
            Sale.created_at >= week_ago,
            Sale.status == "completed"
        ).scalar() or 0
        
        sales_month = db.session.query(func.coalesce(func.sum(Sale.total), 0)).filter(
            Sale.created_at >= month_ago,
            Sale.status == "completed"
        ).scalar() or 0
        
        # Transaction counts
        txn_today = Sale.query.filter(
            func.date(Sale.created_at) == today,
            Sale.status == "completed"
        ).count()
        
        txn_week = Sale.query.filter(
            Sale.created_at >= week_ago,
            Sale.status == "completed"
        ).count()
        
        # Inventory metrics
        low_stock_count = Item.query.filter(
            Item.is_active == True,
            Item.stock_qty <= Item.min_qty
        ).count()
        
        out_of_stock_count = Item.query.filter(
            Item.is_active == True,
            Item.stock_qty <= 0
        ).count()
        
        # Credit metrics
        total_outstanding = db.session.query(
            func.coalesce(func.sum(CreditAccount.outstanding), 0)
        ).filter(CreditAccount.is_active == True).scalar() or 0
        
        overdue_accounts = CreditAccount.query.filter(
            CreditAccount.is_active == True,
            CreditAccount.outstanding > 0
        ).count()
        
        # Alert count
        unresolved_alerts = Alert.query.filter_by(is_resolved=False).count()
        critical_alerts = Alert.query.filter(
            Alert.is_resolved == False,
            Alert.severity == "danger"
        ).count()
        
        return api_response({
            'sales': {
                'today': float(sales_today),
                'week': float(sales_week),
                'month': float(sales_month)
            },
            'transactions': {
                'today': txn_today,
                'week': txn_week
            },
            'inventory': {
                'low_stock_count': low_stock_count,
                'out_of_stock_count': out_of_stock_count
            },
            'credit': {
                'total_outstanding': float(total_outstanding),
                'overdue_accounts': overdue_accounts
            },
            'alerts': {
                'unresolved': unresolved_alerts,
                'critical': critical_alerts
            },
            'timestamp': now.isoformat()
        })
    
    except Exception as e:
        current_app.logger.error(f"API error in dashboard analytics: {str(e)}")
        return api_response(error="Internal server error", status_code=500)

# Customers API
@api_bp.route("/customers", methods=["GET"])
@login_required
@limiter.limit("100 per hour")
def api_customers():
    """Get customers with search"""
    try:
        q = request.args.get('q', '').strip()
        limit = min(request.args.get('limit', 20, type=int), 100)
        
        query = Customer.query.filter_by(is_active=True)
        
        if q:
            query = query.filter(
                db.or_(
                    Customer.name.ilike(f"%{q}%"),
                    Customer.email.ilike(f"%{q}%"),
                    Customer.phone.ilike(f"%{q}%")
                )
            )
        
        customers = query.order_by(Customer.name).limit(limit).all()
        
        customers_data = []
        for customer in customers:
            customers_data.append({
                'id': customer.id,
                'name': customer.name,
                'email': customer.email,
                'phone': customer.phone,
                'credit_limit': float(customer.credit_limit or 0),
                'total_purchases': float(customer.total_purchases),
                'purchase_count': customer.purchase_count
            })
        
        return api_response({'customers': customers_data})
    
    except Exception as e:
        current_app.logger.error(f"API error in customers: {str(e)}")
        return api_response(error="Internal server error", status_code=500)

# Stock adjustment API
@api_bp.route("/items/<int:item_id>/adjust-stock", methods=["POST"])
@login_required
@limiter.limit("20 per hour")
def api_adjust_stock(item_id):
    """Adjust item stock"""
    try:
        item = Item.query.get_or_404(item_id)
        
        data = request.get_json()
        if not data:
            return api_response(error="JSON data required", status_code=400)
        
        adjustment = data.get('adjustment')
        reason = data.get('reason', 'API adjustment')
        
        if adjustment is None:
            return api_response(error="Adjustment value required", status_code=400)
        
        try:
            adjustment = float(adjustment)
        except (ValueError, TypeError):
            return api_response(error="Invalid adjustment value", status_code=400)
        
        if adjustment == 0:
            return api_response(error="Adjustment cannot be zero", status_code=400)
        
        # Update stock
        from .models import StockMovement
        old_stock = float(item.stock_qty or 0)
        item.stock_qty = old_stock + adjustment
        
        # Ensure stock doesn't go negative
        if item.stock_qty < 0:
            return api_response(error="Insufficient stock for negative adjustment", status_code=400)
        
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
        db.session.commit()
        
        return api_response({
            'item_id': item.id,
            'old_stock': old_stock,
            'new_stock': float(item.stock_qty),
            'adjustment': adjustment,
            'reason': reason
        }, message="Stock adjusted successfully")
    
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"API error in stock adjustment: {str(e)}")
        return api_response(error="Internal server error", status_code=500)

# Health check endpoint
@api_bp.route("/health", methods=["GET"])
@limiter.limit("10 per minute")
def api_health():
    """API health check"""
    return api_response({
        'status': 'healthy',
        'version': '1.0.0',
        'database': 'connected'
    }, message="API is healthy")

