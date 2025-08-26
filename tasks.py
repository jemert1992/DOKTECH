"""
Celery Tasks for Asynchronous Document Processing
Handles OCR, AI analysis, and document processing in background workers.
"""

import os
import logging
import traceback
from datetime import datetime
from celery import Celery
from celery.signals import task_prerun, task_postrun, task_failure
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Configure Celery
redis_url = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')
celery_app = Celery('doktech_tasks', broker=redis_url, backend=redis_url)

# Celery configuration
celery_app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
    task_track_started=True,
    task_time_limit=600,  # 10 minutes max per task
    task_soft_time_limit=540,  # 9 minutes soft limit
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=50,
    result_expires=3600,  # Results expire after 1 hour
    broker_connection_retry_on_startup=True,
)

# Setup database connection for tasks
DATABASE_URL = os.environ.get('DATABASE_URL')
if DATABASE_URL:
    engine = create_engine(DATABASE_URL)
    Session = sessionmaker(bind=engine)
else:
    engine = None
    Session = None

logger = logging.getLogger(__name__)

def get_db_session():
    """Get database session for task operations."""
    if Session:
        return Session()
    return None

@task_prerun.connect
def task_prerun_handler(sender=None, task_id=None, task=None, args=None, kwargs=None, **kwds):
    """Log task start."""
    logger.info(f"Task {task.name} started with ID {task_id}")

@task_postrun.connect  
def task_postrun_handler(sender=None, task_id=None, task=None, args=None, kwargs=None, retval=None, state=None, **kwds):
    """Log task completion."""
    logger.info(f"Task {task.name} completed with ID {task_id}, state: {state}")

@task_failure.connect
def task_failure_handler(sender=None, task_id=None, exception=None, traceback=None, einfo=None, **kwds):
    """Log task failures."""
    logger.error(f"Task {sender.name} failed with ID {task_id}: {exception}")
    logger.error(f"Traceback: {traceback}")

@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def process_document_async(self, document_id, user_id=None):
    """
    Asynchronously process a document with OCR and AI analysis.
    
    Args:
        document_id: ID of the document to process
        user_id: ID of the user who uploaded the document
    
    Returns:
        dict: Processing results with status and extracted data
    """
    session = None
    try:
        logger.info(f"Starting async processing for document {document_id}")
        session = get_db_session()
        
        if not session:
            raise Exception("Database connection not available")
        
        # Import models and services here to avoid circular imports
        from models import Document
        from ocr_service import extract_text_from_file
        from ai_service import analyze_document_with_ai
        from google_vision_service import extract_text_with_google_vision
        
        # Get document from database
        document = session.query(Document).filter_by(id=document_id).first()
        if not document:
            raise Exception(f"Document {document_id} not found")
        
        # Update status to processing
        document.processing_status = 'processing'
        document.processing_started_at = datetime.utcnow()
        session.commit()
        
        # Check if file exists
        file_path = document.file_path
        if not file_path or not os.path.exists(file_path):
            raise Exception(f"File not found: {file_path}")
        
        # Progress tracking
        self.update_state(
            state='PROGRESS',
            meta={'current': 10, 'total': 100, 'status': 'Starting OCR processing...'}
        )
        
        # Extract text using parallel OCR methods
        ocr_results = extract_text_parallel(file_path, document.original_filename)
        
        if not ocr_results.get('text'):
            raise Exception("OCR failed to extract any text")
        
        # Update document with OCR results
        document.extracted_text = ocr_results['text']
        document.page_count = ocr_results.get('page_count', 1)
        document.ocr_confidence = ocr_results.get('confidence', 0.0)
        document.processing_method = ocr_results.get('method', 'unknown')
        
        self.update_state(
            state='PROGRESS',
            meta={'current': 50, 'total': 100, 'status': 'Running AI analysis...'}
        )
        
        # AI analysis
        if len(ocr_results['text']) > 100:  # Only analyze if substantial text
            ai_results = analyze_document_with_ai(
                ocr_results['text'], 
                document.original_filename
            )
            
            if ai_results and ai_results.get('document_type'):
                document.document_type = ai_results['document_type']
                document.ai_summary = ai_results.get('summary', '')
                document.key_insights = ai_results.get('key_insights', [])
                document.industry_category = ai_results.get('industry', '')
        
        self.update_state(
            state='PROGRESS',
            meta={'current': 80, 'total': 100, 'status': 'Finalizing processing...'}
        )
        
        # Mark as processed
        document.processed = True
        document.processing_status = 'completed'
        document.processing_completed_at = datetime.utcnow()
        
        # Calculate processing time
        if document.processing_started_at:
            processing_time = (document.processing_completed_at - document.processing_started_at).total_seconds()
            document.processing_time_seconds = processing_time
        
        session.commit()
        
        logger.info(f"Successfully processed document {document_id}")
        
        return {
            'status': 'completed',
            'document_id': document_id,
            'text_length': len(ocr_results['text']),
            'page_count': document.page_count,
            'document_type': document.document_type,
            'processing_time': document.processing_time_seconds
        }
        
    except Exception as exc:
        logger.error(f"Error processing document {document_id}: {exc}")
        logger.error(traceback.format_exc())
        
        # Update document status to failed
        if session:
            try:
                document = session.query(Document).filter_by(id=document_id).first()
                if document:
                    document.processing_status = 'failed'
                    document.processing_error = str(exc)
                    document.processing_completed_at = datetime.utcnow()
                session.commit()
            except Exception as db_error:
                logger.error(f"Failed to update document status: {db_error}")
        
        # Retry logic
        if self.request.retries < self.max_retries:
            logger.info(f"Retrying document {document_id} (attempt {self.request.retries + 1})")
            raise self.retry(countdown=60 * (self.request.retries + 1))
        
        raise exc
        
    finally:
        if session:
            session.close()

