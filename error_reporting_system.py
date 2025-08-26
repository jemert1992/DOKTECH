"""
DOKTECH Enterprise Error Reporting and Monitoring System
Provides persistent error logging, correlation IDs, and admin notifications
"""

import logging
import json
import uuid
import traceback
import os
from datetime import datetime
from flask import request, g, session
import sqlite3
import threading

class ErrorReportingSystem:
    """Enterprise-grade error reporting with correlation tracking"""
    
    def __init__(self, db_path="errors.db"):
        self.db_path = db_path
        self.admin_email = "admin@emert.ai"
        self._init_error_database()
        
    def _init_error_database(self):
        """Initialize persistent error storage"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS error_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    correlation_id TEXT UNIQUE NOT NULL,
                    timestamp TEXT NOT NULL,
                    error_type TEXT NOT NULL,
                    error_message TEXT NOT NULL,
                    stack_trace TEXT,
                    user_id TEXT,
                    user_email TEXT,
                    request_path TEXT,
                    request_method TEXT,
                    user_agent TEXT,
                    ip_address TEXT,
                    session_id TEXT,
                    severity TEXT DEFAULT 'ERROR',
                    status TEXT DEFAULT 'OPEN',
                    admin_notified BOOLEAN DEFAULT FALSE,
                    additional_context TEXT
                )
            ''')
            
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS system_health (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    service_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    response_time_ms INTEGER,
                    error_message TEXT,
                    additional_metrics TEXT
                )
            ''')
            
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS admin_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    alert_type TEXT NOT NULL,
                    message TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    correlation_id TEXT,
                    acknowledged BOOLEAN DEFAULT FALSE,
                    acknowledged_by TEXT,
                    acknowledged_at TEXT
                )
            ''')
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            print(f"Error initializing error database: {e}")

    def generate_correlation_id(self):
        """Generate unique correlation ID for request tracking"""
        return str(uuid.uuid4())[:8].upper()

    def log_error(self, error_type, error_message, stack_trace=None, severity="ERROR", **context):
        """Log error with full context and correlation ID"""
        try:
            correlation_id = getattr(g, 'correlation_id', self.generate_correlation_id())
            timestamp = datetime.now().isoformat()
            
            # Extract request context
            request_context = self._extract_request_context()
            
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO error_logs (
                    correlation_id, timestamp, error_type, error_message, stack_trace,
                    user_id, user_email, request_path, request_method, user_agent,
                    ip_address, session_id, severity, additional_context
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                correlation_id, timestamp, error_type, error_message, stack_trace,
                request_context.get('user_id'), request_context.get('user_email'),
                request_context.get('request_path'), request_context.get('request_method'),
                request_context.get('user_agent'), request_context.get('ip_address'),
                request_context.get('session_id'), severity, json.dumps(context)
            ))
            
            conn.commit()
            conn.close()
            
            # Send admin alert for critical errors
            if severity in ['CRITICAL', 'HIGH']:
                self._send_admin_alert(correlation_id, error_type, error_message, severity)
            
            return correlation_id
            
        except Exception as e:
            print(f"Error logging system failed: {e}")
            return None

    def _extract_request_context(self):
        """Extract comprehensive request context"""
        context = {}
        
        try:
            if request:
                context['request_path'] = request.path
                context['request_method'] = request.method
                context['user_agent'] = request.headers.get('User-Agent', '')[:500]
                context['ip_address'] = request.remote_addr
                
            if session:
                context['user_email'] = session.get('user_email', '')
                context['user_id'] = session.get('user_id', '')
                context['session_id'] = session.get('session_id', '')[:50]
                
        except Exception:
            pass
            
        return context

    def _send_admin_alert(self, correlation_id, error_type, error_message, severity):
        """Send alert to admin for critical errors"""
        try:
            timestamp = datetime.now().isoformat()
            alert_message = f"Critical Error [{correlation_id}]: {error_type} - {error_message}"
            
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO admin_alerts (timestamp, alert_type, message, severity, correlation_id)
                VALUES (?, ?, ?, ?, ?)
            ''', (timestamp, error_type, alert_message, severity, correlation_id))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            print(f"Failed to send admin alert: {e}")

    def get_error_reports(self, limit=50, severity=None, status=None):
        """Retrieve error reports for admin dashboard"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            query = "SELECT * FROM error_logs"
            params = []
            conditions = []
            
            if severity:
                conditions.append("severity = ?")
                params.append(severity)
                
            if status:
                conditions.append("status = ?")
                params.append(status)
            
            if conditions:
                query += " WHERE " + " AND ".join(conditions)
                
            query += " ORDER BY timestamp DESC LIMIT ?"
            params.append(limit)
            
            cursor.execute(query, params)
            rows = cursor.fetchall()
            
            columns = [desc[0] for desc in cursor.description]
            errors = [dict(zip(columns, row)) for row in rows]
            
            conn.close()
            return errors
            
        except Exception as e:
            print(f"Error retrieving error reports: {e}")
            return []

    def get_admin_alerts(self, unacknowledged_only=True):
        """Get admin alerts for dashboard"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            query = "SELECT * FROM admin_alerts"
            if unacknowledged_only:
                query += " WHERE acknowledged = FALSE"
                
            query += " ORDER BY timestamp DESC LIMIT 20"
            
            cursor.execute(query)
            rows = cursor.fetchall()
            
            columns = [desc[0] for desc in cursor.description]
            alerts = [dict(zip(columns, row)) for row in rows]
            
            conn.close()
            return alerts
            
        except Exception as e:
            print(f"Error retrieving admin alerts: {e}")
            return []

    def acknowledge_alert(self, alert_id, admin_user="admin@emert.ai"):
        """Mark admin alert as acknowledged"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                UPDATE admin_alerts 
                SET acknowledged = TRUE, acknowledged_by = ?, acknowledged_at = ?
                WHERE id = ?
            ''', (admin_user, datetime.now().isoformat(), alert_id))
            
            conn.commit()
            conn.close()
            return True
            
        except Exception as e:
            print(f"Error acknowledging alert: {e}")
            return False

    def log_system_health(self, service_name, status, response_time_ms=None, error_message=None, **metrics):
        """Log system health metrics"""
        try:
            timestamp = datetime.now().isoformat()
            
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO system_health (timestamp, service_name, status, response_time_ms, error_message, additional_metrics)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (timestamp, service_name, status, response_time_ms, error_message, json.dumps(metrics)))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            print(f"Error logging system health: {e}")

    def get_system_health_summary(self):
        """Get recent system health summary"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Get recent health checks
            cursor.execute('''
                SELECT service_name, status, timestamp, response_time_ms, error_message
                FROM system_health 
                WHERE timestamp > datetime('now', '-1 hour')
                ORDER BY timestamp DESC
            ''')
            
            rows = cursor.fetchall()
            health_data = []
            
            for row in rows:
                health_data.append({
                    'service_name': row[0],
                    'status': row[1],
                    'timestamp': row[2],
                    'response_time_ms': row[3],
                    'error_message': row[4]
                })
            
            conn.close()
            return health_data
            
        except Exception as e:
            print(f"Error retrieving health summary: {e}")
            return []

# Global error reporting instance
error_reporter = ErrorReportingSystem()

def setup_error_middleware(app):
    """Setup Flask middleware for automatic error reporting"""
    
    @app.before_request
    def before_request():
        """Attach correlation ID to each request"""
        g.correlation_id = error_reporter.generate_correlation_id()
        
    @app.errorhandler(Exception)
    def handle_exception(e):
        """Global exception handler with reporting"""
        correlation_id = error_reporter.log_error(
            error_type=type(e).__name__,
            error_message=str(e),
            stack_trace=traceback.format_exc(),
            severity="ERROR"
        )
        
        # Log to console with correlation ID
        print(f"[{correlation_id}] {type(e).__name__}: {str(e)}")
        
        # Return user-friendly error with correlation ID
        return f"""
        <html>
        <head><title>System Error</title></head>
        <body style="font-family: Arial; padding: 40px; text-align: center;">
            <h2>System Error</h2>
            <p>An unexpected error occurred. Our technical team has been notified.</p>
            <p><strong>Error Reference:</strong> {correlation_id}</p>
            <p>Please contact support at <a href="mailto:admin@emert.ai">admin@emert.ai</a> 
               and include the error reference above.</p>
            <p><a href="/dashboard">Return to Dashboard</a></p>
        </body>
        </html>
        """, 500
    
    @app.errorhandler(404)
    def handle_not_found(e):
        """Handle 404 errors gracefully"""
        return """
        <html>
        <head><title>Page Not Found</title></head>
        <body style="font-family: Arial; padding: 40px; text-align: center;">
            <h2>Page Not Found</h2>
            <p>The requested page could not be found.</p>
            <p><a href="/dashboard">Return to Dashboard</a> | 
               <a href="mailto:admin@emert.ai">Contact Support</a></p>
        </body>
        </html>
        """, 404

def log_business_error(error_type, message, severity="WARNING", **context):
    """Helper function for logging business logic errors"""
    return error_reporter.log_error(error_type, message, severity=severity, **context)

def log_performance_issue(operation, duration_ms, threshold_ms=5000):
    """Log performance issues automatically"""
    if duration_ms > threshold_ms:
        error_reporter.log_error(
            error_type="PERFORMANCE_ISSUE",
            error_message=f"{operation} took {duration_ms}ms (threshold: {threshold_ms}ms)",
            severity="WARNING",
            operation=operation,
            duration_ms=duration_ms,
            threshold_ms=threshold_ms
        )