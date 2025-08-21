from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from flask_mail import Message
from datetime import date, timedelta, datetime
from .models import Item, CreditAccount, Alert, User, SystemSetting
from .forms import AlertForm
from . import db, mail
import logging

alerts_bp = Blueprint("alerts", __name__, template_folder="templates")

def create_alert(alert_type, title, message, severity="info", item_id=None, account_id=None, user_id=None, due_date=None):
    """Create a new alert"""
    alert = Alert(
        type=alert_type,
        title=title,
        message=message,
        severity=severity,
        item_id=item_id,
        account_id=account_id,
        user_id=user_id,
        due_date=due_date
    )
    db.session.add(alert)
    return alert

def send_email_alert(alert, recipients=None):
    """Send email notification for alert"""
    try:
        if not recipients:
            # Get admin email from settings
            admin_email = SystemSetting.get_setting('admin_email')
            if not admin_email:
                return False
            recipients = [admin_email]
        
        subject = f"Shop Alert: {alert.title}"
        
        msg = Message(
            subject=subject,
            recipients=recipients,
            body=f"""
Alert Details:
Type: {alert.type}
Severity: {alert.severity}
Message: {alert.message}
Created: {alert.created_at}

Please check the system for more details.
            """
        )
        
        mail.send(msg)
        return True
    
    except Exception as e:
        logging.error(f"Failed to send email alert: {str(e)}")
        return False

def recalc_alerts_all():
    """Recalculate all automatic alerts"""
    # Clear unresolved automatic alerts (keep manual ones)
    Alert.query.filter(
        Alert.is_resolved == False,
        Alert.type.in_(['low_stock', 'expiry', 'credit_overdue', 'out_of_stock'])
    ).delete()
    
    alerts_created = 0
    
    # Low stock alerts
    low_stock_items = Item.query.filter(
        Item.is_active == True,
        Item.stock_qty <= Item.min_qty,
        Item.stock_qty > 0
    ).all()
    
    for item in low_stock_items:
        alert = create_alert(
            alert_type="low_stock",
            title=f"Low Stock: {item.name}",
            message=f"Item '{item.name}' (SKU: {item.sku}) is running low. Current stock: {item.stock_qty}, Minimum: {item.min_qty}",
            severity="warning",
            item_id=item.id
        )
        alerts_created += 1
    
    # Out of stock alerts
    out_of_stock_items = Item.query.filter(
        Item.is_active == True,
        Item.stock_qty <= 0
    ).all()
    
    for item in out_of_stock_items:
        alert = create_alert(
            alert_type="out_of_stock",
            title=f"Out of Stock: {item.name}",
            message=f"Item '{item.name}' (SKU: {item.sku}) is out of stock. Immediate restocking required.",
            severity="danger",
            item_id=item.id
        )
        alerts_created += 1
    
    # Expiry alerts
    expiry_threshold = SystemSetting.get_setting('expiry_alert_days', 14)
    soon_date = date.today() + timedelta(days=expiry_threshold)
    
    expiring_items = Item.query.filter(
        Item.is_active == True,
        Item.expiry_date.isnot(None),
        Item.expiry_date <= soon_date,
        Item.expiry_date >= date.today()
    ).all()
    
    for item in expiring_items:
        days_left = (item.expiry_date - date.today()).days
        severity = "danger" if days_left <= 3 else "warning"
        
        alert = create_alert(
            alert_type="expiry",
            title=f"Expiring Soon: {item.name}",
            message=f"Item '{item.name}' (SKU: {item.sku}) expires on {item.expiry_date} ({days_left} days left)",
            severity=severity,
            item_id=item.id,
            due_date=item.expiry_date
        )
        alerts_created += 1
    
    # Expired items
    expired_items = Item.query.filter(
        Item.is_active == True,
        Item.expiry_date < date.today()
    ).all()
    
    for item in expired_items:
        alert = create_alert(
            alert_type="expiry",
            title=f"EXPIRED: {item.name}",
            message=f"Item '{item.name}' (SKU: {item.sku}) expired on {item.expiry_date}. Remove from sale immediately.",
            severity="danger",
            item_id=item.id,
            due_date=item.expiry_date
        )
        alerts_created += 1
    
    # Credit overdue alerts
    overdue_threshold = SystemSetting.get_setting('credit_overdue_days', 30)
    overdue_date = date.today() - timedelta(days=overdue_threshold)
    
    overdue_accounts = CreditAccount.query.filter(
        CreditAccount.is_active == True,
        CreditAccount.outstanding > 0
    ).all()
    
    for account in overdue_accounts:
        # Check if account has old unpaid transactions
        oldest_txn = account.txns.filter_by(type="debit").order_by(account.txns.c.at).first()
        if oldest_txn and oldest_txn.at.date() <= overdue_date:
            days_overdue = (date.today() - oldest_txn.at.date()).days
            
            alert = create_alert(
                alert_type="credit_overdue",
                title=f"Overdue Payment: {account.customer_name}",
                message=f"Customer '{account.customer_name}' has outstanding amount of Rs {account.outstanding} (overdue by {days_overdue} days)",
                severity="warning",
                account_id=account.id
            )
            alerts_created += 1
    
    # High outstanding balance alerts
    high_balance_threshold = SystemSetting.get_setting('high_balance_threshold', 10000)
    high_balance_accounts = CreditAccount.query.filter(
        CreditAccount.is_active == True,
        CreditAccount.outstanding > high_balance_threshold
    ).all()
    
    for account in high_balance_accounts:
        alert = create_alert(
            alert_type="high_balance",
            title=f"High Outstanding: {account.customer_name}",
            message=f"Customer '{account.customer_name}' has high outstanding balance of Rs {account.outstanding}",
            severity="info",
            account_id=account.id
        )
        alerts_created += 1
    
    db.session.commit()
    
    # Send email notifications for critical alerts if enabled
    email_alerts_enabled = SystemSetting.get_setting('email_alerts_enabled', False)
    if email_alerts_enabled:
        critical_alerts = Alert.query.filter(
            Alert.is_resolved == False,
            Alert.severity == "danger",
            Alert.created_at >= datetime.utcnow() - timedelta(minutes=5)  # Only recent alerts
        ).all()
        
        for alert in critical_alerts:
            send_email_alert(alert)
    
    return alerts_created