def extract_text_parallel(file_path, filename):
    """
    Extract text using parallel OCR methods for better reliability and performance.
    
    Args:
        file_path: Path to the file
        filename: Original filename for context
    
    Returns:
        dict: OCR results with text, confidence, and metadata
    """
    import concurrent.futures
    from threading import Lock
    
    results = {}
    results_lock = Lock()
    
    def try_google_vision():
        """Try Google Vision OCR."""
        try:
            from google_vision_service import extract_text_with_google_vision
            result = extract_text_with_google_vision(file_path)
            if result and result.get('text'):
                with results_lock:
                    results['google_vision'] = {
                        'text': result['text'],
                        'confidence': result.get('confidence', 0.9),
                        'method': 'google_vision',
                        'page_count': result.get('page_count', 1)
                    }
        except Exception as e:
            logger.warning(f"Google Vision OCR failed: {e}")
    
    def try_tesseract():
        """Try Tesseract OCR."""
        try:
            from ocr_service import extract_text_from_file
            result = extract_text_from_file(file_path, filename)
            if result and result.get('text'):
                with results_lock:
                    results['tesseract'] = {
                        'text': result['text'],
                        'confidence': result.get('confidence', 0.7),
                        'method': 'tesseract',
                        'page_count': result.get('page_count', 1)
                    }
        except Exception as e:
            logger.warning(f"Tesseract OCR failed: {e}")
    
    # Run OCR methods in parallel
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(try_google_vision),
            executor.submit(try_tesseract)
        ]
        
        # Wait for completion with timeout
        concurrent.futures.wait(futures, timeout=300)  # 5 minute timeout
    
    # Choose best result
    if 'google_vision' in results and results['google_vision']['text']:
        return results['google_vision']
    elif 'tesseract' in results and results['tesseract']['text']:
        return results['tesseract']
    else:
        raise Exception("All OCR methods failed to extract text")

