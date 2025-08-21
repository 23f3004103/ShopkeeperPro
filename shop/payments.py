from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_required, current_user
from decimal import Decimal
from datetime import datetime, date, timedelta
from .models import CreditAccount, CreditTxn, Customer, Sale, AuditLog
from .forms import CreditAccountForm, CreditPaymentForm
from . import db, cache
from sqlalchemy import func, desc
import json

payments_bp = Blueprint("payments", __name__, template_folder="templates")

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

@payments_bp.route("/credit")
@login_required
def credit_accounts():
    page = request.args.get('page', 1, type=int)
    per_page = current_app.config.get('ITEMS_PER_PAGE', 50)
    
    # Filters
    q = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "")  # all, active, overdue
    
    # Base query
    accounts_query = CreditAccount.query.filter_by(is_active=True)
    
    # Apply search filter
    if q:
        accounts_query = accounts_query.filter(
            db.or_(
                CreditAccount.customer_name.ilike(f"%{q}%"),
                CreditAccount.email.ilike(f"%{q}%"),
                CreditAccount.phone.ilike(f"%{q}%")
            )
        )
    
    # Apply status filter
    if status_filter == "overdue":
        # Consider accounts with outstanding > 0 as overdue
        accounts_query = accounts_query.filter(CreditAccount.outstanding > 0)
    elif status_filter == "active":
        accounts_query = accounts_query.filter(CreditAccount.outstanding > 0)
    
    # Pagination
    accounts = accounts_query.order_by(
        desc(CreditAccount.outstanding),
        CreditAccount.customer_name
    ).paginate(page=page, per_page=per_page, error_out=False)
    
    # Calculate summary
    total_outstanding = db.session.query(
        func.coalesce(func.sum(CreditAccount.outstanding), 0)
    ).filter(CreditAccount.is_active == True).scalar() or 0
    
    overdue_count = db.session.query(func.count(CreditAccount.id)).filter(
        CreditAccount.is_active == True,
        CreditAccount.outstanding > 0
    ).scalar() or 0
    
    summary = {
        'total_outstanding': total_outstanding,
        'overdue_count': overdue_count,
        'total_accounts': accounts.total
    }
    
    return render_template(
        "payments/credit_accounts.html", 
        accounts=accounts,
        summary=summary,
        current_filters={
            'q': q,
            'status': status_filter
        }
    )

@payments_bp.route("/credit/<int:account_id>", methods=["GET", "POST"])
@login_required
def account_detail(account_id):
    account = CreditAccount.query.get_or_404(account_id)
    
    # Handle payment form
    if request.method == "POST":
        try:
            amount = Decimal(request.form.get("amount", "0") or "0")
            notes = request.form.get("notes", "").strip() or "Payment received"
            reference = request.form.get("reference", "").strip()
            
            if amount <= 0:
                flash("Payment amount must be greater than zero.", "danger")
                return redirect(url_for("payments.account_detail", account_id=account_id))
            
            if amount > account.outstanding:
                flash(f"Payment amount cannot exceed outstanding balance of Rs {account.outstanding:.2f}", "warning")
                return redirect(url_for("payments.account_detail", account_id=account_id))
            
            # Create payment transaction
            txn = CreditTxn(
                account_id=account.id,
                type="payment",
                amount=amount,
                notes=notes,
                reference_no=reference,
                user_id=current_user.id
            )
            db.session.add(txn)
            
            # Update outstanding balance
            old_outstanding = account.outstanding
            account.outstanding = Decimal(account.outstanding) - amount
            
            # Log audit
            log_audit("credit_payment", "credit_account", account.id,
                     {"outstanding": str(old_outstanding)},
                     {"outstanding": str(account.outstanding)})
            
            db.session.commit()
            cache.clear()
            
            flash(f"Payment of Rs {amount:.2f} recorded successfully.", "success")
            return redirect(url_for("payments.account_detail", account_id=account_id))
        
        except (ValueError, TypeError) as e:
            flash("Invalid payment amount.", "danger")
        except Exception as e:
            db.session.rollback()
            current_app.logger.error(f"Error recording payment: {str(e)}")
            flash("Error occurred while recording payment.", "danger")
    
    # Get transactions with pagination
    page = request.args.get('page', 1, type=int)
    txns = account.txns.order_by(desc(CreditTxn.at)).paginate(
        page=page, per_page=20, error_out=False
    )
    
    # Get related sales
    sales = Sale.query.filter_by(customer_name=account.customer_name).order_by(
        desc(Sale.created_at)
    ).limit(10).all()
    
    # Get customer info if linked
    customer = None
    if account.customer_id:
        customer = Customer.query.get(account.customer_id)
    
    return render_template(
        "payments/account_detail.html",
        account=account,
        txns=txns,
        sales=sales,
        customer=customer
    )

