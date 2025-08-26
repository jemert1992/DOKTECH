"""
Health and Performance Monitoring Routes
Provides endpoints for system health checks, performance metrics, and worker monitoring.
"""

import os
import logging
import psutil
from datetime import datetime, timedelta
from flask import jsonify, request
from flask_login import login_required, current_user

from app import app, db
from models import Document
from api_utils import api_success, server_error, validation_error

logger = logging.getLogger(__name__)

@app.route('/api/health', methods=['GET'])
def health_check():
    """Basic health check endpoint."""
    try:
        # Check database connection
        db.session.execute('SELECT 1')
        db_status = 'healthy'
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        db_status = 'unhealthy'
    
    # Check disk space
    try:
        disk_usage = psutil.disk_usage('/')
        disk_free_gb = disk_usage.free / (1024**3)
        disk_status = 'healthy' if disk_free_gb > 1.0 else 'low_space'
    except Exception:
        disk_status = 'unknown'
    
    # Check memory
    try:
        memory = psutil.virtual_memory()
        memory_status = 'healthy' if memory.percent < 80 else 'high_usage'
    except Exception:
        memory_status = 'unknown'
    
    health_status = {
        'status': 'healthy' if all(s == 'healthy' for s in [db_status, disk_status, memory_status]) else 'degraded',
        'timestamp': datetime.utcnow().isoformat(),
        'database': db_status,
        'disk': disk_status,
        'memory': memory_status
    }
    
    status_code = 200 if health_status['status'] == 'healthy' else 503
    return jsonify(health_status), status_code

@app.route('/api/health/detailed', methods=['GET'])
@login_required
def detailed_health():
    """Detailed health check with system metrics."""
    try:
        # System metrics
        cpu_percent = psutil.cpu_percent(interval=1)
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage('/')
        
        # Process info
        process = psutil.Process()
        process_memory = process.memory_info()
        
        # Database metrics
        try:
            total_documents = Document.query.count()
            processed_documents = Document.query.filter_by(processed=True).count()
            processing_queue = Document.query.filter(
                Document.processing_status.in_(['queued', 'processing'])
            ).count()
        except Exception as e:
            logger.error(f"Database metrics error: {e}")
            total_documents = processed_documents = processing_queue = 0
        
        # Celery worker status
        worker_status = check_celery_workers()
        
        # Upload directory status
        upload_dir = app.config.get('UPLOAD_FOLDER', './uploads')
        try:
            upload_files = len([f for f in os.listdir(upload_dir) if os.path.isfile(os.path.join(upload_dir, f))])
            upload_size = sum(
                os.path.getsize(os.path.join(upload_dir, f)) 
                for f in os.listdir(upload_dir) 
                if os.path.isfile(os.path.join(upload_dir, f))
            )
        except Exception:
            upload_files = upload_size = 0
        
        health_data = {
            'timestamp': datetime.utcnow().isoformat(),
            'system': {
                'cpu_percent': cpu_percent,
                'memory_percent': memory.percent,
                'memory_available_gb': memory.available / (1024**3),
                'disk_free_gb': disk.free / (1024**3),
                'disk_used_percent': (disk.used / disk.total) * 100
            },
            'process': {
                'memory_mb': process_memory.rss / (1024**2),
                'memory_percent': process.memory_percent(),
                'cpu_percent': process.cpu_percent(),
                'threads': process.num_threads(),
                'open_files': len(process.open_files())
            },
            'database': {
                'total_documents': total_documents,
                'processed_documents': processed_documents,
                'processing_queue': processing_queue,
                'processing_rate': (processed_documents / total_documents * 100) if total_documents > 0 else 0
            },
            'storage': {
                'upload_files': upload_files,
                'upload_size_mb': upload_size / (1024**2)
            },
            'workers': worker_status
        }
        
        return api_success(health_data)
        
    except Exception as e:
        logger.error(f"Detailed health check error: {e}")
        return server_error('Health check failed')

