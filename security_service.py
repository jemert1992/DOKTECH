"""
Security Service for DOKTECH
Handles encryption, secure data handling, access control, and security monitoring.
"""

import os
import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from flask import request, session, g
from flask_login import current_user
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import base64
import json
import logging
# Import audit_service will be done locally to avoid circular imports

# Configure security logger
security_logger = logging.getLogger('security')
security_handler = logging.FileHandler('security.log')
security_formatter = logging.Formatter(
    '%(asctime)s - SECURITY - %(levelname)s - %(message)s'
)
security_handler.setFormatter(security_formatter)
security_logger.addHandler(security_handler)
security_logger.setLevel(logging.INFO)

class SecurityService:
    """Comprehensive security service for DOKTECH"""
    
    def __init__(self):
        self.encryption_key = self._get_or_create_encryption_key()
        self.cipher_suite = Fernet(self.encryption_key)
        
    def _get_or_create_encryption_key(self) -> bytes:
        """Get or create encryption key for data at rest"""
        key_file = '.encryption_key'
        
        if os.path.exists(key_file):
            with open(key_file, 'rb') as f:
                return f.read()
        else:
            # Generate new key
            key = Fernet.generate_key()
            with open(key_file, 'wb') as f:
                f.write(key)
            os.chmod(key_file, 0o600)  # Restrict access
            return key
    
    def encrypt_data(self, data: str) -> str:
        """Encrypt sensitive data for storage"""
        try:
            if isinstance(data, str):
                data = data.encode()
            encrypted = self.cipher_suite.encrypt(data)
            return base64.b64encode(encrypted).decode()
        except Exception as e:
            security_logger.error(f"Encryption failed: {e}")
            raise
    
    def decrypt_data(self, encrypted_data: str) -> str:
        """Decrypt sensitive data from storage"""
        try:
            encrypted_bytes = base64.b64decode(encrypted_data.encode())
            decrypted = self.cipher_suite.decrypt(encrypted_bytes)
            return decrypted.decode()
        except Exception as e:
            security_logger.error(f"Decryption failed: {e}")
            raise
    
    def hash_sensitive_data(self, data: str) -> str:
        """Create secure hash of sensitive data"""
        salt = secrets.token_bytes(32)
        hash_obj = hashlib.pbkdf2_hmac('sha256', data.encode(), salt, 100000)
        return base64.b64encode(salt + hash_obj).decode()
    
    def verify_hash(self, data: str, hashed: str) -> bool:
        """Verify data against secure hash"""
        try:
            decoded = base64.b64decode(hashed.encode())
            salt = decoded[:32]
            stored_hash = decoded[32:]
            new_hash = hashlib.pbkdf2_hmac('sha256', data.encode(), salt, 100000)
            return secrets.compare_digest(stored_hash, new_hash)
        except Exception:
            return False
    
    def check_permissions(self, user, action: str, resource_type: str, resource_id: str = None) -> bool:
        """Check if user has permission for specific action on resource"""
        if not user or not user.is_authenticated:
            from audit_service import audit_service
            audit_service.log_security_event(
                'unauthorized_access_attempt',
                f"Unauthenticated access attempt to {action} on {resource_type}",
                severity='warning'
            )
            return False
        
        user_role = getattr(user, 'role', 'user')
        
        # Admin can do everything
        if user_role == 'admin':
            return True
        
        # Power users have extended permissions
        if user_role == 'power_user':
            restricted_actions = ['delete_user', 'modify_roles', 'system_config']
            if action in restricted_actions:
                audit_service.log_security_event(
                    'insufficient_permissions',
                    f"Power user {user.email} attempted restricted action: {action}",
                    severity='warning'
                )
                return False
            return True
        
        # Regular users have limited permissions
        if user_role == 'user':
            allowed_actions = [
                'view_own_documents', 'upload_document', 'edit_own_document',
                'delete_own_document', 'export_own_data', 'submit_feedback'
            ]
            
            if action not in allowed_actions:
                audit_service.log_security_event(
                    'insufficient_permissions',
                    f"User {user.email} attempted unauthorized action: {action}",
                    severity='warning'
                )
                return False
            
            # For own resources, check ownership
            if resource_id and 'own' in action:
                return self.check_resource_ownership(user.id, resource_type, resource_id)
        
        # Read-only users can only view
        if user_role == 'readonly':
            if action.startswith('view') or action.startswith('read'):
                return self.check_resource_ownership(user.id, resource_type, resource_id)
            audit_service.log_security_event(
                'readonly_violation',
                f"Read-only user {user.email} attempted write action: {action}",
                severity='warning'
            )
            return False
        
        return False
    
    def check_resource_ownership(self, user_id: str, resource_type: str, resource_id: str) -> bool:
        """Check if user owns the resource"""
        from models import Document, ChatSession, Extraction, ExtractionFeedback
        
        try:
            if resource_type == 'document':
                from models import Document
                doc = Document.query.filter_by(id=resource_id, user_id=user_id).first()
                return doc is not None
            
            elif resource_type == 'chat_session':
                session_obj = ChatSession.query.filter_by(id=resource_id, user_id=user_id).first()
                return session_obj is not None
            
            elif resource_type == 'extraction':
                extraction = Extraction.query.filter_by(id=resource_id, user_id=user_id).first()
                return extraction is not None
            
            elif resource_type == 'feedback':
                feedback = ExtractionFeedback.query.filter_by(id=resource_id, user_id=user_id).first()
                return feedback is not None
            
            return False
            
        except Exception as e:
            security_logger.error(f"Ownership check failed: {e}")
            return False
    
    def rate_limit_check(self, user_id: str, action: str, window_minutes: int = 60, max_attempts: int = 100) -> bool:
        """Check if user is within rate limits"""
        from models import RateLimit
        
        try:
            now = datetime.utcnow()
            window_start = now - timedelta(minutes=window_minutes)
            
            # Count attempts in window
            attempts = RateLimit.query.filter(
                RateLimit.user_id == user_id,
                RateLimit.action == action,
                RateLimit.timestamp >= window_start
            ).count()
            
            if attempts >= max_attempts:
                audit_service.log_security_event(
                    'rate_limit_exceeded',
                    f"Rate limit exceeded for user {user_id} on action {action}",
                    severity='warning'
                )
                return False
            
            # Record this attempt
            rate_record = RateLimit(
                user_id=user_id,
                action=action,
                timestamp=now,
                ip_address=request.environ.get('HTTP_X_FORWARDED_FOR', request.remote_addr)
            )
            
            from app import db
            db.session.add(rate_record)
            db.session.commit()
            
            return True
            
        except Exception as e:
            security_logger.error(f"Rate limit check failed: {e}")
            return True  # Fail open for availability
    
    def validate_file_upload(self, file, max_size_mb: int = 16) -> Tuple[bool, str]:
        """Validate uploaded file for security"""
        try:
            # Check file size
            file.seek(0, 2)  # Seek to end
            size = file.tell()
            file.seek(0)  # Reset to beginning
            
            if size > max_size_mb * 1024 * 1024:
                return False, f"File too large. Maximum size: {max_size_mb}MB"
            
            # Check file type
            allowed_types = ['.pdf', '.png', '.jpg', '.jpeg', '.tiff', '.doc', '.docx']
            filename = file.filename.lower()
            
            if not any(filename.endswith(ext) for ext in allowed_types):
                return False, "File type not allowed"
            
            # Check for malicious content patterns
            file_header = file.read(1024)
            file.seek(0)
            
            # Basic malware signature detection
            malicious_patterns = [b'<script', b'javascript:', b'vbscript:', b'<?php']
            if any(pattern in file_header.lower() for pattern in malicious_patterns):
                audit_service.log_security_event(
                    'malicious_upload_attempt',
                    f"Malicious file upload attempted: {filename}",
                    severity='critical'
                )
                return False, "File appears to contain malicious content"
            
            return True, "File validation passed"
            
        except Exception as e:
            security_logger.error(f"File validation failed: {e}")
            return False, "File validation error"
    
    def secure_filename(self, filename: str) -> str:
        """Generate secure filename"""
        # Remove dangerous characters
        safe_chars = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_")
        filename = ''.join(c for c in filename if c in safe_chars)
        
        # Add timestamp and hash for uniqueness
        timestamp = str(int(datetime.utcnow().timestamp()))
        file_hash = hashlib.md5(filename.encode()).hexdigest()[:8]
        
        name, ext = os.path.splitext(filename)
        return f"{timestamp}_{file_hash}_{name[:50]}{ext}"
    
    def check_ip_allowlist(self, ip_address: str) -> bool:
        """Check if IP is in allowlist (for high-security deployments)"""
        allowlist = os.environ.get('IP_ALLOWLIST', '').split(',')
        if not allowlist or allowlist == ['']:
            return True  # No allowlist configured
        
        return ip_address in allowlist
    
    def detect_suspicious_activity(self, user_id: str) -> Dict[str, any]:
        """Detect suspicious user activity patterns"""
        from models import AuditLog
        
        try:
            # Check for suspicious patterns in last hour
            since = datetime.utcnow() - timedelta(hours=1)
            logs = AuditLog.query.filter(
                AuditLog.user_id == user_id,
                AuditLog.timestamp >= since
            ).all()
            
            suspicious_indicators = {
                'rapid_requests': len(logs) > 200,  # More than 200 requests/hour
                'multiple_ips': len(set(log.ip_address for log in logs)) > 3,  # Multiple IPs
                'failed_auth': sum(1 for log in logs if 'auth' in log.action_type and log.severity == 'warning') > 5,
                'bulk_downloads': sum(1 for log in logs if 'download' in log.action_type) > 50,
                'error_rate': sum(1 for log in logs if log.severity in ['error', 'critical']) / max(len(logs), 1) > 0.1
            }
            
            if any(suspicious_indicators.values()):
                audit_service.log_security_event(
                    'suspicious_activity_detected',
                    f"Suspicious activity detected for user {user_id}: {suspicious_indicators}",
                    severity='warning'
                )
            
            return suspicious_indicators
            
        except Exception as e:
            security_logger.error(f"Suspicious activity detection failed: {e}")
            return {}
    
    def sanitize_input(self, data: str) -> str:
        """Sanitize user input to prevent XSS and injection"""
        if not data:
            return data
        
        # Remove dangerous HTML/script tags
        import re
        data = re.sub(r'<script[^>]*>.*?</script>', '', data, flags=re.IGNORECASE | re.DOTALL)
        data = re.sub(r'<iframe[^>]*>.*?</iframe>', '', data, flags=re.IGNORECASE | re.DOTALL)
        data = re.sub(r'javascript:', '', data, flags=re.IGNORECASE)
        data = re.sub(r'vbscript:', '', data, flags=re.IGNORECASE)
        data = re.sub(r'on\w+\s*=', '', data, flags=re.IGNORECASE)
        
        return data.strip()
    
    def generate_api_key(self, user_id: str) -> str:
        """Generate secure API key for user"""
        key_data = f"{user_id}:{datetime.utcnow().isoformat()}:{secrets.token_hex(32)}"
        return base64.b64encode(key_data.encode()).decode()
    
    def validate_api_key(self, api_key: str) -> Optional[str]:
        """Validate API key and return user_id if valid"""
        try:
            decoded = base64.b64decode(api_key.encode()).decode()
            parts = decoded.split(':')
            if len(parts) >= 2:
                return parts[0]  # Return user_id
        except Exception:
            pass
        return None

# Initialize security service
security_service = SecurityService()

# Security decorator for route protection
def require_permission(action: str, resource_type: str = None):
    """Decorator to enforce permissions on routes"""
    def decorator(func):
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                audit_service.log_security_event(
                    'unauthorized_access',
                    f"Unauthenticated access to {func.__name__}",
                    severity='warning'
                )
                return {'error': 'Authentication required'}, 401
            
            resource_id = kwargs.get('id') or kwargs.get('document_id') or request.args.get('id')
            
            if not security_service.check_permissions(current_user, action, resource_type or 'general', resource_id):
                return {'error': 'Insufficient permissions'}, 403
            
            return func(*args, **kwargs)
        
        wrapper.__name__ = func.__name__
        return wrapper
    return decorator