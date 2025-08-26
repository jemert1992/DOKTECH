"""
DOKTECH Health Monitoring and Uptime System
Provides real-time health checks and alerting
"""

import time
import threading
import requests
import sqlite3
import json
from datetime import datetime, timedelta
from error_reporting_system import error_reporter

class HealthMonitor:
    """Enterprise health monitoring with uptime tracking"""
    
    def __init__(self):
        self.monitoring_active = False
        self.check_interval = 60  # Check every minute
        self.health_endpoints = {
            'web_app': 'http://localhost:5000/health',
            'authentication': 'http://localhost:5000/login',
            'dashboard': 'http://localhost:5000/dashboard',
            'file_upload': 'http://localhost:5000/upload',
        }
        
    def start_monitoring(self):
        """Start continuous health monitoring"""
        if self.monitoring_active:
            return
            
        self.monitoring_active = True
        monitor_thread = threading.Thread(target=self._monitoring_loop, daemon=True)
        monitor_thread.start()
        print("Health monitoring started")
        
    def stop_monitoring(self):
        """Stop health monitoring"""
        self.monitoring_active = False
        print("Health monitoring stopped")
        
    def _monitoring_loop(self):
        """Main monitoring loop"""
        while self.monitoring_active:
            try:
                self._perform_health_checks()
                time.sleep(self.check_interval)
            except Exception as e:
                error_reporter.log_error(
                    "HEALTH_MONITOR_ERROR",
                    f"Health monitoring loop failed: {str(e)}",
                    severity="HIGH"
                )
                time.sleep(10)  # Short delay on error
                
    def _perform_health_checks(self):
        """Perform all health checks"""
        for service_name, endpoint in self.health_endpoints.items():
            self._check_service_health(service_name, endpoint)
            
        # Additional system checks
        self._check_disk_space()
        self._check_memory_usage()
        self._check_response_times()
        
    def _check_service_health(self, service_name, endpoint):
        """Check individual service health"""
        try:
            start_time = time.time()
            
            if service_name == 'authentication':
                # Special handling for auth endpoint
                response = requests.get(endpoint, timeout=10, allow_redirects=True)
            else:
                response = requests.get(endpoint, timeout=10)
                
            response_time_ms = int((time.time() - start_time) * 1000)
            
            if response.status_code < 400:
                status = "HEALTHY"
                error_message = None
            elif response.status_code == 404 and service_name == 'web_app':
                # Health endpoint might not exist, check if app is responding
                status = "HEALTHY"
                error_message = None
            else:
                status = "UNHEALTHY"
                error_message = f"HTTP {response.status_code}"
                
        except requests.exceptions.Timeout:
            status = "TIMEOUT"
            response_time_ms = self.check_interval * 1000
            error_message = "Request timeout"
            
        except requests.exceptions.ConnectionError:
            status = "DOWN"
            response_time_ms = 0
            error_message = "Connection refused"
            
        except Exception as e:
            status = "ERROR"
            response_time_ms = 0
            error_message = str(e)
            
        # Log health status
        error_reporter.log_system_health(
            service_name=service_name,
            status=status,
            response_time_ms=response_time_ms,
            error_message=error_message
        )
        
        # Send alerts for unhealthy services
        if status != "HEALTHY":
            self._send_health_alert(service_name, status, error_message, response_time_ms)
            
    def _check_disk_space(self):
        """Check available disk space"""
        try:
            import shutil
            total, used, free = shutil.disk_usage("/")
            
            free_gb = free / (1024**3)
            usage_percent = (used / total) * 100
            
            if free_gb < 1.0:  # Less than 1GB free
                status = "CRITICAL"
                error_message = f"Low disk space: {free_gb:.1f}GB free"
                self._send_health_alert("disk_space", status, error_message)
            elif usage_percent > 90:
                status = "WARNING" 
                error_message = f"High disk usage: {usage_percent:.1f}%"
            else:
                status = "HEALTHY"
                error_message = None
                
            error_reporter.log_system_health(
                service_name="disk_space",
                status=status,
                error_message=error_message,
                free_gb=free_gb,
                usage_percent=usage_percent
            )
            
        except Exception as e:
            error_reporter.log_error(
                "DISK_SPACE_CHECK_ERROR",
                f"Failed to check disk space: {str(e)}",
                severity="WARNING"
            )
            
    def _check_memory_usage(self):
        """Check system memory usage"""
        try:
            import psutil
            memory = psutil.virtual_memory()
            
            if memory.percent > 90:
                status = "CRITICAL"
                error_message = f"High memory usage: {memory.percent:.1f}%"
                self._send_health_alert("memory", status, error_message)
            elif memory.percent > 80:
                status = "WARNING"
                error_message = f"Elevated memory usage: {memory.percent:.1f}%"
            else:
                status = "HEALTHY"
                error_message = None
                
            error_reporter.log_system_health(
                service_name="memory",
                status=status,
                error_message=error_message,
                memory_percent=memory.percent,
                available_gb=memory.available / (1024**3)
            )
            
        except ImportError:
            # psutil not available, skip memory check
            pass
        except Exception as e:
            error_reporter.log_error(
                "MEMORY_CHECK_ERROR", 
                f"Failed to check memory: {str(e)}",
                severity="WARNING"
            )
            
    def _check_response_times(self):
        """Monitor average response times"""
        try:
            # Get recent response times from health logs
            conn = sqlite3.connect(error_reporter.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                SELECT service_name, AVG(response_time_ms) as avg_time
                FROM system_health 
                WHERE timestamp > datetime('now', '-10 minutes')
                AND response_time_ms IS NOT NULL
                GROUP BY service_name
            ''')
            
            for service_name, avg_time in cursor.fetchall():
                if avg_time > 5000:  # 5 second threshold
                    self._send_health_alert(
                        f"{service_name}_performance",
                        "SLOW_RESPONSE",
                        f"Average response time: {avg_time:.0f}ms"
                    )
                    
            conn.close()
            
        except Exception as e:
            error_reporter.log_error(
                "RESPONSE_TIME_CHECK_ERROR",
                f"Failed to check response times: {str(e)}",
                severity="WARNING"
            )
            
    def _send_health_alert(self, service_name, status, error_message, response_time_ms=None):
        """Send health-related alerts to admin"""
        try:
            timestamp = datetime.now().isoformat()
            
            # Determine severity
            severity_map = {
                'CRITICAL': 'CRITICAL',
                'DOWN': 'HIGH', 
                'TIMEOUT': 'MEDIUM',
                'UNHEALTHY': 'MEDIUM',
                'WARNING': 'LOW',
                'SLOW_RESPONSE': 'LOW'
            }
            severity = severity_map.get(status, 'MEDIUM')
            
            alert_message = f"Service Alert - {service_name}: {status}"
            if error_message:
                alert_message += f" - {error_message}"
            if response_time_ms:
                alert_message += f" (Response: {response_time_ms}ms)"
                
            conn = sqlite3.connect(error_reporter.db_path)
            cursor = conn.cursor()
            
            # Check if similar alert was sent recently (avoid spam)
            cursor.execute('''
                SELECT COUNT(*) FROM admin_alerts 
                WHERE alert_type = ? AND timestamp > datetime('now', '-5 minutes')
            ''', (f"HEALTH_{service_name.upper()}",))
            
            if cursor.fetchone()[0] == 0:  # No recent alert
                cursor.execute('''
                    INSERT INTO admin_alerts (timestamp, alert_type, message, severity)
                    VALUES (?, ?, ?, ?)
                ''', (timestamp, f"HEALTH_{service_name.upper()}", alert_message, severity))
                
                conn.commit()
                
            conn.close()
            
        except Exception as e:
            print(f"Failed to send health alert: {e}")
            
    def get_system_status(self):
        """Get current system status summary"""
        try:
            conn = sqlite3.connect(error_reporter.db_path)
            cursor = conn.cursor()
            
            # Get latest status for each service
            cursor.execute('''
                SELECT DISTINCT service_name FROM system_health
                WHERE timestamp > datetime('now', '-5 minutes')
            ''')
            
            services = [row[0] for row in cursor.fetchall()]
            status_summary = {}
            
            for service in services:
                cursor.execute('''
                    SELECT status, response_time_ms, error_message, timestamp
                    FROM system_health 
                    WHERE service_name = ?
                    ORDER BY timestamp DESC LIMIT 1
                ''', (service,))
                
                result = cursor.fetchone()
                if result:
                    status_summary[service] = {
                        'status': result[0],
                        'response_time_ms': result[1],
                        'error_message': result[2],
                        'last_check': result[3]
                    }
                    
            conn.close()
            
            # Calculate overall system health
            healthy_services = sum(1 for s in status_summary.values() if s['status'] == 'HEALTHY')
            total_services = len(status_summary)
            
            if total_services == 0:
                overall_status = "UNKNOWN"
            elif healthy_services == total_services:
                overall_status = "HEALTHY"
            elif healthy_services >= total_services * 0.8:
                overall_status = "DEGRADED"
            else:
                overall_status = "UNHEALTHY"
                
            return {
                'overall_status': overall_status,
                'healthy_services': healthy_services,
                'total_services': total_services,
                'services': status_summary,
                'last_updated': datetime.now().isoformat()
            }
            
        except Exception as e:
            error_reporter.log_error(
                "STATUS_SUMMARY_ERROR",
                f"Failed to get system status: {str(e)}",
                severity="WARNING"
            )
            return {'overall_status': 'ERROR', 'services': {}}

    def get_uptime_stats(self, hours=24):
        """Calculate uptime statistics"""
        try:
            conn = sqlite3.connect(error_reporter.db_path)
            cursor = conn.cursor()
            
            # Get health checks from specified time period
            cursor.execute('''
                SELECT service_name, status, timestamp FROM system_health 
                WHERE timestamp > datetime('now', '-{} hours')
                ORDER BY service_name, timestamp
            '''.format(hours))
            
            results = cursor.fetchall()
            conn.close()
            
            uptime_stats = {}
            
            # Group by service
            services = {}
            for service_name, status, timestamp in results:
                if service_name not in services:
                    services[service_name] = []
                services[service_name].append((status, timestamp))
                
            # Calculate uptime for each service
            for service_name, checks in services.items():
                total_checks = len(checks)
                healthy_checks = sum(1 for status, _ in checks if status == 'HEALTHY')
                
                uptime_percentage = (healthy_checks / total_checks * 100) if total_checks > 0 else 0
                
                uptime_stats[service_name] = {
                    'uptime_percentage': uptime_percentage,
                    'total_checks': total_checks,
                    'healthy_checks': healthy_checks,
                    'last_status': checks[-1][0] if checks else 'UNKNOWN'
                }
                
            return uptime_stats
            
        except Exception as e:
            error_reporter.log_error(
                "UPTIME_STATS_ERROR",
                f"Failed to calculate uptime: {str(e)}",
                severity="WARNING" 
            )
            return {}

# Global health monitor instance
health_monitor = HealthMonitor()

def start_health_monitoring():
    """Start the health monitoring system"""
    health_monitor.start_monitoring()
    
def stop_health_monitoring():
    """Stop the health monitoring system"""
    health_monitor.stop_monitoring()

def get_health_status():
    """Get current health status for API endpoints"""
    return health_monitor.get_system_status()

def get_uptime_report(hours=24):
    """Get uptime report for specified period"""
    return health_monitor.get_uptime_stats(hours)