def check_celery_workers():
    """Check Celery worker status."""
    try:
        from tasks import celery_app
        inspect = celery_app.control.inspect()
        
        # Get worker stats
        stats = inspect.stats()
        active = inspect.active()
        scheduled = inspect.scheduled()
        
        if not stats:
            return {'status': 'no_workers', 'workers': []}
        
        workers = []
        for worker_name, worker_stats in stats.items():
            worker_info = {
                'name': worker_name,
                'status': 'online',
                'pool': worker_stats.get('pool', {}).get('implementation', 'unknown'),
                'processes': worker_stats.get('pool', {}).get('processes', 0),
                'active_tasks': len(active.get(worker_name, [])) if active else 0,
                'scheduled_tasks': len(scheduled.get(worker_name, [])) if scheduled else 0,
                'total_tasks': worker_stats.get('total', {}),
                'rusage': worker_stats.get('rusage', {})
            }
            workers.append(worker_info)
        
        return {
            'status': 'healthy' if workers else 'no_workers',
            'worker_count': len(workers),
            'workers': workers
        }
        
    except Exception as e:
        logger.warning(f"Could not check Celery workers: {e}")
        return {'status': 'unavailable', 'error': str(e)}

@app.route('/api/performance/realtime', methods=['GET'])
@login_required
def realtime_performance():
    """Get real-time performance metrics."""
    try:
        # Get time window
        minutes = request.args.get('minutes', 60, type=int)
        end_time = datetime.utcnow()
        start_time = end_time - timedelta(minutes=minutes)
        
        # Query recent documents
        recent_docs = Document.query.filter(
            Document.user_id == current_user.id,
            Document.upload_date >= start_time
        ).order_by(Document.upload_date.desc()).all()
        
        # Calculate metrics
        metrics = {
            'upload_rate': calculate_upload_rate(recent_docs, minutes),
            'processing_rate': calculate_processing_rate(recent_docs),
            'error_rate': calculate_error_rate(recent_docs),
            'avg_processing_time': calculate_avg_processing_time(recent_docs),
            'queue_depth': get_queue_depth(),
            'throughput': calculate_throughput(recent_docs, minutes)
        }
        
        # Timeline data for charts
        timeline = generate_performance_timeline(recent_docs, minutes)
        
        return api_success({
            'timeframe': {
                'start': start_time.isoformat(),
                'end': end_time.isoformat(),
                'minutes': minutes
            },
            'metrics': metrics,
            'timeline': timeline,
            'document_count': len(recent_docs)
        })
        
    except Exception as e:
        logger.error(f"Realtime performance error: {e}")
        return server_error('Failed to get performance metrics')

def calculate_upload_rate(documents, minutes):
    """Calculate uploads per minute."""
    if not documents or minutes == 0:
        return 0
    return len(documents) / minutes

def calculate_processing_rate(documents):
    """Calculate processing success rate."""
    if not documents:
        return 0
    
    processed = len([d for d in documents if d.processing_status == 'completed'])
    return (processed / len(documents)) * 100

def calculate_error_rate(documents):
    """Calculate error rate percentage."""
    if not documents:
        return 0
    
    failed = len([d for d in documents if d.processing_status == 'failed'])
    return (failed / len(documents)) * 100

def calculate_avg_processing_time(documents):
    """Calculate average processing time in seconds."""
    processing_times = [
        d.processing_time_seconds 
        for d in documents 
        if d.processing_time_seconds and d.processing_status == 'completed'
    ]
    
    if not processing_times:
        return None
    
    return sum(processing_times) / len(processing_times)

def get_queue_depth():
    """Get current queue depth."""
    try:
        return Document.query.filter(
            Document.processing_status.in_(['queued', 'processing'])
        ).count()
    except Exception:
        return 0

def calculate_throughput(documents, minutes):
    """Calculate document throughput (completed per minute)."""
    if not documents or minutes == 0:
        return 0
    
    completed = len([d for d in documents if d.processing_status == 'completed'])
    return completed / minutes