@celery_app.task(bind=True, max_retries=2)
def process_batch_documents(self, document_ids, user_id=None):
    """
    Process multiple documents in a batch with progress tracking.
    
    Args:
        document_ids: List of document IDs to process
        user_id: ID of the user who uploaded the documents
    
    Returns:
        dict: Batch processing results
    """
    try:
        logger.info(f"Starting batch processing for {len(document_ids)} documents")
        
        total_docs = len(document_ids)
        completed = 0
        failed = 0
        results = []
        
        for i, doc_id in enumerate(document_ids):
            try:
                # Update progress
                self.update_state(
                    state='PROGRESS',
                    meta={
                        'current': i,
                        'total': total_docs,
                        'status': f'Processing document {i+1} of {total_docs}...',
                        'completed': completed,
                        'failed': failed
                    }
                )
                
                # Process individual document
                result = process_document_async.apply(args=[doc_id, user_id])
                
                if result.successful():
                    completed += 1
                    results.append({
                        'document_id': doc_id,
                        'status': 'success',
                        'result': result.result
                    })
                else:
                    failed += 1
                    results.append({
                        'document_id': doc_id,
                        'status': 'failed',
                        'error': str(result.result)
                    })
                    
            except Exception as e:
                failed += 1
                results.append({
                    'document_id': doc_id,
                    'status': 'failed',
                    'error': str(e)
                })
                logger.error(f"Failed to process document {doc_id}: {e}")
        
        logger.info(f"Batch processing completed: {completed} successful, {failed} failed")
        
        return {
            'status': 'completed',
            'total_documents': total_docs,
            'completed': completed,
            'failed': failed,
            'results': results
        }
        
    except Exception as exc:
        logger.error(f"Batch processing error: {exc}")
        
        if self.request.retries < self.max_retries:
            raise self.retry(countdown=120)
        
        raise exc

@celery_app.task
def cleanup_old_files():
    """
    Cleanup old temporary files and failed processing artifacts.
    Runs periodically to maintain system health.
    """
    try:
        import shutil
        from pathlib import Path
        
        logger.info("Starting cleanup of old files")
        
        # Cleanup temp directories older than 24 hours
        temp_dirs = ['/tmp', './uploads/temp']
        cleaned_files = 0
        
        for temp_dir in temp_dirs:
            if os.path.exists(temp_dir):
                for item in Path(temp_dir).iterdir():
                    try:
                        if item.is_file() and item.stat().st_mtime < (datetime.now().timestamp() - 86400):
                            item.unlink()
                            cleaned_files += 1
                        elif item.is_dir() and item.stat().st_mtime < (datetime.now().timestamp() - 86400):
                            shutil.rmtree(item)
                            cleaned_files += 1
                    except Exception as e:
                        logger.warning(f"Failed to cleanup {item}: {e}")
        
        logger.info(f"Cleanup completed: {cleaned_files} files/directories removed")
        return {'cleaned_files': cleaned_files}
        
    except Exception as e:
        logger.error(f"Cleanup error: {e}")
        raise

@celery_app.task
def health_check():
    """
    Health check task to verify worker functionality.
    """
    try:
        # Test database connection
        session = get_db_session()
        if session:
            session.execute('SELECT 1')
            session.close()
            db_status = 'healthy'
        else:
            db_status = 'unavailable'
        
        # Test file system access
        test_file = '/tmp/health_check.txt'
        try:
            with open(test_file, 'w') as f:
                f.write('health check')
            os.remove(test_file)
            fs_status = 'healthy'
        except Exception:
            fs_status = 'error'
        
        return {
            'timestamp': datetime.utcnow().isoformat(),
            'database': db_status,
            'filesystem': fs_status,
            'worker_id': os.getpid()
        }
        
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return {
            'timestamp': datetime.utcnow().isoformat(),
            'status': 'error',
            'error': str(e)
        }

# Periodic tasks configuration
from celery.schedules import crontab

celery_app.conf.beat_schedule = {
    'cleanup-old-files': {
        'task': 'tasks.cleanup_old_files',
        'schedule': crontab(hour=2, minute=0),  # Run daily at 2 AM
    },
    'health-check': {
        'task': 'tasks.health_check',
        'schedule': 60.0,  # Run every minute
    },
}

if __name__ == '__main__':
    celery_app.start()