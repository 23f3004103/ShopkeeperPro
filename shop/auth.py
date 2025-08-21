from flask import Blueprint, render_template, redirect, url_for, flash, request, session, current_app
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import check_password_hash
from datetime import datetime
from .forms import LoginForm, ChangePasswordForm, ProfileForm
from .models import User, AuditLog
from . import db, limiter
import logging

auth_bp = Blueprint("auth", __name__, template_folder="templates")

@auth_bp.route("/login", methods=["GET", "POST"])
@limiter.limit(lambda: current_app.config.get('LOGIN_RATE_LIMIT', '5 per minute'))
def login():
    if current_user.is_authenticated:
        return redirect(url_for("reports.dashboard"))
    
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        
        if user and user.check_password(form.password.data):
            if not user.is_active:
                flash("Your account has been deactivated. Please contact the administrator.", "warning")
                return render_template("auth/login.html", form=form)
            
            # Update last login
            user.last_login = datetime.utcnow()
            db.session.commit()
            
            # Log successful login
            audit_log = AuditLog(
                user_id=user.id,
                action="login",
                ip_address=request.remote_addr,
                user_agent=request.headers.get('User-Agent')
            )
            db.session.add(audit_log)
            db.session.commit()
            
            login_user(user, remember=form.remember.data)
            
            next_page = request.args.get('next')
            if next_page and next_page.startswith('/'):
                return redirect(next_page)
            
            flash(f"Welcome back, {user.full_name or user.username}!", "success")
            return redirect(url_for("reports.dashboard"))
        else:
            # Log failed login attempt
            if user:
                logging.warning(f"Failed login attempt for user: {user.username} from IP: {request.remote_addr}")
            else:
                logging.warning(f"Failed login attempt for unknown user: {form.username.data} from IP: {request.remote_addr}")
            
            flash("Invalid username or password.", "danger")
    
    return render_template("auth/login.html", form=form)

@auth_bp.route("/logout")
@login_required
def logout():
    # Log logout
    audit_log = AuditLog(
        user_id=current_user.id,
        action="logout",
        ip_address=request.remote_addr,
        user_agent=request.headers.get('User-Agent')
    )
    db.session.add(audit_log)
    db.session.commit()
    
    logout_user()
    flash("You have been logged out successfully.", "info")
    return redirect(url_for("auth.login"))

@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    form = ProfileForm(obj=current_user)
    
    if form.validate_on_submit():
        current_user.full_name = form.full_name.data
        current_user.email = form.email.data
        current_user.phone = form.phone.data
        current_user.theme_preference = form.theme_preference.data
        
        db.session.commit()
        flash("Profile updated successfully.", "success")
        return redirect(url_for("auth.profile"))
    
    return render_template("auth/profile.html", form=form)

@auth_bp.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    form = ChangePasswordForm()
    
    if form.validate_on_submit():
        if not current_user.check_password(form.current_password.data):
            flash("Current password is incorrect.", "danger")
            return render_template("auth/change_password.html", form=form)
        
        current_user.set_password(form.new_password.data)
        db.session.commit()
        
        # Log password change
        audit_log = AuditLog(
            user_id=current_user.id,
            action="password_change",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent')
        )
        db.session.add(audit_log)
        db.session.commit()
        
        flash("Password changed successfully.", "success")
        return redirect(url_for("auth.profile"))
    
    return render_template("auth/change_password.html", form=form)

@auth_bp.route("/set-theme", methods=["POST"])
@login_required
def set_theme():
    theme = request.form.get('theme', 'light')
    if theme in ['light', 'dark']:
        current_user.theme_preference = theme
        db.session.commit()
        flash(f"Theme changed to {theme} mode.", "success")
    
    return redirect(request.referrer or url_for("reports.dashboard"))
