"""
Security and Audit API Routes for DOKTECH
Provides endpoints for security management, audit logs, and compliance features.
"""

from flask import Blueprint, request, jsonify, render_template
from flask_login import login_required, current_user
from datetime import datetime, timedelta
from audit_service import audit_service
from security_service import security_service, require_permission
from app import db
import json
import csv
import io

security_bp = Blueprint('security', __name__)

@security_bp.route('/api/audit/logs')
@login_required
@require_permission('view_audit_logs', 'audit')
def get_audit_logs():
    """Get audit logs with filtering"""
    try:
        # Parse query parameters
        user_id = request.args.get('user_id')
        action_type = request.args.get('action_type')
        resource_type = request.args.get('resource_type')
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        limit = int(request.args.get('limit', 100))
        
        # Convert date strings
        if start_date:
            start_date = datetime.fromisoformat(start_date)
        if end_date:
            end_date = datetime.fromisoformat(end_date)
        
        # Get audit logs
        logs = audit_service.get_audit_logs(
            user_id=user_id,
            action_type=action_type,
            resource_type=resource_type,
            start_date=start_date,
            end_date=end_date,
            limit=limit
        )
        
        # Convert to JSON-serializable format
        logs_data = []
        for log in logs:
            logs_data.append({
                'id': log.id,
                'timestamp': log.timestamp.isoformat(),
                'user_email': log.user_email,
                'user_role': log.user_role,
                'action_type': log.action_type,
                'description': log.description,
                'resource_type': log.resource_type,
                'resource_id': log.resource_id,
                'ip_address': log.ip_address,
                'severity': log.severity,
                'endpoint': log.endpoint,
                'method': log.method
            })
        
        audit_service.log_action(
            'audit_logs_viewed',
            f'Audit logs viewed with filters: {request.args}',
            'audit',
            severity='info'
        )
        
        return jsonify({
            'success': True,
            'logs': logs_data,
            'count': len(logs_data)
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@security_bp.route('/api/audit/export')
@login_required
@require_permission('export_audit_logs', 'audit')
def export_audit_logs():
    """Export audit logs as CSV"""
    try:
        # Get parameters
        format_type = request.args.get('format', 'csv')
        days = int(request.args.get('days', 30))
        
        # Get audit logs from last N days
        start_date = datetime.utcnow() - timedelta(days=days)
        logs = audit_service.get_audit_logs(
            start_date=start_date,
            limit=10000  # Large limit for export
        )
        
        if format_type == 'csv':
            # Create CSV
            output = io.StringIO()
            writer = csv.writer(output)
            
            # Write header
            writer.writerow([
                'Timestamp', 'User Email', 'User Role', 'Action Type',
                'Description', 'Resource Type', 'Resource ID',
                'IP Address', 'Severity', 'Endpoint'
            ])
            
            # Write data
            for log in logs:
                writer.writerow([
                    log.timestamp.isoformat(),
                    log.user_email or '',
                    log.user_role or '',
                    log.action_type,
                    log.description,
                    log.resource_type or '',
                    log.resource_id or '',
                    log.ip_address or '',
                    log.severity,
                    log.endpoint or ''
                ])
            
            audit_service.log_action(
                'audit_logs_exported',
                f'Audit logs exported in CSV format for {days} days',
                'audit',
                severity='info'
            )
            
            return jsonify({
                'success': True,
                'data': output.getvalue(),
                'filename': f'audit_logs_{datetime.utcnow().strftime("%Y%m%d_%H%M%S")}.csv'
            })
        
        elif format_type == 'json':
            # Export as JSON
            logs_data = []
            for log in logs:
                logs_data.append({
                    'timestamp': log.timestamp.isoformat(),
                    'user_email': log.user_email,
                    'user_role': log.user_role,
                    'action_type': log.action_type,
                    'description': log.description,
                    'resource_type': log.resource_type,
                    'resource_id': log.resource_id,
                    'ip_address': log.ip_address,
                    'severity': log.severity,
                    'additional_data': json.loads(log.additional_data) if log.additional_data else None
                })
            
            audit_service.log_action(
                'audit_logs_exported',
                f'Audit logs exported in JSON format for {days} days',
                'audit',
                severity='info'
            )
            
            return jsonify({
                'success': True,
                'data': logs_data,
                'filename': f'audit_logs_{datetime.utcnow().strftime("%Y%m%d_%H%M%S")}.json'
            })
            
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@security_bp.route('/api/security/events')
@login_required
@require_permission('view_security_events', 'security')
def get_security_events():
    """Get security events"""
    try:
        from models import SecurityEvent
        
        # Parse query parameters
        severity = request.args.get('severity')
        days = int(request.args.get('days', 7))
        limit = int(request.args.get('limit', 100))
        
        # Build query
        query = SecurityEvent.query
        
        if severity:
            query = query.filter(SecurityEvent.severity == severity)
        
        # Filter by date range
        start_date = datetime.utcnow() - timedelta(days=days)
        query = query.filter(SecurityEvent.timestamp >= start_date)
        
        events = query.order_by(SecurityEvent.timestamp.desc()).limit(limit).all()
        
        # Convert to JSON
        events_data = []
        for event in events:
            events_data.append({
                'id': event.id,
                'timestamp': event.timestamp.isoformat(),
                'event_type': event.event_type,
                'severity': event.severity,
                'description': event.description,
                'user_id': event.user_id,
                'ip_address': event.ip_address,
                'remediation_status': event.remediation_status
            })
        
        return jsonify({
            'success': True,
            'events': events_data,
            'count': len(events_data)
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@security_bp.route('/api/security/user-activity/<user_id>')
@login_required
@require_permission('view_user_activity', 'user')
def get_user_activity(user_id):
    """Get user activity summary"""
    try:
        # Check if user can view this user's activity
        if current_user.role not in ['admin', 'power_user'] and current_user.id != user_id:
            return jsonify({'error': 'Insufficient permissions'}), 403
        
        # Get recent activity
        days = int(request.args.get('days', 7))
        start_date = datetime.utcnow() - timedelta(days=days)
        
        logs = audit_service.get_audit_logs(
            user_id=user_id,
            start_date=start_date,
            limit=1000
        )
        
        # Analyze activity patterns
        activity_stats = {
            'total_actions': len(logs),
            'unique_ips': len(set(log.ip_address for log in logs if log.ip_address)),
            'action_breakdown': {},
            'hourly_activity': [0] * 24,
            'suspicious_indicators': security_service.detect_suspicious_activity(user_id),
            'recent_logins': []
        }
        
        # Count actions by type
        for log in logs:
            action_type = log.action_type
            activity_stats['action_breakdown'][action_type] = activity_stats['action_breakdown'].get(action_type, 0) + 1
            
            # Count hourly activity
            hour = log.timestamp.hour
            activity_stats['hourly_activity'][hour] += 1
            
            # Collect login events
            if 'login' in action_type:
                activity_stats['recent_logins'].append({
                    'timestamp': log.timestamp.isoformat(),
                    'ip_address': log.ip_address,
                    'success': log.severity != 'warning'
                })
        
        return jsonify({
            'success': True,
            'activity': activity_stats
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@security_bp.route('/api/security/permissions/check')
@login_required
def check_permissions():
    """Check user permissions for specific actions"""
    try:
        action = request.args.get('action')
        resource_type = request.args.get('resource_type')
        resource_id = request.args.get('resource_id')
        
        if not action or not resource_type:
            return jsonify({
                'success': False,
                'error': 'action and resource_type are required'
            }), 400
        
        has_permission = security_service.check_permissions(
            current_user, action, resource_type, resource_id
        )
        
        return jsonify({
            'success': True,
            'has_permission': has_permission,
            'user_role': getattr(current_user, 'role', 'user')
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@security_bp.route('/api/security/rate-limit/status')
@login_required
def get_rate_limit_status():
    """Get current rate limit status for user"""
    try:
        action = request.args.get('action', 'general')
        
        # Check current usage
        from models import RateLimit
        now = datetime.utcnow()
        window_start = now - timedelta(hours=1)
        
        current_usage = RateLimit.query.filter(
            RateLimit.user_id == current_user.id,
            RateLimit.action == action,
            RateLimit.timestamp >= window_start
        ).count()
        
        # Define limits based on user role
        role_limits = {
            'admin': 1000,
            'power_user': 500,
            'user': 100,
            'readonly': 50
        }
        
        user_role = getattr(current_user, 'role', 'user')
        max_requests = role_limits.get(user_role, 100)
        
        return jsonify({
            'success': True,
            'current_usage': current_usage,
            'max_requests': max_requests,
            'remaining': max(0, max_requests - current_usage),
            'reset_time': (now + timedelta(hours=1)).isoformat()
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@security_bp.route('/security-dashboard')
@login_required
@require_permission('view_security_dashboard', 'security')
def security_dashboard():
    """Security dashboard page"""
    return render_template('security_dashboard.html')

@security_bp.route('/audit-logs')
@login_required
@require_permission('view_audit_logs', 'audit')
def audit_logs_page():
    """Audit logs management page"""
    return render_template('audit_logs.html')

# Route protection middleware
@security_bp.before_request
def security_middleware():
    """Security middleware for all security routes"""
    # Log all access attempts to security endpoints
    audit_service.log_action(
        f'security_endpoint_access',
        f'Access to security endpoint: {request.endpoint}',
        'security',
        severity='info'
    )
    
    # Check rate limits for security endpoints
    if not security_service.rate_limit_check(
        current_user.id if current_user.is_authenticated else 'anonymous',
        'security_api',
        window_minutes=60,
        max_attempts=200
    ):
        return jsonify({
            'error': 'Rate limit exceeded for security endpoints'
        }), 429