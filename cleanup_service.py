"""
Cleanup Service for Temporary Files and System Maintenance
Handles cleanup of temporary files, old uploads, and system optimization.
"""

import os
import time
import logging
import tempfile
import threading
from datetime import datetime, timedelta
from pathlib import Path

logger = logging.getLogger(__name__)

class CleanupService:
    """Service for managing system cleanup tasks."""
    
    def __init__(self, upload_folder='./uploads'):
        self.upload_folder = upload_folder
        self.temp_folders = [
            tempfile.gettempdir(),
            os.path.join(upload_folder, 'temp'),
            './temp'
        ]
        self.running = False
        self.cleanup_thread = None
        
    def start_background_cleanup(self, interval_hours=6):
        """Start background cleanup service."""
        if self.running:
            logger.warning("Cleanup service already running")
            return
            
        self.running = True
        self.cleanup_thread = threading.Thread(
            target=self._cleanup_loop,
            args=(interval_hours,),
            daemon=True
        )
        self.cleanup_thread.start()
        logger.info("Background cleanup service started")
        
    def stop_background_cleanup(self):
        """Stop background cleanup service."""
        self.running = False
        if self.cleanup_thread:
            self.cleanup_thread.join(timeout=5)
        logger.info("Background cleanup service stopped")
        
    def _cleanup_loop(self, interval_hours):
        """Main cleanup loop."""
        while self.running:
            try:
                self.cleanup_all()
                # Sleep in chunks to allow for clean shutdown
                for _ in range(interval_hours * 60):  # Sleep in 1-minute chunks
                    if not self.running:
                        break
                    time.sleep(60)
            except Exception as e:
                logger.error(f"Cleanup loop error: {e}")
                time.sleep(300)  # Sleep 5 minutes on error
                
    def cleanup_all(self):
        """Perform comprehensive cleanup."""
        try:
            logger.info("Starting comprehensive cleanup")
            
            # Cleanup temporary files
            temp_cleaned = self.cleanup_temp_files()
            
            # Cleanup old uploads (older than 30 days)
            upload_cleaned = self.cleanup_old_uploads(days=30)
            
            # Cleanup processing artifacts
            processing_cleaned = self.cleanup_processing_artifacts()
            
            total_cleaned = temp_cleaned + upload_cleaned + processing_cleaned
            
            logger.info(f"Cleanup completed: {total_cleaned} files/directories removed")
            return total_cleaned
            
        except Exception as e:
            logger.error(f"Comprehensive cleanup error: {e}")
            return 0
            
    def cleanup_temp_files(self, max_age_hours=24):
        """Clean up temporary files older than specified hours."""
        cleaned_count = 0
        cutoff_time = time.time() - (max_age_hours * 3600)
        
        for temp_dir in self.temp_folders:
            if not os.path.exists(temp_dir):
                continue
                
            try:
                for item in Path(temp_dir).iterdir():
                    try:
                        # Check if file/directory is old enough
                        if item.stat().st_mtime < cutoff_time:
                            # Only cleanup items that look like they're from our app
                            if any(pattern in item.name.lower() for pattern in [
                                'doktech', 'tmp_', 'upload_', 'ocr_', 'pdf_', 'image_'
                            ]):
                                if item.is_file():
                                    item.unlink()
                                    cleaned_count += 1
                                elif item.is_dir():
                                    import shutil
                                    shutil.rmtree(item)
                                    cleaned_count += 1
                                    
                    except (OSError, PermissionError) as e:
                        logger.debug(f"Could not cleanup {item}: {e}")
                        
            except Exception as e:
                logger.warning(f"Error cleaning temp directory {temp_dir}: {e}")
                
        logger.info(f"Cleaned {cleaned_count} temporary files")
        return cleaned_count
        
    def cleanup_old_uploads(self, days=30):
        """Clean up old upload files that are no longer needed."""
        if not os.path.exists(self.upload_folder):
            return 0
            
        cleaned_count = 0
        cutoff_time = time.time() - (days * 24 * 3600)
        
        try:
            # Get list of files currently referenced in database
            from app import app, db
            from models import Document
            
            with app.app_context():
                active_files = set()
                try:
                    documents = Document.query.all()
                    for doc in documents:
                        if doc.file_path and os.path.exists(doc.file_path):
                            active_files.add(os.path.basename(doc.file_path))
                except Exception as db_error:
                    logger.warning(f"Could not query database for active files: {db_error}")
                    # If we can't query the database, don't delete anything
                    return 0
                
                # Clean up files not in database and older than cutoff
                for item in Path(self.upload_folder).iterdir():
                    try:
                        if item.is_file() and item.stat().st_mtime < cutoff_time:
                            filename = item.name
                            if filename not in active_files:
                                item.unlink()
                                cleaned_count += 1
                                logger.debug(f"Removed old upload: {filename}")
                                
                    except (OSError, PermissionError) as e:
                        logger.debug(f"Could not cleanup upload {item}: {e}")
                        
        except Exception as e:
            logger.error(f"Error cleaning uploads: {e}")
            
        logger.info(f"Cleaned {cleaned_count} old upload files")
        return cleaned_count
        
    def cleanup_processing_artifacts(self):
        """Clean up OCR and processing artifacts."""
        cleaned_count = 0
        
        # Patterns for processing artifacts
        artifact_patterns = [
            '*.tmp',
            'ocr_*',
            'page_*',
            'converted_*',
            'processed_*'
        ]
        
        artifact_dirs = [
            self.upload_folder,
            os.path.join(self.upload_folder, 'temp'),
            './temp',
            tempfile.gettempdir()
        ]
        
        for directory in artifact_dirs:
            if not os.path.exists(directory):
                continue
                
            try:
                for pattern in artifact_patterns:
                    import glob
                    files = glob.glob(os.path.join(directory, pattern))
                    for file_path in files:
                        try:
                            # Only remove files older than 1 hour
                            if os.path.getmtime(file_path) < time.time() - 3600:
                                os.remove(file_path)
                                cleaned_count += 1
                        except (OSError, PermissionError):
                            pass
                            
            except Exception as e:
                logger.warning(f"Error cleaning artifacts in {directory}: {e}")
                
        logger.info(f"Cleaned {cleaned_count} processing artifacts")
        return cleaned_count
        
    def get_storage_stats(self):
        """Get storage statistics for monitoring."""
        stats = {
            'upload_folder_size': 0,
            'upload_file_count': 0,
            'temp_folder_size': 0,
            'temp_file_count': 0
        }
        
        try:
            # Upload folder stats
            if os.path.exists(self.upload_folder):
                for item in Path(self.upload_folder).rglob('*'):
                    if item.is_file():
                        stats['upload_file_count'] += 1
                        stats['upload_folder_size'] += item.stat().st_size
                        
            # Temp folder stats
            for temp_dir in self.temp_folders:
                if os.path.exists(temp_dir):
                    for item in Path(temp_dir).iterdir():
                        if item.is_file() and any(pattern in item.name.lower() for pattern in [
                            'doktech', 'tmp_', 'upload_', 'ocr_'
                        ]):
                            stats['temp_file_count'] += 1
                            stats['temp_folder_size'] += item.stat().st_size
                            
        except Exception as e:
            logger.error(f"Error getting storage stats: {e}")
            
        # Convert sizes to MB
        stats['upload_folder_size_mb'] = stats['upload_folder_size'] / (1024 * 1024)
        stats['temp_folder_size_mb'] = stats['temp_folder_size'] / (1024 * 1024)
        
        return stats

