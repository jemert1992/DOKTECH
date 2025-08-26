"""
Celery Configuration and Worker Management
Provides optimized configuration for document processing workloads.
"""

import os
from celery import Celery
from celery.schedules import crontab

# Redis configuration
REDIS_URL = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')

# Celery application factory
def create_celery_app():
    """Create and configure Celery application."""
    
    celery = Celery('doktech_tasks')
    
    # Broker and backend configuration
    celery.conf.update(
        broker_url=REDIS_URL,
        result_backend=REDIS_URL,
        
        # Serialization
        task_serializer='json',
        accept_content=['json'],
        result_serializer='json',
        
        # Timezone
        timezone='UTC',
        enable_utc=True,
        
        # Task execution settings
        task_track_started=True,
        task_time_limit=600,  # 10 minutes max per task
        task_soft_time_limit=540,  # 9 minutes soft limit
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        
        # Worker settings
        worker_prefetch_multiplier=1,  # One task at a time for memory efficiency
        worker_max_tasks_per_child=50,  # Restart worker after 50 tasks
        worker_disable_rate_limits=False,
        
        # Result settings
        result_expires=3600,  # Results expire after 1 hour
        result_compression='gzip',
        
        # Connection settings
        broker_connection_retry_on_startup=True,
        broker_connection_retry=True,
        broker_connection_max_retries=10,
        
        # Task routing
        task_routes={
            'tasks.process_document_async': {'queue': 'document_processing'},
            'tasks.process_batch_documents': {'queue': 'batch_processing'},
            'tasks.cleanup_old_files': {'queue': 'maintenance'},
            'tasks.health_check': {'queue': 'monitoring'}
        },
        
        # Queue configuration
        task_default_queue='default',
        task_create_missing_queues=True,
        
        # Monitoring
        worker_send_task_events=True,
        task_send_sent_event=True,
        
        # Beat schedule for periodic tasks
        beat_schedule={
            'cleanup-old-files': {
                'task': 'tasks.cleanup_old_files',
                'schedule': crontab(hour=2, minute=0),  # Daily at 2 AM
            },
            'health-check': {
                'task': 'tasks.health_check',
                'schedule': 60.0,  # Every minute
            },
        },
        beat_scheduler='celery.beat:PersistentScheduler',
    )
    
    return celery

# Worker optimization settings
WORKER_SETTINGS = {
    'concurrency': int(os.environ.get('CELERY_CONCURRENCY', 2)),  # Number of worker processes
    'max_memory_per_child': int(os.environ.get('CELERY_MAX_MEMORY', 512 * 1024)),  # 512MB per child
    'optimization': 'fair',  # Fair task distribution
    'pool': 'prefork',  # Use prefork pool for CPU-intensive tasks
    'autoscale': '4,1',  # Scale between 1-4 workers based on load
}

# Monitoring configuration
MONITORING_CONFIG = {
    'flower_port': int(os.environ.get('FLOWER_PORT', 5555)),
    'flower_broker_api': REDIS_URL,
    'flower_persistent': True,
    'flower_db': 'flower.db',
    'flower_basic_auth': os.environ.get('FLOWER_AUTH', 'admin:doktech123'),
}

# Performance tuning for document processing
PERFORMANCE_CONFIG = {
    # OCR processing limits
    'max_file_size_mb': 16,
    'max_pages_per_document': 100,
    'ocr_timeout_seconds': 300,  # 5 minutes
    
    # Parallel processing
    'enable_parallel_ocr': True,
    'max_ocr_threads': 2,
    
    # Memory management
    'cleanup_temp_files': True,
    'temp_file_retention_hours': 24,
    
    # Retry configuration
    'max_retries': 3,
    'retry_delay_seconds': 60,
    'exponential_backoff': True,
    
    # Batch processing
    'max_batch_size': 25,
    'batch_timeout_multiplier': 2,
}

# Queue priority settings
QUEUE_PRIORITIES = {
    'urgent': 10,        # Critical processing
    'high': 7,          # Real-time uploads
    'normal': 5,        # Regular processing
    'low': 3,           # Batch operations
    'maintenance': 1    # Background tasks
}

def get_worker_command():
    """Generate optimized Celery worker command."""
    concurrency = WORKER_SETTINGS['concurrency']
    max_memory = WORKER_SETTINGS['max_memory_per_child']
    
    return [
        'celery',
        '-A', 'tasks',
        'worker',
        '--loglevel=info',
        f'--concurrency={concurrency}',
        f'--max-memory-per-child={max_memory}',
        '--pool=prefork',
        '--optimization=fair',
        '--without-gossip',
        '--without-mingle',
        '--without-heartbeat',
        f'--queues=document_processing,batch_processing,default,maintenance,monitoring'
    ]

def get_beat_command():
    """Generate Celery beat command for periodic tasks."""
    return [
        'celery',
        '-A', 'tasks',
        'beat',
        '--loglevel=info',
        '--scheduler=celery.beat:PersistentScheduler'
    ]

def get_flower_command():
    """Generate Flower monitoring command."""
    port = MONITORING_CONFIG['flower_port']
    auth = MONITORING_CONFIG['flower_basic_auth']
    
    return [
        'celery',
        '-A', 'tasks',
        'flower',
        f'--port={port}',
        f'--basic_auth={auth}',
        '--persistent=True',
        '--db=flower.db',
        '--max_tasks=1000',
        '--enable_events=True'
    ]

if __name__ == '__main__':
    print("Celery Configuration:")
    print(f"Redis URL: {REDIS_URL}")
    print(f"Worker Settings: {WORKER_SETTINGS}")
    print(f"Performance Config: {PERFORMANCE_CONFIG}")
    print("\nWorker Command:")
    print(" ".join(get_worker_command()))
    print("\nBeat Command:")
    print(" ".join(get_beat_command()))
    print("\nFlower Command:")
    print(" ".join(get_flower_command()))