from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_mail import Mail
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_caching import Cache
from config import Config
import os
import logging

# Initialize extensions
db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please log in to access this page."
login_manager.login_message_category = "info"

migrate = Migrate()
mail = Mail()
limiter = Limiter(key_func=get_remote_address)
cache = Cache()

def create_app(config_class=Config):
    # Use project-level templates/static directories (top-level `templates/` and `static/`)
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    template_folder = os.path.join(project_root, 'templates')
    static_folder = os.path.join(project_root, 'static')

    app = Flask(
        __name__,
        instance_relative_config=True,
        template_folder=template_folder,
        static_folder=static_folder,
    )
    app.config.from_object(config_class)
    
    # Set secret key from environment
    app.secret_key = os.environ.get("SESSION_SECRET", "change-me-in-production")
    
    # Ensure instance folder exists
    if not os.path.exists(app.instance_path):
        os.makedirs(app.instance_path)
    
    # Ensure uploads folder exists
    if not os.path.exists(app.config.get('UPLOAD_FOLDER', 'uploads')):
        os.makedirs(app.config.get('UPLOAD_FOLDER', 'uploads'))
    
    # Configure logging
    if not app.debug and not app.testing:
        if not os.path.exists('logs'):
            os.makedirs('logs')
        logging.basicConfig(
            filename='logs/app.log',
            level=logging.INFO,
            format='%(asctime)s %(levelname)s %(name)s %(threadName)s : %(message)s'
        )
    
    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)
    migrate.init_app(app, db)
    mail.init_app(app)
    limiter.init_app(app)
    cache.init_app(app)
    
    # Register blueprints
    from .auth import auth_bp
    from .inventory import inventory_bp
    from .sales import sales_bp
    from .payments import payments_bp
    from .reports import reports_bp
    from .alerts import alerts_bp
    from .customers import customers_bp
    from .suppliers import suppliers_bp
    from .settings import settings_bp
    from .api import api_bp
    
    app.register_blueprint(auth_bp)
    app.register_blueprint(inventory_bp, url_prefix="/inventory")
    app.register_blueprint(sales_bp, url_prefix="/sales")
    app.register_blueprint(payments_bp, url_prefix="/payments")
    app.register_blueprint(reports_bp, url_prefix="/reports")
    app.register_blueprint(alerts_bp, url_prefix="/alerts")
    app.register_blueprint(customers_bp, url_prefix="/customers")
    app.register_blueprint(suppliers_bp, url_prefix="/suppliers")
    app.register_blueprint(settings_bp, url_prefix="/settings")
    
    if app.config.get('ENABLE_API', True):
        app.register_blueprint(api_bp, url_prefix="/api")
    
    @app.route("/")
    def index():
        from flask import redirect, url_for
        return redirect(url_for("reports.dashboard"))
    
    # Error handlers
    @app.errorhandler(404)
    def not_found_error(error):
        from flask import render_template
        return render_template('errors/404.html'), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        from flask import render_template
        db.session.rollback()
        app.logger.error('Server Error: %s', error)
        return render_template('errors/500.html'), 500
    
    @app.errorhandler(429)
    def ratelimit_handler(e):
        from flask import render_template, jsonify, request
        # Try to include a Retry-After header when available from the limiter exception
        retry_after = getattr(e, 'retry_after', None)
        headers = {}
        if retry_after is not None:
            try:
                # Some limiter backends return datetime or int seconds
                if hasattr(retry_after, 'isoformat'):
                    # convert datetime -> seconds until
                    from datetime import datetime
                    seconds = int((retry_after - datetime.utcnow()).total_seconds())
                    headers['Retry-After'] = str(max(seconds, 0))
                else:
                    headers['Retry-After'] = str(int(retry_after))
            except Exception:
                headers['Retry-After'] = str(retry_after)

        if request.path.startswith('/api/'):
            return (jsonify(error="Rate limit exceeded"), 429, headers)
        return (render_template('errors/429.html'), 429, headers)
    
    # Context processors
    @app.context_processor
    def utility_processor():
        from datetime import datetime
        from flask_login import current_user
        def format_currency(amount):
            return f"Rs {float(amount):.2f}" if amount else "Rs 0.00"
        
        def get_user_theme():
            if current_user.is_authenticated:
                return getattr(current_user, 'theme_preference', 'light')
            return 'light'
        
        return dict(
            now=datetime.utcnow(),
            format_currency=format_currency,
            get_user_theme=get_user_theme
        )
    
    def init_db():
        with app.app_context():
            db.create_all()
            from shop.models import User
            from werkzeug.security import generate_password_hash
            if not User.query.filter_by(username="owner").first():
                user = User(
                    username="owner",
                    role="owner",
                    email="owner@shop.local",
                    full_name="Shop Owner",
                    password_hash=generate_password_hash("owner@123"),
                    is_active=True
                )
                db.session.add(user)
                db.session.commit()
                print("Owner user created: owner / owner@123")

    # Initialize database on first run
    if not os.path.exists("instance/shop.db"):
        init_db()
    return app
