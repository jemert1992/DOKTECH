"""
Comprehensive Audit Logging Service for DOKTECH
Tracks all user actions, security events, and system changes for compliance and security monitoring.
"""

import logging
from datetime import datetime, timezone
from typing import Optional, Dict, Any
from flask import request, g
from flask_login import current_user
from app import db
import json
import hashlib
import socket

# Configure audit logger
audit_logger = logging.getLogger('audit')
audit_handler = logging.FileHandler('audit.log')
audit_formatter = logging.Formatter(
    '%(asctime)s - %(levelname)s - %(message)s'
)
audit_handler.setFormatter(audit_formatter)
audit_logger.addHandler(audit_handler)
audit_logger.setLevel(logging.INFO)

class AuditService:
    """Comprehensive audit logging service"""
    
    @staticmethod
    def get_client_info():
        """Extract client information for audit trail"""
        return {
            'ip_address': request.environ.get('HTTP_X_FORWARDED_FOR', request.remote_addr),
            'user_agent': request.headers.get('User-Agent', ''),
            'referer': request.headers.get('Referer', ''),
            'method': request.method,
            'endpoint': request.endpoint,
            'url': request.url
        }
    
    @staticmethod
    def get_user_info():
        """Extract user information for audit trail"""
        if current_user.is_authenticated:
            return {
                'user_id': current_user.id,
                'email': current_user.email,
                'role': getattr(current_user, 'role', 'user')
            }
        return {'user_id': None, 'email': 'anonymous', 'role': 'anonymous'}
    
    @staticmethod
    def log_action(
        action_type: str,
        description: str,
        resource_type: str = None,
        resource_id: str = None,
        before_state: Dict = None,
        after_state: Dict = None,
        severity: str = 'info',
        additional_data: Dict = None
    ):
        """
        Log an audit action to both database and file system
        
        Args:
            action_type: Type of action (login, upload, download, view, edit, delete, etc.)
            description: Human-readable description of the action
            resource_type: Type of resource affected (document, user, system, etc.)
            resource_id: ID of the affected resource
            before_state: State before the action (for changes)
            after_state: State after the action (for changes)
            severity: Severity level (info, warning, error, critical)
            additional_data: Any additional contextual data
        """
        try:
            # Get request and user context
            client_info = AuditService.get_client_info()
            user_info = AuditService.get_user_info()
            
            # Create audit log entry
            from models import AuditLog
            audit_entry = AuditLog(
                timestamp=datetime.now(timezone.utc),
                user_id=user_info['user_id'],
                user_email=user_info['email'],
                user_role=user_info['role'],
                action_type=action_type,
                description=description,
                resource_type=resource_type,
                resource_id=resource_id,
                ip_address=client_info['ip_address'],
                user_agent=client_info['user_agent'][:500],  # Truncate long user agents
                endpoint=client_info['endpoint'],
                method=client_info['method'],
                before_state=json.dumps(before_state) if before_state else None,
                after_state=json.dumps(after_state) if after_state else None,
                severity=severity,
                additional_data=json.dumps(additional_data) if additional_data else None,
                session_id=getattr(g, 'session_id', None),
                request_id=getattr(g, 'request_id', None)
            )
            
            # Generate integrity hash
            audit_entry.integrity_hash = AuditService._generate_integrity_hash(audit_entry)
            
            # Save to database
            db.session.add(audit_entry)
            db.session.commit()
            
            # Log to file system as backup
            log_message = (
                f"ACTION={action_type} "
                f"USER={user_info['email']} "
                f"IP={client_info['ip_address']} "
                f"RESOURCE={resource_type}:{resource_id} "
                f"DESCRIPTION={description}"
            )
            
            if severity == 'error' or severity == 'critical':
                audit_logger.error(log_message)
            elif severity == 'warning':
                audit_logger.warning(log_message)
            else:
                audit_logger.info(log_message)
                
        except Exception as e:
            # Critical: audit logging must not fail
            print(f"AUDIT LOGGING FAILED: {e}")
            audit_logger.error(f"AUDIT LOGGING FAILED: {e}")
    
    @staticmethod
    def _generate_integrity_hash(audit_entry):
        """Generate integrity hash for audit log entry"""
        hash_data = f"{audit_entry.timestamp}{audit_entry.user_id}{audit_entry.action_type}{audit_entry.description}"
        return hashlib.sha256(hash_data.encode()).hexdigest()
    
    @staticmethod
    def log_authentication(action: str, success: bool, reason: str = None):
        """Log authentication events"""
        AuditService.log_action(
            action_type=f"auth_{action}",
            description=f"Authentication {action}: {'Success' if success else 'Failed'}",
            resource_type="authentication",
            severity='info' if success else 'warning',
            additional_data={'success': success, 'reason': reason}
        )
    
    @staticmethod
    def log_document_access(action: str, document_id: str, document_title: str = None):
        """Log document access events"""
        AuditService.log_action(
            action_type=f"document_{action}",
            description=f"Document {action}: {document_title or document_id}",
            resource_type="document",
            resource_id=document_id,
            severity='info'
        )
    
    @staticmethod
    def log_data_export(export_type: str, resource_id: str, format: str):
        """Log data export events"""
        AuditService.log_action(
            action_type="data_export",
            description=f"Data export: {export_type} in {format} format",
            resource_type=export_type,
            resource_id=resource_id,
            severity='info',
            additional_data={'format': format}
        )
    
    @staticmethod
    def log_security_event(event_type: str, description: str, severity: str = 'warning'):
        """Log security-related events"""
        AuditService.log_action(
            action_type=f"security_{event_type}",
            description=description,
            resource_type="security",
            severity=severity
        )
    
    @staticmethod
    def log_admin_action(action: str, target_resource: str, target_id: str):
        """Log administrative actions"""
        AuditService.log_action(
            action_type=f"admin_{action}",
            description=f"Admin action: {action} on {target_resource}",
            resource_type=target_resource,
            resource_id=target_id,
            severity='warning'  # Admin actions are always notable
        )
    
    @staticmethod
    def get_audit_logs(
        user_id: str = None,
        action_type: str = None,
        resource_type: str = None,
        start_date: datetime = None,
        end_date: datetime = None,
        limit: int = 100
    ):
        """Retrieve audit logs with filtering"""
        query = AuditLog.query
        
        if user_id:
            query = query.filter(AuditLog.user_id == user_id)
        if action_type:
            query = query.filter(AuditLog.action_type == action_type)
        if resource_type:
            query = query.filter(AuditLog.resource_type == resource_type)
        if start_date:
            query = query.filter(AuditLog.timestamp >= start_date)
        if end_date:
            query = query.filter(AuditLog.timestamp <= end_date)
        
        return query.order_by(AuditLog.timestamp.desc()).limit(limit).all()
    
    @staticmethod
    def verify_log_integrity(audit_log):
        """Verify the integrity of an audit log entry"""
        expected_hash = AuditService._generate_integrity_hash(audit_log)
        return audit_log.integrity_hash == expected_hash

# Audit decorators for easy integration
def audit_action(action_type: str, resource_type: str = None):
    """Decorator to automatically audit function calls"""
    def decorator(func):
        def wrapper(*args, **kwargs):
            try:
                result = func(*args, **kwargs)
                AuditService.log_action(
                    action_type=action_type,
                    description=f"Function {func.__name__} executed successfully",
                    resource_type=resource_type,
                    severity='info'
                )
                return result
            except Exception as e:
                AuditService.log_action(
                    action_type=action_type,
                    description=f"Function {func.__name__} failed: {str(e)}",
                    resource_type=resource_type,
                    severity='error'
                )
                raise
        return wrapper
    return decorator

# Initialize audit service
audit_service = AuditService()