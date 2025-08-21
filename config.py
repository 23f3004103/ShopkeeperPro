import os
from datetime import timedelta

class Config:
    # Basic Flask configuration
    SECRET_KEY = os.environ.get("SECRET_KEY", "change-me-in-production")
    
    # Database configuration
    BASE_DIR = os.path.abspath(os.path.dirname(__file__))
    default_sqlite = os.path.join(BASE_DIR, "instance", "shop.db")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", 
        f"sqlite:///{default_sqlite.replace(chr(92), '/')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_recycle": 300,
        "pool_pre_ping": True,
    }
    
    # Security
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = None
    PERMANENT_SESSION_LIFETIME = timedelta(hours=24)
    
    # Application settings
    TIMEZONE = os.environ.get("TIMEZONE", "Asia/Kathmandu")
    EXPIRY_SOON_DAYS = int(os.environ.get("EXPIRY_SOON_DAYS", "14"))
    CREDIT_OVERDUE_DAYS = int(os.environ.get("CREDIT_OVERDUE_DAYS", "30"))
    DEBUG = os.environ.get("DEBUG", "True").lower() == "true"
    
    # Mail configuration
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "smtp.gmail.com")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", "587"))
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "True").lower() == "true"
    MAIL_USE_SSL = os.environ.get("MAIL_USE_SSL", "False").lower() == "true"
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD")
    MAIL_DEFAULT_SENDER = os.environ.get("MAIL_DEFAULT_SENDER", MAIL_USERNAME)
    ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@example.com")
    
    # Rate limiting
    RATELIMIT_STORAGE_URL = os.environ.get("REDIS_URL", "memory://")
    API_RATE_LIMIT = os.environ.get("API_RATE_LIMIT", "100 per hour")
    # Login rate limit (can be overridden with env var LOGIN_RATE_LIMIT)
    LOGIN_RATE_LIMIT = os.environ.get("LOGIN_RATE_LIMIT", "10 per minute")
    
    # Caching
    CACHE_TYPE = os.environ.get("CACHE_TYPE", "simple")
    CACHE_DEFAULT_TIMEOUT = 300
    CACHE_REDIS_URL = os.environ.get("REDIS_URL")
    
    # File uploads
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB max file size
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
    
    # Backup settings
    BACKUP_INTERVAL_HOURS = int(os.environ.get("BACKUP_INTERVAL_HOURS", "24"))
    BACKUP_FOLDER = os.path.join(BASE_DIR, "backups")
    
    # API settings
    ENABLE_API = os.environ.get("ENABLE_API", "True").lower() == "true"
    
    # Pagination
    ITEMS_PER_PAGE = 50
    
    # Theme settings
    DEFAULT_THEME = "light"
    
class DevelopmentConfig(Config):
    DEBUG = True
    
class ProductionConfig(Config):
    DEBUG = False
    
class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig
}