@payments_bp.route("/credit/create", methods=["GET", "POST"])
@login_required
def create_credit_account():
    if not current_user.is_manager():
        flash("Permission denied.", "danger")
        return redirect(url_for("payments.credit_accounts"))
    
    form = CreditAccountForm()
    
    # Populate customer choices
    customers = Customer.query.filter_by(is_active=True).order_by(Customer.name).all()
    form.customer_id.choices = [(0, "Select Customer")] + [(c.id, c.name) for c in customers]
    
    if form.validate_on_submit():
        # Check if account already exists for this customer
        existing = None
        if form.customer_id.data:
            existing = CreditAccount.query.filter_by(customer_id=form.customer_id.data).first()
        else:
            existing = CreditAccount.query.filter_by(customer_name=form.customer_name.data).first()
        
        if existing:
            flash("Credit account already exists for this customer.", "danger")
            return render_template("payments/create_credit_account.html", form=form)
        
        # Create new account
        account = CreditAccount(
            customer_name=form.customer_name.data,
            customer_id=form.customer_id.data if form.customer_id.data else None,
            phone=form.phone.data,
            email=form.email.data,
            credit_limit=form.credit_limit.data or Decimal("0"),
            outstanding=Decimal("0")
        )
        
        db.session.add(account)
        
        # Log audit
        log_audit("create_credit_account", "credit_account", None, None, {
            "customer_name": account.customer_name,
            "credit_limit": str(account.credit_limit)
        })
        
        db.session.commit()
        cache.clear()
        
        flash(f"Credit account created for {account.customer_name}.", "success")
        return redirect(url_for("payments.account_detail", account_id=account.id))
    
    return render_template("payments/create_credit_account.html", form=form)

@payments_bp.route("/credit/<int:account_id>/edit", methods=["GET", "POST"])
@login_required
def edit_credit_account(account_id):
    if not current_user.is_manager():
        flash("Permission denied.", "danger")
        return redirect(url_for("payments.account_detail", account_id=account_id))
    
    account = CreditAccount.query.get_or_404(account_id)
    form = CreditAccountForm(obj=account)
    
    # Store original values for audit
    original_values = {
        "customer_name": account.customer_name,
        "credit_limit": str(account.credit_limit),
        "phone": account.phone,
        "email": account.email
    }
    
    # Populate customer choices
    customers = Customer.query.filter_by(is_active=True).order_by(Customer.name).all()
    form.customer_id.choices = [(0, "Select Customer")] + [(c.id, c.name) for c in customers]
    
    if form.validate_on_submit():
        # Update account
        account.customer_name = form.customer_name.data
        account.customer_id = form.customer_id.data if form.customer_id.data else None
        account.phone = form.phone.data
        account.email = form.email.data
        account.credit_limit = form.credit_limit.data or Decimal("0")
        
        # Log audit
        new_values = {
            "customer_name": account.customer_name,
            "credit_limit": str(account.credit_limit),
            "phone": account.phone,
            "email": account.email
        }
        log_audit("edit_credit_account", "credit_account", account.id, original_values, new_values)
        
        db.session.commit()
        cache.clear()
        
        flash("Credit account updated successfully.", "success")
        return redirect(url_for("payments.account_detail", account_id=account.id))
    
    return render_template("payments/edit_credit_account.html", form=form, account=account)