@alerts_bp.route("/")
@login_required
def alerts_page():
    """Main alerts page"""
    # Auto-recalculate alerts
    recalc_alerts_all()
    
    # Get filter parameters
    alert_type = request.args.get('type', '')
    severity = request.args.get('severity', '')
    status = request.args.get('status', 'unresolved')  # unresolved, resolved, all
    
    # Build query
    alerts_query = Alert.query
    
    if alert_type:
        alerts_query = alerts_query.filter(Alert.type == alert_type)
    
    if severity:
        alerts_query = alerts_query.filter(Alert.severity == severity)
    
    if status == 'resolved':
        alerts_query = alerts_query.filter(Alert.is_resolved == True)
    elif status == 'unresolved':
        alerts_query = alerts_query.filter(Alert.is_resolved == False)
    
    # Pagination
    page = request.args.get('page', 1, type=int)
    alerts = alerts_query.order_by(
        Alert.severity.desc(),
        Alert.created_at.desc()
    ).paginate(page=page, per_page=50, error_out=False)
    
    # Get alert summary
    alert_summary = db.session.query(
        Alert.severity,
        db.func.count(Alert.id).label('count')
    ).filter(Alert.is_resolved == False).group_by(Alert.severity).all()
    
    summary = {severity: count for severity, count in alert_summary}
    
    return render_template(
        "alerts/alerts.html",
        alerts=alerts,
        summary=summary,
        current_filters={
            'type': alert_type,
            'severity': severity,
            'status': status
        }
    )

@alerts_bp.route("/create", methods=["GET", "POST"])
@login_required
def create_manual_alert():
    """Create manual alert"""
    if not current_user.is_manager():
        flash("Permission denied.", "danger")
        return redirect(url_for("alerts.alerts_page"))
    
    form = AlertForm()
    
    if form.validate_on_submit():
        alert = create_alert(
            alert_type="manual",
            title=form.title.data,
            message=form.message.data,
            severity=form.severity.data,
            user_id=current_user.id,
            due_date=form.due_date.data
        )
        
        db.session.commit()
        
        # Send email if critical
        if form.severity.data == "danger":
            send_email_alert(alert)
        
        flash("Alert created successfully.", "success")
        return redirect(url_for("alerts.alerts_page"))
    
    return render_template("alerts/create_alert.html", form=form)

@alerts_bp.route("/<int:alert_id>/resolve", methods=["POST"])
@login_required
def resolve_alert(alert_id):
    """Mark alert as resolved"""
    alert = Alert.query.get_or_404(alert_id)
    
    if not alert.is_resolved:
        alert.is_resolved = True
        alert.resolved_at = datetime.utcnow()
        alert.resolved_by = current_user.id
        db.session.commit()
        
        flash("Alert marked as resolved.", "success")
    
    return redirect(url_for("alerts.alerts_page"))

