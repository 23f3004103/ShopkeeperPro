from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_required, current_user
from .models import User, SystemSetting, AuditLog
from .forms import UserForm, EditUserForm, SystemSettingsForm, BackupForm, RestoreForm
from .utils import create_backup, restore_backup, get_system_stats, log_activity
from . import db, cache
from werkzeug.security import generate_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
import os
import json

settings_bp = Blueprint("settings", __name__, template_folder="templates")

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

@settings_bp.route("/")
@login_required
def settings_home():
    """Settings home page"""
    if not current_user.is_manager():
        flash("Permission denied.", "danger")
        return redirect(url_for("reports.dashboard"))
    
    # Get system statistics
    stats = get_system_stats()
    
    # Get recent audit logs
    recent_logs = AuditLog.query.order_by(AuditLog.at.desc()).limit(10).all()
    
    return render_template(
        "settings/general.html",
        stats=stats,
        recent_logs=recent_logs
    )

@settings_bp.route("/general", methods=["GET", "POST"])
@login_required
def general_settings():
    """General system settings"""
    if not current_user.is_owner():
        flash("Permission denied.", "danger")
        return redirect(url_for("settings.settings_home"))
    
    form = SystemSettingsForm()
    
    if form.validate_on_submit():
        # Update system settings
        settings = {
            'shop_name': form.shop_name.data,
            'shop_address': form.shop_address.data,
            'shop_phone': form.shop_phone.data,
            'shop_email': form.shop_email.data,
            'tax_number': form.tax_number.data,
            'currency_symbol': form.currency_symbol.data,
            'timezone': form.timezone.data,
            'date_format': form.date_format.data,
            'low_stock_threshold': form.low_stock_threshold.data,
            'backup_enabled': form.backup_enabled.data,
            'backup_interval': form.backup_interval.data
        }
        
        for key, value in settings.items():
            if key in ['backup_enabled']:
                SystemSetting.set_setting(key, value, data_type="boolean")
            elif key in ['low_stock_threshold', 'backup_interval']:
                if value is not None:
                    SystemSetting.set_setting(key, value, data_type="integer")
            else:
                if value:
                    SystemSetting.set_setting(key, value)
        
        # Log audit
        log_audit("update_general_settings", None, None, None, settings)
        
        cache.clear()
        flash("General settings updated successfully.", "success")
        return redirect(url_for("settings.general_settings"))
    
    # Populate form with current settings
    current_settings = {
        'shop_name': SystemSetting.get_setting('shop_name', ''),
        'shop_address': SystemSetting.get_setting('shop_address', ''),
        'shop_phone': SystemSetting.get_setting('shop_phone', ''),
        'shop_email': SystemSetting.get_setting('shop_email', ''),
        'tax_number': SystemSetting.get_setting('tax_number', ''),
        'currency_symbol': SystemSetting.get_setting('currency_symbol', 'Rs'),
        'timezone': SystemSetting.get_setting('timezone', 'Asia/Kathmandu'),
        'date_format': SystemSetting.get_setting('date_format', '%Y-%m-%d'),
        'low_stock_threshold': SystemSetting.get_setting('low_stock_threshold', 5),
        'backup_enabled': SystemSetting.get_setting('backup_enabled', False),
        'backup_interval': SystemSetting.get_setting('backup_interval', 24)
    }
    
    # Set form data
    for key, value in current_settings.items():
        if hasattr(form, key):
            getattr(form, key).data = value
    
    return render_template("settings/general.html", form=form, current_settings=current_settings)

@settings_bp.route("/users")
@login_required
def users_list():
    """List all users"""
    if not current_user.is_owner():
        flash("Permission denied.", "danger")
        return redirect(url_for("settings.settings_home"))
    
    page = request.args.get('page', 1, type=int)
    users = User.query.order_by(User.username).paginate(
        page=page, per_page=20, error_out=False
    )
    
    return render_template("settings/users.html", users=users)