@payments_bp.route("/credit/<int:account_id>/adjust", methods=["POST"])
@login_required
def adjust_credit_balance(account_id):
    """Adjust credit balance (Manager/Owner only)"""
    if not current_user.is_manager():
        flash("Permission denied.", "danger")
        return redirect(url_for("payments.account_detail", account_id=account_id))
    
    account = CreditAccount.query.get_or_404(account_id)
    
    try:
        adjustment = Decimal(request.form.get("adjustment", "0") or "0")
        notes = request.form.get("notes", "").strip() or "Balance adjustment"
        
        if adjustment == 0:
            flash("Adjustment amount cannot be zero.", "danger")
            return redirect(url_for("payments.account_detail", account_id=account_id))
        
        # Create adjustment transaction
        txn_type = "adjustment"
        if adjustment > 0:
            txn_type = "debit"  # Increase outstanding
        else:
            txn_type = "payment"  # Decrease outstanding
            adjustment = abs(adjustment)
        
        txn = CreditTxn(
            account_id=account.id,
            type=txn_type,
            amount=adjustment,
            notes=notes,
            user_id=current_user.id
        )
        db.session.add(txn)
        
        # Update balance
        old_outstanding = account.outstanding
        if txn_type == "debit":
            account.outstanding = Decimal(account.outstanding) + adjustment
        else:
            account.outstanding = Decimal(account.outstanding) - adjustment
        
        # Ensure balance doesn't go negative
        if account.outstanding < 0:
            account.outstanding = Decimal("0")
        
        # Log audit
        log_audit("adjust_credit_balance", "credit_account", account.id,
                 {"outstanding": str(old_outstanding)},
                 {"outstanding": str(account.outstanding)})
        
        db.session.commit()
        cache.clear()
        
        flash(f"Credit balance adjusted by Rs {adjustment:.2f}.", "success")
    
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Error adjusting credit balance: {str(e)}")
        flash("Error occurred while adjusting balance.", "danger")
    
    return redirect(url_for("payments.account_detail", account_id=account_id))

@payments_bp.route("/credit/<int:account_id>/statement")
@login_required
def account_statement(account_id):
    """Generate account statement"""
    account = CreditAccount.query.get_or_404(account_id)
    
    # Date range from request
    start_date_str = request.args.get('start_date')
    end_date_str = request.args.get('end_date')
    
    # Default to last 3 months if no dates provided
    end_date = date.today()
    start_date = end_date - timedelta(days=90)
    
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
    
    # Get transactions in date range
    txns = account.txns.filter(
        func.date(CreditTxn.at) >= start_date,
        func.date(CreditTxn.at) <= end_date
    ).order_by(CreditTxn.at).all()
    
    # Get related sales in date range
    sales = Sale.query.filter(
        Sale.customer_name == account.customer_name,
        func.date(Sale.created_at) >= start_date,
        func.date(Sale.created_at) <= end_date
    ).order_by(Sale.created_at).all()
    
    # Calculate opening balance
    opening_balance = Decimal("0")
    opening_txns = account.txns.filter(
        func.date(CreditTxn.at) < start_date
    ).all()
    
    for txn in opening_txns:
        if txn.type == "debit":
            opening_balance += txn.amount
        else:  # payment
            opening_balance -= txn.amount
    
    if opening_balance < 0:
        opening_balance = Decimal("0")
    
    return render_template(
        "payments/account_statement.html",
        account=account,
        txns=txns,
        sales=sales,
        start_date=start_date,
        end_date=end_date,
        opening_balance=opening_balance
    )

@payments_bp.route("/overdue-report")
@login_required
def overdue_report():
    """Show overdue accounts report"""
    # Get overdue accounts
    overdue_accounts = CreditAccount.query.filter(
        CreditAccount.is_active == True,
        CreditAccount.outstanding > 0
    ).order_by(desc(CreditAccount.outstanding)).all()
    
    # Calculate aging
    today = date.today()
    aged_accounts = []
    
    for account in overdue_accounts:
        # Get oldest unpaid transaction
        oldest_debit = account.txns.filter(
            CreditTxn.type == "debit"
        ).order_by(CreditTxn.at).first()
        
        days_overdue = 0
        if oldest_debit:
            delta = today - oldest_debit.at.date()
            days_overdue = delta.days
        
        # Categorize by age
        age_category = "Current"
        if days_overdue > 90:
            age_category = "90+ days"
        elif days_overdue > 60:
            age_category = "60-90 days"
        elif days_overdue > 30:
            age_category = "30-60 days"
        elif days_overdue > 0:
            age_category = "1-30 days"
        
        aged_accounts.append({
            'account': account,
            'days_overdue': days_overdue,
            'age_category': age_category
        })
    
    # Group by age category
    age_summary = {}
    for item in aged_accounts:
        category = item['age_category']
        if category not in age_summary:
            age_summary[category] = {'count': 0, 'amount': Decimal('0')}
        age_summary[category]['count'] += 1
        age_summary[category]['amount'] += item['account'].outstanding
    
    return render_template(
        "payments/overdue_report.html",
        aged_accounts=aged_accounts,
        age_summary=age_summary
    )
