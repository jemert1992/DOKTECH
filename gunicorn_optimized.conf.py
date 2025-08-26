"""
Optimized Gunicorn configuration for DOKTECH deployment
Performance-tuned for fast startup and responsive handling
"""

import multiprocessing
import os

# Server socket
bind = "0.0.0.0:5000"
backlog = 2048

# Worker processes
workers = min(4, multiprocessing.cpu_count() * 2 + 1)
worker_class = "sync"
worker_connections = 1000
timeout = 30
keepalive = 2

# Restart workers after this many requests, to prevent memory leaks
max_requests = 1000
max_requests_jitter = 100

# Logging
loglevel = "warning"  # Reduced logging for performance
errorlog = "-"
accesslog = None  # Disable access logging for performance

# Security
limit_request_line = 8190
limit_request_fields = 100
limit_request_field_size = 8190

# Performance optimizations
preload_app = True  # Load application code before workers fork
reuse_port = True   # Improve performance on multi-core systems

# Memory and resource management
worker_tmp_dir = "/dev/shm"  # Use RAM for worker temporary files
tmp_upload_dir = None

# Process naming
proc_name = "doktech-app"

# Development vs Production settings
if os.environ.get("REPL_ID"):
    # Replit-specific optimizations
    workers = 2  # Reduce workers for Replit resource constraints
    timeout = 60  # Longer timeout for Replit
    worker_class = "sync"
    max_requests = 500
    loglevel = "info"