def generate_performance_timeline(documents, minutes):
    """Generate timeline data for performance charts."""
    try:
        # Create time buckets
        end_time = datetime.utcnow()
        bucket_size = max(1, minutes // 20)  # 20 buckets max
        
        buckets = []
        current_time = end_time
        
        for _ in range(20):
            bucket_start = current_time - timedelta(minutes=bucket_size)
            bucket_docs = [
                d for d in documents 
                if bucket_start <= d.upload_date <= current_time
            ]
            
            bucket_data = {
                'timestamp': current_time.isoformat(),
                'uploads': len(bucket_docs),
                'completed': len([d for d in bucket_docs if d.processing_status == 'completed']),
                'failed': len([d for d in bucket_docs if d.processing_status == 'failed']),
                'processing': len([d for d in bucket_docs if d.processing_status in ['queued', 'processing']])
            }
            
            buckets.append(bucket_data)
            current_time = bucket_start
        
        return list(reversed(buckets))
        
    except Exception as e:
        logger.error(f"Timeline generation error: {e}")
        return []

@app.route('/api/performance/optimize', methods=['POST'])
@login_required
def optimize_performance():
    """Trigger performance optimization tasks."""
    try:
        optimization_type = request.json.get('type', 'cleanup')
        
        if optimization_type == 'cleanup':
            # Trigger cleanup task
            try:
                from tasks import cleanup_old_files
                task = cleanup_old_files.delay()
                
                return api_success({
                    'message': 'Cleanup optimization started',
                    'task_id': task.id,
                    'type': 'cleanup'
                })
            except Exception as cleanup_error:
                logger.error(f"Cleanup optimization failed: {cleanup_error}")
                return server_error('Failed to start cleanup optimization')
        
        elif optimization_type == 'restart_workers':
            # This would typically be handled by an external process manager
            return validation_error('Worker restart not available via API')
        
        elif optimization_type == 'clear_cache':
            # Clear any application caches
            try:
                # Clear OCR temporary files
                cleanup_temp_files()
                
                return api_success({
                    'message': 'Cache cleared successfully',
                    'type': 'clear_cache'
                })
            except Exception as cache_error:
                logger.error(f"Cache clear failed: {cache_error}")
                return server_error('Failed to clear cache')
        
        else:
            return validation_error('Invalid optimization type')
            
    except Exception as e:
        logger.error(f"Performance optimization error: {e}")
        return server_error('Optimization failed')

def cleanup_temp_files():
    """Clean up temporary files."""
    import tempfile
    import shutil
    from pathlib import Path
    
    temp_dirs = [tempfile.gettempdir(), './uploads/temp']
    cleaned_count = 0
    
    for temp_dir in temp_dirs:
        if os.path.exists(temp_dir):
            for item in Path(temp_dir).iterdir():
                try:
                    if item.is_file() and 'doktech' in item.name:
                        item.unlink()
                        cleaned_count += 1
                    elif item.is_dir() and 'doktech' in item.name:
                        shutil.rmtree(item)
                        cleaned_count += 1
                except Exception as e:
                    logger.warning(f"Failed to cleanup {item}: {e}")
    
    return cleaned_count

@app.route('/api/monitoring/alerts', methods=['GET'])
@login_required
def get_performance_alerts():
    """Get performance alerts and warnings."""
    try:
        alerts = []
        
        # Check queue depth
        queue_depth = get_queue_depth()
        if queue_depth > 10:
            alerts.append({
                'type': 'warning',
                'category': 'queue',
                'message': f'High queue depth: {queue_depth} documents pending',
                'severity': 'high' if queue_depth > 25 else 'medium'
            })
        
        # Check error rate
        recent_docs = Document.query.filter(
            Document.user_id == current_user.id,
            Document.upload_date >= datetime.utcnow() - timedelta(hours=1)
        ).all()
        
        if recent_docs:
            error_rate = calculate_error_rate(recent_docs)
            if error_rate > 20:
                alerts.append({
                    'type': 'error',
                    'category': 'processing',
                    'message': f'High error rate: {error_rate:.1f}% of recent uploads failed',
                    'severity': 'high' if error_rate > 50 else 'medium'
                })
        
        # Check disk space
        try:
            disk = psutil.disk_usage('/')
            free_gb = disk.free / (1024**3)
            if free_gb < 2.0:
                alerts.append({
                    'type': 'warning',
                    'category': 'storage',
                    'message': f'Low disk space: {free_gb:.1f}GB remaining',
                    'severity': 'high' if free_gb < 0.5 else 'medium'
                })
        except Exception:
            pass
        
        # Check memory usage
        try:
            memory = psutil.virtual_memory()
            if memory.percent > 85:
                alerts.append({
                    'type': 'warning',
                    'category': 'memory',
                    'message': f'High memory usage: {memory.percent:.1f}%',
                    'severity': 'high' if memory.percent > 95 else 'medium'
                })
        except Exception:
            pass
        
        return api_success({
            'alerts': alerts,
            'alert_count': len(alerts),
            'has_critical': any(alert['severity'] == 'high' for alert in alerts)
        })
        
    except Exception as e:
        logger.error(f"Performance alerts error: {e}")
        return server_error('Failed to get performance alerts')