@settings_bp.route("/users/create", methods=["GET", "POST"])
@login_required
def create_user():
    """Create new user"""
    if not current_user.is_owner():
        flash("Permission denied.", "danger")
        return redirect(url_for("settings.users_list"))
    
    form = UserForm()
    
    if form.validate_on_submit():
        # Check if username already exists
        existing_user = User.query.filter_by(username=form.username.data).first()
        if existing_user:
            flash("Username already exists.", "danger")
            return render_template("settings/create_user.html", form=form)
        
        # Check if email already exists
        existing_email = User.query.filter_by(email=form.email.data).first()
        if existing_email:
            flash("Email already exists.", "danger")
            return render_template("settings/create_user.html", form=form)
        
        user = User(
            username=form.username.data,
            email=form.email.data,
            full_name=form.full_name.data,
            phone=form.phone.data,
            role=form.role.data,
            is_active=form.is_active.data
        )
        user.set_password(form.password.data)
        
        db.session.add(user)
        db.session.flush()
        
        # Log audit
        log_audit("create_user", "user", user.id, None, {
            "username": user.username,
            "role": user.role,
            "is_active": user.is_active
        })
        
        db.session.commit()
        
        flash(f"User '{user.username}' created successfully.", "success")
        return redirect(url_for("settings.users_list"))
    
    return render_template("settings/create_user.html", form=form)

@settings_bp.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@login_required
def edit_user(user_id):
    """Edit user"""
    if not current_user.is_owner():
        flash("Permission denied.", "danger")
        return redirect(url_for("settings.users_list"))
    
    user = User.query.get_or_404(user_id)
    
    # Prevent editing the current user's own account
    if user.id == current_user.id:
        flash("Cannot edit your own account from here. Use profile settings.", "warning")
        return redirect(url_for("settings.users_list"))
    
    form = EditUserForm(obj=user)
    
    # Store original values for audit
    original_values = {
        "username": user.username,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active
    }
    
    if form.validate_on_submit():
        # Check username uniqueness (excluding current user)
        existing_user = User.query.filter(
            User.username == form.username.data,
            User.id != user.id
        ).first()
        if existing_user:
            flash("Username already exists.", "danger")
            return render_template("settings/edit_user.html", form=form, user=user)
        
        # Check email uniqueness (excluding current user)
        existing_email = User.query.filter(
            User.email == form.email.data,
            User.id != user.id
        ).first()
        if existing_email:
            flash("Email already exists.", "danger")
            return render_template("settings/edit_user.html", form=form, user=user)
        
        # Update user
        user.username = form.username.data
        user.email = form.email.data
        user.full_name = form.full_name.data
        user.phone = form.phone.data
        user.role = form.role.data
        user.is_active = form.is_active.data
        
        # Log audit
        new_values = {
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "is_active": user.is_active
        }
        log_audit("edit_user", "user", user.id, original_values, new_values)
        
        db.session.commit()
        
        flash(f"User '{user.username}' updated successfully.", "success")
        return redirect(url_for("settings.users_list"))
    
    return render_template("settings/edit_user.html", form=form, user=user)

@settings_bp.route("/users/<int:user_id>/delete", methods=["POST"])
@login_required
def delete_user(user_id):
    """Delete user (deactivate)"""
    if not current_user.is_owner():
        flash("Permission denied.", "danger")
        return redirect(url_for("settings.users_list"))
    
    user = User.query.get_or_404(user_id)
    
    # Prevent deleting the current user
    if user.id == current_user.id:
        flash("Cannot delete your own account.", "danger")
        return redirect(url_for("settings.users_list"))
    
    # Soft delete - deactivate user
    user.is_active = False
    
    # Log audit
    log_audit("delete_user", "user", user.id, 
             {"is_active": True}, {"is_active": False})
    
    db.session.commit()
    
    flash(f"User '{user.username}' has been deactivated.", "success")
    return redirect(url_for("settings.users_list"))

