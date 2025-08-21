from flask import Blueprint, render_template, request, send_file, current_app, jsonify, flash, redirect, url_for
from flask_login import login_required, current_user
from sqlalchemy import func, desc, and_, text
from .models import Item, Sale, SaleItem, Customer, CreditAccount, StockMovement, User
from . import db, cache
from datetime import datetime, timedelta, date
from decimal import Decimal
import io
import csv
import json
from collections import defaultdict

reports_bp = Blueprint("reports", __name__, template_folder="templates")

@reports_bp.route("/dashboard")
@login_required
@cache.cached(timeout=300, key_prefix='dashboard_data')
def dashboard():
    ctx = _gather_dashboard_context()
    return render_template("dashboard.html", **ctx)


def _gather_dashboard_context():
    """Gather and return a context dict for dashboard rendering."""
    now = datetime.utcnow()
    today = now.date()

    # Time periods
    day_ago = now - timedelta(days=1)
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)

    # Sales metrics
    sales_24h = db.session.query(func.coalesce(func.sum(Sale.total), 0)).filter(
        Sale.created_at >= day_ago,
        Sale.status == "completed"
    ).scalar() or 0

    sales_7d = db.session.query(func.coalesce(func.sum(Sale.total), 0)).filter(
        Sale.created_at >= week_ago,
        Sale.status == "completed"
    ).scalar() or 0

    sales_30d = db.session.query(func.coalesce(func.sum(Sale.total), 0)).filter(
        Sale.created_at >= month_ago,
        Sale.status == "completed"
    ).scalar() or 0

    # Transaction counts
    txn_count_24h = Sale.query.filter(
        Sale.created_at >= day_ago,
        Sale.status == "completed"
    ).count()

    txn_count_7d = Sale.query.filter(
        Sale.created_at >= week_ago,
        Sale.status == "completed"
    ).count()

    # Top selling items (last 30 days)
    top_items_query = db.session.query(
        SaleItem.item_id,
        func.sum(SaleItem.qty).label("total_qty"),
        func.sum(SaleItem.line_total).label("total_revenue")
    ).join(Sale).filter(
        Sale.created_at >= month_ago,
        Sale.status == "completed"
    ).group_by(SaleItem.item_id).order_by(
        func.sum(SaleItem.qty).desc()
    ).limit(10).all()

    top_items = []
    for item_id, qty, revenue in top_items_query:
        item = Item.query.get(item_id)
        if item:
            top_items.append({
                'item': item,
                'qty': qty,
                'revenue': revenue
            })

    # Low stock alerts
    low_stock_count = Item.query.filter(
        Item.is_active == True,
        Item.stock_qty <= Item.min_qty
    ).count()

    # Expiring items (next 30 days)
    expiring_soon = Item.query.filter(
        Item.is_active == True,
        Item.expiry_date.isnot(None),
        Item.expiry_date <= today + timedelta(days=30),
        Item.expiry_date >= today
    ).count()

    # Credit accounts summary
    total_outstanding = db.session.query(
        func.coalesce(func.sum(CreditAccount.outstanding), 0)
    ).filter(CreditAccount.is_active == True).scalar() or 0

    overdue_accounts = CreditAccount.query.filter(
        CreditAccount.is_active == True,
        CreditAccount.outstanding > 0
    ).count()

    # Inventory value
    inventory_value = db.session.query(
        func.coalesce(func.sum(Item.stock_qty * Item.cost_price), 0)
    ).filter(Item.is_active == True).scalar() or 0

    # Sales by payment method (last 30 days)
    payment_methods = db.session.query(
        Sale.payment_method,
        func.count(Sale.id).label('count'),
        func.sum(Sale.total).label('total')
    ).filter(
        Sale.created_at >= month_ago,
        Sale.status == "completed"
    ).group_by(Sale.payment_method).all()
    payment_methods = [
        {
            'payment_method': pm[0],
            'count': int(pm[1] or 0),
            'total': float(pm[2] or 0)
        }
        for pm in payment_methods
    ]

    # Daily sales for the last 7 days (for chart)
    daily_sales = []
    for i in range(7):
        target_date = today - timedelta(days=i)
        sales_amount = db.session.query(func.coalesce(func.sum(Sale.total), 0)).filter(
            func.date(Sale.created_at) == target_date,
            Sale.status == "completed"
        ).scalar() or 0
        daily_sales.append({
            'date': target_date.strftime('%Y-%m-%d'),
            'amount': float(sales_amount)
        })
    daily_sales.reverse()

    # Category performance (last 30 days)
    category_performance = db.session.query(
        Item.category,
        func.sum(SaleItem.qty).label('qty_sold'),
        func.sum(SaleItem.line_total).label('revenue')
    ).join(SaleItem).join(Sale).filter(
        Sale.created_at >= month_ago,
        Sale.status == "completed",
        Item.category.isnot(None)
    ).group_by(Item.category).order_by(
        func.sum(SaleItem.line_total).desc()
    ).limit(10).all()
    category_performance = [
        {
            'category': cp[0],
            'qty_sold': int(cp[1] or 0),
            'revenue': float(cp[2] or 0)
        }
        for cp in category_performance
    ]

    # Recent activities
    recent_sales = Sale.query.filter_by(status="completed").order_by(
        desc(Sale.created_at)
    ).limit(5).all()

    recent_stock_movements = StockMovement.query.order_by(
        desc(StockMovement.at)
    ).limit(5).all()

    return {
        'sales_24h': sales_24h,
        'sales_7d': sales_7d,
        'sales_30d': sales_30d,
        'txn_count_24h': txn_count_24h,
        'txn_count_7d': txn_count_7d,
        'low_stock_count': low_stock_count,
        'expiring_soon': expiring_soon,
        'inventory_value': inventory_value,
        'total_outstanding': total_outstanding,
        'overdue_accounts': overdue_accounts,
        'top_items': top_items,
        'payment_methods': payment_methods,
        'daily_sales': daily_sales,
        'category_performance': category_performance,
        'recent_sales': recent_sales,
        'recent_stock_movements': recent_stock_movements
    }


