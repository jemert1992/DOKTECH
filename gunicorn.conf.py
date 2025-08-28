#!/usr/bin/env python3

# Gunicorn configuration for handling long-running OCR processing
bind = "0.0.0.0:5000"
workers = 1
worker_class = "sync"
worker_connections = 1000
timeout = 900  # 15 minutes timeout for long OCR processing
keepalive = 2
max_requests = 1000
max_requests_jitter = 50
preload_app = True
reload = True

# Bulk upload configuration - handle large file uploads
limit_request_field_size = 0  # No limit on individual field size
limit_request_fields = 32768  # Increase field count for bulk uploads
limit_request_line = 8190  # Increase request line size