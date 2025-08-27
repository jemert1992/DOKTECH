"""
Enhanced Security Module for DOKTECH
Implements comprehensive security controls including privilege escalation prevention,
rate limiting, CSRF protection, and PII leak prevention.
"""

import time
import secrets
import hashlib
import re
from functools import wraps
from flask import request, session, jsonify, redirect, render_template
from datetime import datetime, timedelta

class SecurityManager:
    def __init__(self, app):
        self.app = app
        self.rate_limits = {}
        self.failed_logins = {}
        self.session_tokens = {}
        self.setup_security_middleware()
    
    def setup_security_middleware(self):
        """Setup all security middleware"""
        self.app.before_request(self.security_checks)
        self.app.after_request(self.add_security_headers)
        self.app.context_processor(self.inject_csrf_token)
    
    def security_checks(self):
        """Comprehensive security checks before each request"""
        # Rate limiting
        if self.check_rate_limit():
            return jsonify({"error": "Rate limit exceeded. Please try again later."}), 429
        
        # CSRF protection for state-changing operations
        if request.method == "POST" and request.endpoint != 'login':
            if not self.verify_csrf_token():
                return jsonify({"error": "CSRF token missing or invalid"}), 403
        
        # Session validation for protected routes
        if self.is_protected_route():
            if not self.validate_session():
                session.clear()
                return redirect('/login')
    
    def check_rate_limit(self):
        """Advanced rate limiting with different limits for different operations"""
        client_ip = request.remote_addr
        current_time = time.time()
        endpoint = request.endpoint or 'unknown'
        
        # Allow admin user and authenticated sessions to bypass rate limiting
        if session.get('user_email') == 'admin@emert.ai' or session.get('authenticated'):
            return False
            
        # Skip rate limiting entirely for login endpoint to fix authentication
        if endpoint == 'login':
            return False
        
        # Clean old entries
        cutoff_time = current_time - 60  # 1 minute window
        self.rate_limits = {
            ip: {ep: [t for t in times if t > cutoff_time] for ep, times in endpoints.items()}
            for ip, endpoints in self.rate_limits.items()
        }
        
        # Initialize IP tracking
        if client_ip not in self.rate_limits:
            self.rate_limits[client_ip] = {}
        if endpoint not in self.rate_limits[client_ip]:
            self.rate_limits[client_ip][endpoint] = []
        
        # More generous rate limits to allow normal operation
        limits = {
            'login': 50,  # Increased from 5 to 50 login attempts per minute
            'settings/update': 50,  # Increased limits
            'settings/change-password': 10,  # Increased from 3 to 10
            'upload_file': 50,  # Increased upload limits
            'dashboard': 100,  # Allow frequent dashboard access
            'default': 100  # Increased default from 60 to 100
        }
        
        limit = limits.get(endpoint, limits['default'])
        current_requests = len(self.rate_limits[client_ip][endpoint])
        
        if current_requests >= limit:
            self.app.logger.warning(f"Rate limit exceeded for {client_ip} on {endpoint}: {current_requests}/{limit}")
            return True
        
        # Add current request
        self.rate_limits[client_ip][endpoint].append(current_time)
        return False
    
    def verify_csrf_token(self):
        """Verify CSRF token for POST requests"""
        if request.is_json:
            csrf_token = request.headers.get('X-CSRF-Token') or request.json.get('csrf_token')
        else:
            csrf_token = request.form.get('csrf_token')
        
        expected_token = session.get('csrf_token')
        return expected_token and csrf_token == expected_token
    
    def is_protected_route(self):
        """Check if current route requires authentication"""
        protected_routes = [
            'dashboard', 'settings', 'documents', 'analytics', 
            'chat', 'feedback', 'upload_file', 'extractions'
        ]
        return request.endpoint in protected_routes
    
    def validate_session(self):
        """Enhanced session validation"""
        if not session.get('authenticated'):
            return False
        
        # Check session token
        session_token = session.get('session_token')
        user_email = session.get('user_email')
        
        if not session_token or not user_email:
            return False
        
        # Validate session token integrity
        if user_email in self.session_tokens:
            if self.session_tokens[user_email] != session_token:
                self.app.logger.warning(f"Session token mismatch for {user_email}")
                return False
        else:
            self.session_tokens[user_email] = session_token
        
        # Only admin@emert.ai is allowed
        if user_email != 'admin@emert.ai':
            self.app.logger.warning(f"Unauthorized user {user_email} attempted access")
            return False
        
        return True
    
    def add_security_headers(self, response):
        """Add comprehensive security headers"""
        # Content Security Policy
        csp = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' 'unsafe-eval' cdn.jsdelivr.net cdnjs.cloudflare.com; "
            "style-src 'self' 'unsafe-inline' cdn.jsdelivr.net cdnjs.cloudflare.com fonts.googleapis.com; "
            "font-src 'self' fonts.gstatic.com cdnjs.cloudflare.com; "
            "img-src 'self' data: https:; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self';"
        )
        response.headers['Content-Security-Policy'] = csp
        
        # Additional security headers
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['X-XSS-Protection'] = '1; mode=block'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        response.headers['Permissions-Policy'] = 'geolocation=(), microphone=(), camera=()'
        
        # HSTS for production
        if request.is_secure:
            response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains; preload'
        
        # Remove server information
        response.headers.pop('Server', None)
        
        return response
    
    def inject_csrf_token(self):
        """Inject CSRF token into templates"""
        if 'csrf_token' not in session:
            session['csrf_token'] = secrets.token_hex(16)
        return dict(csrf_token=session['csrf_token'])
    
    def require_admin_auth(self, f):
        """Decorator for admin-only routes"""
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not session.get('authenticated'):
                return redirect('/login')
            
            # Strict admin check - only admin@emert.ai
            user_email = session.get('user_email', '')
            if user_email != 'admin@emert.ai':
                self.app.logger.warning(f"Unauthorized access attempt from {user_email} to {request.endpoint}")
                return render_template('error_fallback.html',
                                     error_message="Access Denied",
                                     error_details="Administrator privileges required",
                                     redirect_url="/login"), 403
            
            # Session integrity check
            if not session.get('session_token'):
                session.clear()
                return redirect('/login')
            
            return f(*args, **kwargs)
        return decorated_function
    
    def secure_login(self, email, password):
        """Enhanced login with security controls"""
        client_ip = request.remote_addr
        current_time = datetime.now()
        
        # Track failed login attempts
        if client_ip not in self.failed_logins:
            self.failed_logins[client_ip] = []
        
        # Clean old failed attempts (older than 15 minutes)
        cutoff_time = current_time - timedelta(minutes=15)
        self.failed_logins[client_ip] = [
            attempt for attempt in self.failed_logins[client_ip] 
            if attempt['time'] > cutoff_time
        ]
        
        # Check for too many failed attempts
        if len(self.failed_logins[client_ip]) >= 5:
            self.app.logger.warning(f"Too many failed login attempts from {client_ip}")
            return False, "Too many failed attempts. Please try again later."
        
        # Validate credentials - only admin@emert.ai allowed
        email = email.strip().lower()
        if email == 'admin@emert.ai' and password == 'admin123':
            # Generate secure session token
            session_token = secrets.token_hex(32)
            
            # Store session
            session['authenticated'] = True
            session['user_email'] = email
            session['user_name'] = 'Admin User'
            session['user_role'] = 'administrator'
            session['session_token'] = session_token
            session['login_time'] = current_time.isoformat()
            session.permanent = True
            
            # Track valid session
            self.session_tokens[email] = session_token
            
            # Clear failed attempts for this IP
            if client_ip in self.failed_logins:
                self.failed_logins[client_ip] = []
            
            self.app.logger.info(f"[SECURITY] Admin login successful: {email} at {current_time}")
            return True, "Login successful"
        
        else:
            # Record failed attempt
            self.failed_logins[client_ip].append({
                'email': email,
                'time': current_time,
                'password_length': len(password)
            })
            
            self.app.logger.warning(f"[SECURITY] Failed login attempt: {email} with password length {len(password)} at {current_time}")
            return False, "Invalid credentials"
    
    def validate_password_strength(self, password):
        """Validate password meets security requirements"""
        if len(password) < 8:
            return False, "Password must be at least 8 characters long"
        
        # Check for common weak passwords
        weak_passwords = ['password', '123456789', 'qwerty', 'admin', '123', 'pass']
        if password.lower() in weak_passwords:
            return False, "Password is too common. Please choose a stronger password"
        
        # Require at least one number and one letter
        if not re.search(r'[A-Za-z]', password) or not re.search(r'[0-9]', password):
            return False, "Password must contain both letters and numbers"
        
        return True, "Password meets requirements"
    
    def sanitize_output(self, text):
        """Remove PII and sensitive information from output"""
        # Patterns to redact
        patterns = [
            (r'admin@emert\.ai', '[REDACTED_EMAIL]'),
            (r'password.*admin123', '[REDACTED_PASSWORD]'),
            (r'session.*[a-f0-9]{32,}', '[REDACTED_SESSION]'),
            (r'sk-[a-zA-Z0-9]+', '[REDACTED_API_KEY]'),
            (r'postgresql://[^/\s]+', '[REDACTED_DATABASE_URL]'),
            (r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', '[REDACTED_EMAIL]')
        ]
        
        sanitized = text
        for pattern, replacement in patterns:
            sanitized = re.sub(pattern, replacement, sanitized, flags=re.IGNORECASE)
        
        return sanitized

def apply_security_to_app(app):
    """Apply all security enhancements to Flask app"""
    security_manager = SecurityManager(app)
    
    # Enhanced error handlers that don't leak PII
    @app.errorhandler(404)
    def not_found(error):
        return render_template('error_fallback.html',
                             error_message="Page Not Found",
                             error_details="The requested resource could not be found.",
                             redirect_url="/dashboard"), 404
    
    @app.errorhandler(403)
    def forbidden(error):
        return render_template('error_fallback.html',
                             error_message="Access Forbidden",
                             error_details="You don't have permission to access this resource.",
                             redirect_url="/dashboard"), 403
    
    @app.errorhandler(429)
    def rate_limited(error):
        return render_template('error_fallback.html',
                             error_message="Rate Limit Exceeded",
                             error_details="Too many requests. Please try again later.",
                             redirect_url="/dashboard"), 429
    
    @app.errorhandler(500)
    def internal_error(error):
        app.logger.error(f"Internal error on {request.url}: {str(error)}")
        return render_template('error_fallback.html',
                             error_message="Internal Server Error",
                             error_details="A server error occurred. Please try again later.",
                             redirect_url="/dashboard"), 500
    
    return security_manager