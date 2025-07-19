"""
Cleanup service for managing temporary files and maintaining system health.
"""

import os
import time
import logging
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

class CleanupService:
    """Service for cleaning up temporary files and maintaining system resources."""
    
    def __init__(self, uploads_dir='uploads'):
        self.uploads_dir = uploads_dir
        self.max_file_age_days = 7  # Keep files for 7 days
        
    def cleanup_old_files(self):
        """Remove files older than max_file_age_days."""
        try:
            if not os.path.exists(self.uploads_dir):
                return 0
                
            cutoff_time = time.time() - (self.max_file_age_days * 24 * 60 * 60)
            removed_count = 0
            
            for filename in os.listdir(self.uploads_dir):
                filepath = os.path.join(self.uploads_dir, filename)
                
                # Only process files, not directories
                if not os.path.isfile(filepath):
                    continue
                    
                # Check file age
                file_mtime = os.path.getmtime(filepath)
                if file_mtime < cutoff_time:
                    try:
                        os.remove(filepath)
                        removed_count += 1
                        logger.info(f"Cleaned up old file: {filename}")
                    except Exception as e:
                        logger.warning(f"Failed to remove old file {filename}: {e}")
                        
            if removed_count > 0:
                logger.info(f"Cleanup completed: removed {removed_count} old files")
            return removed_count
            
        except Exception as e:
            logger.error(f"Cleanup service error: {e}")
            return 0
    
    def get_directory_stats(self):
        """Get statistics about the uploads directory."""
        try:
            if not os.path.exists(self.uploads_dir):
                return {'files': 0, 'total_size': 0, 'oldest_file': None}
                
            file_count = 0
            total_size = 0
            oldest_time = None
            
            for filename in os.listdir(self.uploads_dir):
                filepath = os.path.join(self.uploads_dir, filename)
                
                if os.path.isfile(filepath):
                    file_count += 1
                    total_size += os.path.getsize(filepath)
                    
                    file_mtime = os.path.getmtime(filepath)
                    if oldest_time is None or file_mtime < oldest_time:
                        oldest_time = file_mtime
            
            return {
                'files': file_count,
                'total_size': total_size,
                'total_size_mb': round(total_size / (1024 * 1024), 2),
                'oldest_file': datetime.fromtimestamp(oldest_time) if oldest_time else None
            }
            
        except Exception as e:
            logger.error(f"Error getting directory stats: {e}")
            return {'files': 0, 'total_size': 0, 'oldest_file': None}
    
    def cleanup_temp_processing_files(self):
        """Clean up any temporary files left from processing."""
        import tempfile
        import glob
        
        try:
            temp_dir = tempfile.gettempdir()
            # Look for our temporary files (usually start with 'tmp' and contain 'pdf')
            pattern = os.path.join(temp_dir, '*pdf*')
            temp_files = glob.glob(pattern)
            
            removed_count = 0
            cutoff_time = time.time() - (1 * 60 * 60)  # 1 hour old
            
            for temp_file in temp_files:
                try:
                    if os.path.getmtime(temp_file) < cutoff_time:
                        os.remove(temp_file)
                        removed_count += 1
                        logger.info(f"Cleaned up temp file: {temp_file}")
                except Exception as e:
                    logger.warning(f"Failed to remove temp file {temp_file}: {e}")
            
            return removed_count
            
        except Exception as e:
            logger.error(f"Error cleaning temp files: {e}")
            return 0

# Global cleanup service instance
cleanup_service = CleanupService()

def run_cleanup():
    """Run all cleanup operations."""
    try:
        removed_files = cleanup_service.cleanup_old_files()
        removed_temp = cleanup_service.cleanup_temp_processing_files()
        stats = cleanup_service.get_directory_stats()
        
        logger.info(f"Cleanup summary: {removed_files} old files, {removed_temp} temp files removed. "
                   f"Current: {stats['files']} files, {stats['total_size_mb']}MB")
        
        return {
            'removed_files': removed_files,
            'removed_temp': removed_temp,
            'current_stats': stats
        }
    except Exception as e:
        logger.error(f"Cleanup run failed: {e}")
        return None

def schedule_cleanup():
    """Schedule periodic cleanup (to be called from a cron job or background task)."""
    import threading
    import time
    
    def cleanup_worker():
        while True:
            try:
                time.sleep(3600)  # Run every hour
                run_cleanup()
            except Exception as e:
                logger.error(f"Scheduled cleanup failed: {e}")
                time.sleep(300)  # Wait 5 minutes before retry
    
    # Start cleanup thread
    cleanup_thread = threading.Thread(target=cleanup_worker, daemon=True)
    cleanup_thread.start()
    logger.info("Scheduled cleanup service started")