# Debug route to render dashboard without requiring login (local dev only)
@reports_bp.route("/dashboard-debug")
def dashboard_debug():
    """Render dashboard without login for local debug/visual verification."""
    # Only allow when running in DEBUG mode to avoid exposing data in production
    try:
        if not current_app.debug:
            return redirect(url_for('.dashboard'))
    except Exception:
        # If current_app is not available for some reason, fall back to normal dashboard
        return redirect(url_for('.dashboard'))

    ctx = _gather_dashboard_context()
    return render_template("dashboard.html", **ctx)



@reports_bp.route("/analytics")
@login_required
def analytics():
    """Advanced analytics page with detailed charts and reports"""
    # Date range from request
    start_date_str = request.args.get('start_date')
    end_date_str = request.args.get('end_date')
    
    # Default to last 30 days
    end_date = date.today()
    start_date = end_date - timedelta(days=30)
    
    if start_date_str:
        try:
            start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        except ValueError:
            pass
    
    if end_date_str:
        try:
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
        except ValueError:
            pass
    
    # Sales trend data
    sales_trend = []
    current_date = start_date
    while current_date <= end_date:
        daily_sales = db.session.query(func.coalesce(func.sum(Sale.total), 0)).filter(
            func.date(Sale.created_at) == current_date,
            Sale.status == "completed"
        ).scalar() or 0
        
        daily_count = Sale.query.filter(
            func.date(Sale.created_at) == current_date,
            Sale.status == "completed"
        ).count()
        
        sales_trend.append({
            'date': current_date.strftime('%Y-%m-%d'),
            'amount': float(daily_sales),
            'count': daily_count
        })
        current_date += timedelta(days=1)
    
    # Payment method distribution
    payment_dist = db.session.query(
        Sale.payment_method,
        func.count(Sale.id).label('count'),
        func.sum(Sale.total).label('total')
    ).filter(
        func.date(Sale.created_at).between(start_date, end_date),
        Sale.status == "completed"
    ).group_by(Sale.payment_method).all()
    
    # Hourly sales pattern (average)
    hourly_pattern = db.session.query(
        func.extract('hour', Sale.created_at).label('hour'),
        func.avg(Sale.total).label('avg_amount'),
        func.count(Sale.id).label('count')
    ).filter(
        func.date(Sale.created_at).between(start_date, end_date),
        Sale.status == "completed"
    ).group_by(func.extract('hour', Sale.created_at)).order_by('hour').all()
    
    # Top customers by revenue
    top_customers = db.session.query(
        Sale.customer_name,
        func.count(Sale.id).label('visit_count'),
        func.sum(Sale.total).label('total_spent')
    ).filter(
        func.date(Sale.created_at).between(start_date, end_date),
        Sale.status == "completed",
        Sale.customer_name.isnot(None)
    ).group_by(Sale.customer_name).order_by(
        func.sum(Sale.total).desc()
    ).limit(10).all()
    
    # Category performance
    category_performance = db.session.query(
        Item.category,
        func.sum(SaleItem.qty).label('qty_sold'),
        func.sum(SaleItem.line_total).label('revenue'),
        func.count(func.distinct(SaleItem.item_id)).label('unique_items')
    ).join(SaleItem).join(Sale).filter(
        func.date(Sale.created_at).between(start_date, end_date),
        Sale.status == "completed",
        Item.category.isnot(None)
    ).group_by(Item.category).order_by(
        func.sum(SaleItem.line_total).desc()
    ).all()
    
    # Stock movement analysis
    stock_movements = db.session.query(
        StockMovement.type,
        func.count(StockMovement.id).label('count'),
        func.sum(func.abs(StockMovement.qty_change)).label('total_qty')
    ).filter(
        func.date(StockMovement.at).between(start_date, end_date)
    ).group_by(StockMovement.type).all()
    
    return render_template(
        "reports/analytics.html",
        start_date=start_date,
        end_date=end_date,
    sales_trend=sales_trend,
        payment_dist=payment_dist,
        hourly_pattern=list(hourly_pattern),
        top_customers=top_customers,
        category_performance=category_performance,
        stock_movements=stock_movements
    )

