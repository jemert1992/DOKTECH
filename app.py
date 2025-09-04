import os
import logging
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

# Configure logging
logging.basicConfig(level=logging.DEBUG)

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)

# Create the app
app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET", "dev-secret-key")
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

# Initialize CSRF protection
csrf = CSRFProtect(app)

# Initialize rate limiting
limiter = Limiter(
    app=app,
    key_func=get_remote_address,
    default_limits=["1000 per hour"],
    storage_uri="memory://"
)

# Configure the database
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///documents.db")
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_recycle": 300,
    "pool_pre_ping": True,
    "pool_timeout": 30,
    "connect_args": {
        "connect_timeout": 60,
        "options": "-c statement_timeout=600000"  # 10 minutes for long operations
    }
}

# File upload configuration - increased for bulk uploads
app.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024  # 500MB max for bulk uploads
app.config['UPLOAD_FOLDER'] = 'uploads'

# Additional settings for large file handling
app.config['MAX_FORM_MEMORY_SIZE'] = None  # No limit on form data in memory
app.config['MAX_FORM_PARTS'] = 10000  # Allow many form parts for bulk uploads

# Create upload directory if it doesn't exist
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Initialize the app with the extension
db.init_app(app)

with app.app_context():
    # Import models, auth, and routes
    import models
    import auth
    import routes
    import routes_health  # Health and diagnostic endpoints
    
    # Create all tables
    db.create_all()
    
    # Start background cleanup service
    try:
        from cleanup_service import schedule_cleanup
        schedule_cleanup()
        logging.info("Background cleanup service started")
    except Exception as e:
        logging.warning(f"Failed to start cleanup service: {e}")
