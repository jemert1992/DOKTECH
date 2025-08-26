#!/usr/bin/env python3
"""
Worker Management Script for DOKTECH
Manages Celery workers, beat scheduler, and monitoring.
"""

import os
import sys
import time
import signal
import logging
import subprocess
import multiprocessing
from pathlib import Path
from celery_config import get_worker_command, get_beat_command, get_flower_command

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('workers.log')
    ]
)
logger = logging.getLogger(__name__)

class WorkerManager:
    """Manages Celery worker processes."""
    
    def __init__(self):
        self.processes = {}
        self.running = False
        
        # Register signal handlers
        signal.signal(signal.SIGINT, self.signal_handler)
        signal.signal(signal.SIGTERM, self.signal_handler)
    
    def signal_handler(self, signum, frame):
        """Handle shutdown signals."""
        logger.info(f"Received signal {signum}, shutting down...")
        self.stop_all()
        sys.exit(0)
    
    def start_worker(self, name, command, check_health=True):
        """Start a worker process."""
        try:
            logger.info(f"Starting {name}...")
            
            # Set environment variables
            env = os.environ.copy()
            env['PYTHONPATH'] = str(Path.cwd())
            
            process = subprocess.Popen(
                command,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                bufsize=1
            )
            
            self.processes[name] = {
                'process': process,
                'command': command,
                'start_time': time.time(),
                'restart_count': 0
            }
            
            logger.info(f"{name} started with PID {process.pid}")
            
            if check_health:
                # Give process time to start
                time.sleep(2)
                if process.poll() is not None:
                    stdout, _ = process.communicate()
                    logger.error(f"{name} failed to start: {stdout}")
                    return False
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to start {name}: {e}")
            return False
    
    def stop_worker(self, name):
        """Stop a worker process."""
        if name not in self.processes:
            return
        
        worker_info = self.processes[name]
        process = worker_info['process']
        
        logger.info(f"Stopping {name} (PID {process.pid})...")
        
        try:
            # Try graceful shutdown first
            process.terminate()
            
            # Wait for graceful shutdown
            try:
                process.wait(timeout=10)
                logger.info(f"{name} stopped gracefully")
            except subprocess.TimeoutExpired:
                # Force kill if necessary
                logger.warning(f"{name} did not stop gracefully, forcing...")
                process.kill()
                process.wait()
                logger.info(f"{name} force stopped")
                
        except Exception as e:
            logger.error(f"Error stopping {name}: {e}")
        
        del self.processes[name]
    
    def restart_worker(self, name):
        """Restart a worker process."""
        if name not in self.processes:
            logger.warning(f"Cannot restart {name}: not running")
            return False
        
        worker_info = self.processes[name]
        command = worker_info['command']
        
        # Increment restart count
        worker_info['restart_count'] += 1
        
        logger.info(f"Restarting {name} (restart #{worker_info['restart_count']})")
        
        self.stop_worker(name)
        time.sleep(1)
        return self.start_worker(name, command)
    
    def check_worker_health(self, name):
        """Check if a worker is healthy."""
        if name not in self.processes:
            return False
        
        process = self.processes[name]['process']
        
        # Check if process is still running
        if process.poll() is not None:
            logger.warning(f"{name} has stopped unexpectedly")
            return False
        
        # Check memory usage (basic check)
        try:
            import psutil
            worker_process = psutil.Process(process.pid)
            memory_mb = worker_process.memory_info().rss / 1024 / 1024
            
            # Restart if memory usage is too high (>1GB)
            if memory_mb > 1024:
                logger.warning(f"{name} using too much memory: {memory_mb:.1f}MB")
                return False
                
        except (ImportError, psutil.NoSuchProcess):
            pass
        
        return True
    
    def monitor_workers(self):
        """Monitor worker health and restart if needed."""
        while self.running:
            try:
                for name in list(self.processes.keys()):
                    if not self.check_worker_health(name):
                        worker_info = self.processes[name]
                        
                        # Prevent restart loops
                        if worker_info['restart_count'] >= 5:
                            logger.error(f"{name} has restarted too many times, stopping")
                            self.stop_worker(name)
                            continue
                        
                        # Restart unhealthy worker
                        self.restart_worker(name)
                
                # Sleep before next check
                time.sleep(30)
                
            except Exception as e:
                logger.error(f"Error in worker monitoring: {e}")
                time.sleep(10)
    
    def start_all(self):
        """Start all workers and monitoring."""
        logger.info("Starting DOKTECH Worker Manager")
        
        # Check Redis connection
        if not self.check_redis():
            logger.error("Redis not available, cannot start workers")
            return False
        
        self.running = True
        
        # Start Celery worker
        if not self.start_worker('celery_worker', get_worker_command()):
            logger.error("Failed to start main worker")
            return False
        
        # Start Celery beat scheduler
        if not self.start_worker('celery_beat', get_beat_command()):
            logger.warning("Failed to start beat scheduler")
        
        # Start Flower monitoring (optional)
        if os.environ.get('ENABLE_FLOWER', 'false').lower() == 'true':
            if not self.start_worker('flower', get_flower_command(), check_health=False):
                logger.warning("Failed to start Flower monitoring")
        
        logger.info("All workers started successfully")
        
        # Start monitoring in background
        import threading
        monitor_thread = threading.Thread(target=self.monitor_workers, daemon=True)
        monitor_thread.start()
        
        return True
    
    def stop_all(self):
        """Stop all workers."""
        logger.info("Stopping all workers...")
        self.running = False
        
        # Stop in reverse order
        worker_names = list(self.processes.keys())
        for name in reversed(worker_names):
            self.stop_worker(name)
        
        logger.info("All workers stopped")
    
    def check_redis(self):
        """Check Redis connection."""
        try:
            import redis
            redis_url = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')
            r = redis.from_url(redis_url)
            r.ping()
            logger.info("Redis connection successful")
            return True
        except Exception as e:
            logger.error(f"Redis connection failed: {e}")
            return False
    
    def status(self):
        """Get worker status."""
        if not self.processes:
            print("No workers running")
            return
        
        print("\nWorker Status:")
        print("-" * 60)
        
        for name, info in self.processes.items():
            process = info['process']
            uptime = time.time() - info['start_time']
            
            status = "RUNNING" if process.poll() is None else "STOPPED"
            
            print(f"{name:15} | PID: {process.pid:6} | Status: {status:8} | "
                  f"Uptime: {uptime:6.1f}s | Restarts: {info['restart_count']}")
    
    def run(self):
        """Main run loop."""
        if not self.start_all():
            return 1
        
        try:
            # Keep main thread alive
            while self.running:
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info("Received interrupt signal")
        finally:
            self.stop_all()
        
        return 0

def main():
    """Main entry point."""
    if len(sys.argv) > 1:
        command = sys.argv[1]
        
        if command == 'status':
            manager = WorkerManager()
            manager.status()
            return 0
        elif command == 'stop':
            # Send SIGTERM to running workers
            try:
                with open('workers.pid', 'r') as f:
                    pid = int(f.read().strip())
                os.kill(pid, signal.SIGTERM)
                logger.info(f"Sent stop signal to PID {pid}")
            except (FileNotFoundError, ValueError, ProcessLookupError):
                logger.warning("No running workers found")
            return 0
        elif command in ['help', '-h', '--help']:
            print("Usage: python start_workers.py [command]")
            print("Commands:")
            print("  start   - Start all workers (default)")
            print("  stop    - Stop all workers")
            print("  status  - Show worker status")
            print("  help    - Show this help")
            return 0
    
    # Default: start workers
    manager = WorkerManager()
    
    # Write PID file
    with open('workers.pid', 'w') as f:
        f.write(str(os.getpid()))
    
    try:
        return manager.run()
    finally:
        # Cleanup PID file
        try:
            os.remove('workers.pid')
        except FileNotFoundError:
            pass

if __name__ == '__main__':
    sys.exit(main())