@reports_bp.route("/export")
@login_required
def export_page():
    """Export options page"""
    return render_template("reports/export.html")

@reports_bp.route("/export/sales")
@login_required
def export_sales():
    """Export sales data to CSV"""
    # Get parameters
    start_date_str = request.args.get("start_date")
    end_date_str = request.args.get("end_date")
    payment_method = request.args.get("payment_method")
    detailed = request.args.get("detailed", "false").lower() == "true"
    
    # Build query
    query = Sale.query.filter_by(status="completed")
    
    if start_date_str:
        try:
            start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
            query = query.filter(Sale.created_at >= start_date)
        except ValueError:
            pass
    
    if end_date_str:
        try:
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d') + timedelta(days=1)
            query = query.filter(Sale.created_at < end_date)
        except ValueError:
            pass
    
    if payment_method:
        query = query.filter(Sale.payment_method == payment_method)
    
    sales = query.order_by(Sale.created_at).all()
    
    # Create CSV
    output = io.StringIO()
    writer = csv.writer(output)
    
    if detailed:
        # Detailed export with line items
        headers = [
            "invoice_no", "date", "time", "customer_name", "payment_method",
            "item_sku", "item_name", "qty", "unit_price", "tax_rate", "line_total",
            "sale_subtotal", "sale_tax", "sale_discount", "sale_total", "notes"
        ]
        writer.writerow(headers)
        
        for sale in sales:
            for item in sale.items:
                writer.writerow([
                    sale.invoice_no,
                    sale.created_at.strftime('%Y-%m-%d'),
                    sale.created_at.strftime('%H:%M:%S'),
                    sale.customer_name or "",
                    sale.payment_method,
                    item.item.sku,
                    item.item.name,
                    float(item.qty),
                    float(item.unit_price),
                    float(item.tax_rate),
                    float(item.line_total),
                    float(sale.subtotal),
                    float(sale.tax),
                    float(sale.discount),
                    float(sale.total),
                    sale.notes or ""
                ])
    else:
        # Summary export
        headers = [
            "invoice_no", "date", "time", "customer_name", "payment_method",
            "subtotal", "tax", "discount", "total", "paid_amount", "change_due", "notes"
        ]
        writer.writerow(headers)
        
        for sale in sales:
            writer.writerow([
                sale.invoice_no,
                sale.created_at.strftime('%Y-%m-%d'),
                sale.created_at.strftime('%H:%M:%S'),
                sale.customer_name or "",
                sale.payment_method,
                float(sale.subtotal),
                float(sale.tax),
                float(sale.discount),
                float(sale.total),
                float(sale.paid_amount),
                float(sale.change_due),
                sale.notes or ""
            ])
    
    output.seek(0)
    
    filename = f"sales_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    
    return send_file(
        io.BytesIO(output.getvalue().encode()),
        mimetype="text/csv",
        as_attachment=True,
        download_name=filename
    )