# Global cleanup service instance
cleanup_service = CleanupService()

def cleanup_temp_files(file_path=None):
    """Clean up specific file or run general cleanup."""
    if file_path and os.path.exists(file_path):
        try:
            os.remove(file_path)
            logger.debug(f"Cleaned up file: {file_path}")
        except Exception as e:
            logger.warning(f"Failed to cleanup {file_path}: {e}")
    else:
        return cleanup_service.cleanup_temp_files()

def start_cleanup_service():
    """Start the background cleanup service."""
    cleanup_service.start_background_cleanup()

def stop_cleanup_service():
    """Stop the background cleanup service."""
    cleanup_service.stop_background_cleanup()

# Auto-start cleanup service when module is imported
if __name__ != '__main__':
    try:
        start_cleanup_service()
        logger.info("Scheduled cleanup service started")
    except Exception as e:
        logger.warning(f"Could not start cleanup service: {e}")

if __name__ == '__main__':
    # Manual cleanup when run directly
    logger.info("Running manual cleanup")
    cleaned = cleanup_service.cleanup_all()
    stats = cleanup_service.get_storage_stats()
    
    print(f"Cleanup completed: {cleaned} items removed")
    print(f"Upload folder: {stats['upload_file_count']} files, {stats['upload_folder_size_mb']:.1f}MB")
    print(f"Temp files: {stats['temp_file_count']} files, {stats['temp_folder_size_mb']:.1f}MB")