@settings_bp.route("/backup", methods=["GET", "POST"])
@login_required
def backup_restore():
    """Database backup and restore"""
    if not current_user.is_owner():
        flash("Permission denied.", "danger")
        return redirect(url_for("settings.settings_home"))
    
    backup_form = BackupForm()
    restore_form = RestoreForm()
    
    # Handle backup
    if backup_form.validate_on_submit() and backup_form.submit.data:
        backup_name = backup_form.backup_name.data or None
        include_uploads = backup_form.include_uploads.data
        
        backup_file = create_backup(backup_name, include_uploads)
        
        if backup_file:
            # Log audit
            log_audit("create_backup", None, None, None, {
                "backup_file": os.path.basename(backup_file),
                "include_uploads": include_uploads
            })
            
            flash(f"Backup created successfully: {os.path.basename(backup_file)}", "success")
        else:
            flash("Backup failed. Please check the logs.", "danger")
        
        return redirect(url_for("settings.backup_restore"))
    
    # Handle restore
    if restore_form.validate_on_submit() and restore_form.submit.data:
        if restore_form.backup_file.data:
            file = restore_form.backup_file.data
            filename = secure_filename(file.filename)
            
            # Save uploaded file temporarily
            temp_path = os.path.join(current_app.config.get('UPLOAD_FOLDER', 'uploads'), filename)
            file.save(temp_path)
            
            try:
                success = restore_backup(temp_path)
                
                if success:
                    # Log audit
                    log_audit("restore_backup", None, None, None, {
                        "backup_file": filename
                    })
                    
                    flash("Database restored successfully. Please restart the application.", "success")
                else:
                    flash("Restore failed. Please check the logs.", "danger")
                
            finally:
                # Clean up temporary file
                if os.path.exists(temp_path):
                    os.remove(temp_path)
        
        return redirect(url_for("settings.backup_restore"))
    
    # Get existing backup files
    backup_folder = current_app.config.get('BACKUP_FOLDER', 'backups')
    backup_files = []
    
    if os.path.exists(backup_folder):
        for filename in os.listdir(backup_folder):
            if filename.endswith('.db'):
                file_path = os.path.join(backup_folder, filename)
                file_size = os.path.getsize(file_path)
                file_date = datetime.fromtimestamp(os.path.getmtime(file_path))
                
                backup_files.append({
                    'filename': filename,
                    'size': file_size,
                    'date': file_date
                })
    
    backup_files.sort(key=lambda x: x['date'], reverse=True)
    
    return render_template(
        "settings/backup.html",
        backup_form=backup_form,
        restore_form=restore_form,
        backup_files=backup_files
    )

@settings_bp.route("/audit-logs")
@login_required
def audit_logs():
    """View audit logs"""
    if not current_user.is_owner():
        flash("Permission denied.", "danger")
        return redirect(url_for("settings.settings_home"))
    
    page = request.args.get('page', 1, type=int)
    user_filter = request.args.get('user', '', type=int)
    action_filter = request.args.get('action', '')
    
    # Build query
    logs_query = AuditLog.query
    
    if user_filter:
        logs_query = logs_query.filter(AuditLog.user_id == user_filter)
    
    if action_filter:
        logs_query = logs_query.filter(AuditLog.action.ilike(f"%{action_filter}%"))
    
    # Pagination
    logs = logs_query.order_by(AuditLog.at.desc()).paginate(
        page=page, per_page=50, error_out=False
    )
    
    # Get users for filter
    users = User.query.order_by(User.username).all()
    
    return render_template(
        "settings/audit_logs.html",
        logs=logs,
        users=users,
        current_filters={
            'user': user_filter,
            'action': action_filter
        }
    )

@settings_bp.route("/system-info")
@login_required
def system_info():
    """Show system information"""
    if not current_user.is_owner():
        flash("Permission denied.", "danger")
        return redirect(url_for("settings.settings_home"))
    
    import sys
    import platform
    
    info = {
        'python_version': sys.version,
        'platform': platform.platform(),
        'flask_version': '2.3.3',  # Current Flask version
        'database_url': current_app.config.get('SQLALCHEMY_DATABASE_URI', '').split('://')[0],
        'debug_mode': current_app.debug,
        'secret_key_set': bool(current_app.config.get('SECRET_KEY')),
        'mail_configured': bool(current_app.config.get('MAIL_SERVER')),
        'cache_type': current_app.config.get('CACHE_TYPE', 'simple')
    }
    
    return render_template("settings/system_info.html", info=info)