@reports_bp.route("/export/inventory")
@login_required
def export_inventory():
    """Export inventory data to CSV"""
    items = Item.query.filter_by(is_active=True).order_by(Item.name).all()
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    headers = [
        "sku", "name", "description", "category", "unit", "cost_price",
        "sale_price", "tax_rate", "stock_qty", "min_qty", "max_qty",
        "stock_value", "expiry_date", "supplier", "location", "notes"
    ]
    writer.writerow(headers)
    
    for item in items:
        stock_value = float(item.stock_qty or 0) * float(item.cost_price or 0)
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
            stock_value,
            item.expiry_date.isoformat() if item.expiry_date else "",
            item.supplier or "",
            item.location or "",
            (item.notes or "").replace("\n", " ")
        ])
    
    output.seek(0)
    
    filename = f"inventory_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    
    return send_file(
        io.BytesIO(output.getvalue().encode()),
        mimetype="text/csv",
        as_attachment=True,
        download_name=filename
    )

@reports_bp.route("/api/dashboard-data")
@login_required
def dashboard_api():
    """API endpoint for dashboard data (for AJAX updates)"""
    now = datetime.utcnow()
    today = now.date()
    week_ago = now - timedelta(days=7)
    
    # Quick metrics
    sales_today = db.session.query(func.coalesce(func.sum(Sale.total), 0)).filter(
        func.date(Sale.created_at) == today,
        Sale.status == "completed"
    ).scalar() or 0
    
    sales_week = db.session.query(func.coalesce(func.sum(Sale.total), 0)).filter(
        Sale.created_at >= week_ago,
        Sale.status == "completed"
    ).scalar() or 0
    
    low_stock = Item.query.filter(
        Item.is_active == True,
        Item.stock_qty <= Item.min_qty
    ).count()
    
    pending_orders = 0  # Placeholder for future purchase order feature
    
    return jsonify({
        'sales_today': float(sales_today),
        'sales_week': float(sales_week),
        'low_stock_count': low_stock,
        'pending_orders': pending_orders,
        'timestamp': now.isoformat()
    })

@reports_bp.route("/profit-loss")
@login_required
def profit_loss():
    """Profit & Loss report"""
    if not current_user.can_edit_cost():
        flash("Access denied. Cost information required for P&L reports.", "danger")
        return redirect(url_for("reports.dashboard"))
    
    # Date range
    start_date_str = request.args.get('start_date')
    end_date_str = request.args.get('end_date')
    
    end_date = date.today()
    start_date = end_date - timedelta(days=30)
    
    if start_date_str:
        try:
            start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        except ValueError:
            pass
    
    if end_date_str:
        try:
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
        except ValueError:
            pass
    
    # Calculate revenue and COGS
    revenue_data = db.session.query(
        func.sum(Sale.total).label('total_revenue'),
        func.sum(Sale.tax).label('total_tax'),
        func.sum(Sale.discount).label('total_discount')
    ).filter(
        func.date(Sale.created_at).between(start_date, end_date),
        Sale.status == "completed"
    ).first()
    
    # Calculate COGS
    cogs_data = db.session.query(
        func.sum(SaleItem.qty * Item.cost_price).label('total_cogs')
    ).join(Item).join(Sale).filter(
        func.date(Sale.created_at).between(start_date, end_date),
        Sale.status == "completed"
    ).first()
    
    revenue = float(revenue_data.total_revenue or 0)
    tax_collected = float(revenue_data.total_tax or 0)
    discounts_given = float(revenue_data.total_discount or 0)
    cogs = float(cogs_data.total_cogs or 0)
    
    gross_profit = revenue - cogs
    gross_margin = (gross_profit / revenue * 100) if revenue > 0 else 0
    
    # Category-wise profit analysis
    category_profit = db.session.query(
        Item.category,
        func.sum(SaleItem.line_total).label('revenue'),
        func.sum(SaleItem.qty * Item.cost_price).label('cogs')
    ).join(Item).join(Sale).filter(
        func.date(Sale.created_at).between(start_date, end_date),
        Sale.status == "completed",
        Item.category.isnot(None)
    ).group_by(Item.category).all()
    
    return render_template(
        "reports/profit_loss.html",
        start_date=start_date,
        end_date=end_date,
        revenue=revenue,
        tax_collected=tax_collected,
        discounts_given=discounts_given,
        cogs=cogs,
        gross_profit=gross_profit,
        gross_margin=gross_margin,
        category_profit=category_profit
    )
