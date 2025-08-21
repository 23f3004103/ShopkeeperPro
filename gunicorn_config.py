# Gunicorn configuration for production deployment
bind = "0.0.0.0:5000"
workers = 2
worker_class = "sync"
timeout = 120
keepalive = 2
max_requests = 1000
max_requests_jitter = 100
preload_app = True
capture_output = True
enable_stdio_inheritance = True

# Logging
accesslog = "logs/access.log"
errorlog = "logs/error.log"
loglevel = "info"