@alerts_bp.route("/<int:alert_id>/unresolve", methods=["POST"])
@login_required
def unresolve_alert(alert_id):
    """Mark alert as unresolved"""
    if not current_user.is_manager():
        flash("Permission denied.", "danger")
        return redirect(url_for("alerts.alerts_page"))
    
    alert = Alert.query.get_or_404(alert_id)
    
    if alert.is_resolved:
        alert.is_resolved = False
        alert.resolved_at = None
        alert.resolved_by = None
        db.session.commit()
        
        flash("Alert marked as unresolved.", "info")
    
    return redirect(url_for("alerts.alerts_page"))

@alerts_bp.route("/<int:alert_id>/delete", methods=["POST"])
@login_required
def delete_alert(alert_id):
    """Delete alert"""
    if not current_user.is_manager():
        flash("Permission denied.", "danger")
        return redirect(url_for("alerts.alerts_page"))
    
    alert = Alert.query.get_or_404(alert_id)
    db.session.delete(alert)
    db.session.commit()
    
    flash("Alert deleted.", "success")
    return redirect(url_for("alerts.alerts_page"))

@alerts_bp.route("/api/count")
@login_required
def alert_count_api():
    """API endpoint for unresolved alert count"""
    count = Alert.query.filter_by(is_resolved=False).count()
    critical_count = Alert.query.filter(
        Alert.is_resolved == False,
        Alert.severity == "danger"
    ).count()
    
    return jsonify({
        'total': count,
        'critical': critical_count
    })

@alerts_bp.route("/api/recalculate", methods=["POST"])
@login_required
def recalculate_api():
    """API endpoint to trigger alert recalculation"""
    if not current_user.is_manager():
        return jsonify({'error': 'Permission denied'}), 403
    
    try:
        alerts_created = recalc_alerts_all()
        return jsonify({
            'success': True,
            'alerts_created': alerts_created,
            'message': f'{alerts_created} alerts updated'
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@alerts_bp.route("/bulk-resolve", methods=["POST"])
@login_required
def bulk_resolve():
    """Bulk resolve alerts"""
    if not current_user.is_manager():
        flash("Permission denied.", "danger")
        return redirect(url_for("alerts.alerts_page"))
    
    alert_ids = request.form.getlist('alert_ids')
    if not alert_ids:
        flash("No alerts selected.", "warning")
        return redirect(url_for("alerts.alerts_page"))
    
    resolved_count = 0
    for alert_id in alert_ids:
        alert = Alert.query.get(alert_id)
        if alert and not alert.is_resolved:
            alert.is_resolved = True
            alert.resolved_at = datetime.utcnow()
            alert.resolved_by = current_user.id
            resolved_count += 1
    
    db.session.commit()
    flash(f"{resolved_count} alerts marked as resolved.", "success")
    return redirect(url_for("alerts.alerts_page"))

@alerts_bp.route("/settings", methods=["GET", "POST"])
@login_required
def alert_settings():
    """Alert settings page"""
    if not current_user.is_owner():
        flash("Permission denied.", "danger")
        return redirect(url_for("alerts.alerts_page"))
    
    if request.method == "POST":
        # Update alert settings
        settings = {
            'expiry_alert_days': request.form.get('expiry_alert_days', 14),
            'credit_overdue_days': request.form.get('credit_overdue_days', 30),
            'high_balance_threshold': request.form.get('high_balance_threshold', 10000),
            'email_alerts_enabled': request.form.get('email_alerts_enabled') == 'on',
            'admin_email': request.form.get('admin_email', '')
        }
        
        for key, value in settings.items():
            if key == 'email_alerts_enabled':
                SystemSetting.set_setting(key, value, data_type="boolean")
            elif key in ['expiry_alert_days', 'credit_overdue_days', 'high_balance_threshold']:
                SystemSetting.set_setting(key, int(value), data_type="integer")
            else:
                SystemSetting.set_setting(key, value)
        
        flash("Alert settings updated successfully.", "success")
        return redirect(url_for("alerts.alert_settings"))
    
    # Get current settings
    settings = {
        'expiry_alert_days': SystemSetting.get_setting('expiry_alert_days', 14),
        'credit_overdue_days': SystemSetting.get_setting('credit_overdue_days', 30),
        'high_balance_threshold': SystemSetting.get_setting('high_balance_threshold', 10000),
        'email_alerts_enabled': SystemSetting.get_setting('email_alerts_enabled', False),
        'admin_email': SystemSetting.get_setting('admin_email', '')
    }
    
    return render_template("alerts/settings.html", settings=settings)
