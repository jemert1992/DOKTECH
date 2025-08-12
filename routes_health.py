"""
Health and diagnostic endpoints for DOKTECH platform
"""
import os
import time
import logging
from datetime import datetime, timedelta
from flask import jsonify, request
from flask_login import current_user, login_required
from app import app, db
from models import Document, ChatSession, User
from api_utils import api_success, api_error

# Store recent errors for debugging
recent_errors = []
MAX_STORED_ERRORS = 50

def log_api_error(error_data):
    """Store error for debugging"""
    global recent_errors
    error_entry = {
        'timestamp': datetime.utcnow().isoformat(),
        'user_id': getattr(current_user, 'id', None),
        'endpoint': request.endpoint,
        'method': request.method,
        'path': request.path,
        'error': error_data
    }
    recent_errors.append(error_entry)
    
    # Keep only recent errors
    if len(recent_errors) > MAX_STORED_ERRORS:
        recent_errors.pop(0)

@app.route('/health')
def health_check():
    """Basic health check endpoint"""
    try:
        # Test database connection
        db_status = "healthy"
        try:
            db.session.execute("SELECT 1").fetchone()
        except Exception as e:
            db_status = f"unhealthy: {str(e)}"
        
        # Check if OpenAI API key is present
        openai_status = "configured" if os.environ.get("OPENAI_API_KEY") else "not configured"
        
        # Check Google Vision API
        vision_status = "configured" if os.environ.get("GOOGLE_CLOUD_API_KEY") else "not configured"
        
        health_data = {
            "status": "healthy" if db_status == "healthy" else "degraded",
            "timestamp": datetime.utcnow().isoformat(),
            "version": "1.0.0",
            "services": {
                "database": db_status,
                "openai": openai_status,
                "google_vision": vision_status
            }
        }
        
        return jsonify(health_data)
        
    except Exception as e:
        return jsonify({
            "status": "unhealthy",
            "timestamp": datetime.utcnow().isoformat(),
            "error": str(e)
        }), 500

@app.route('/debug/last-errors')
@login_required
def debug_last_errors():
    """Show recent API errors for debugging (dev/admin only)"""
    if not current_user.is_authenticated:
        return api_error("UNAUTHORIZED", "Authentication required", 401)
    
    # In production, you might want to restrict this to admin users
    # For now, any authenticated user can access
    
    return api_success({
        "recent_errors": recent_errors[-20:],  # Last 20 errors
        "total_stored": len(recent_errors),
        "timestamp": datetime.utcnow().isoformat()
    })

@app.route('/stats')
@login_required
def platform_stats():
    """Platform statistics endpoint"""
    try:
        # Get user-specific stats
        user_docs = Document.query.filter_by(user_id=current_user.id).count()
        user_chats = ChatSession.query.filter_by(user_id=current_user.id).count()
        
        # Recent activity (last 24 hours)
        yesterday = datetime.utcnow() - timedelta(days=1)
        recent_docs = Document.query.filter_by(user_id=current_user.id)\
            .filter(Document.upload_date >= yesterday).count()
        recent_chats = ChatSession.query.filter_by(user_id=current_user.id)\
            .filter(ChatSession.created_at >= yesterday).count()
        
        # Processing status
        processing_docs = Document.query.filter_by(
            user_id=current_user.id, 
            processed=False
        ).count()
        
        stats_data = {
            "user_stats": {
                "total_documents": user_docs,
                "total_chat_sessions": user_chats,
                "documents_processing": processing_docs,
                "recent_documents": recent_docs,
                "recent_chats": recent_chats
            },
            "timestamp": datetime.utcnow().isoformat()
        }
        
        return api_success(stats_data)
        
    except Exception as e:
        logging.error(f"Stats error: {e}")
        return api_error("STATS_ERROR", "Unable to retrieve statistics", 500)

@app.route('/api/test-connection', methods=['POST'])
@login_required
def test_api_connection():
    """Test API connection and authentication"""
    try:
        # Validate that API client is working
        data = request.get_json() or {}
        test_message = data.get('test_message', 'API connection test')
        
        return api_success({
            "message": f"Connection successful! Received: {test_message}",
            "user_id": current_user.id,
            "timestamp": datetime.utcnow().isoformat(),
            "api_version": "1.0"
        })
        
    except Exception as e:
        return api_error("CONNECTION_TEST_FAILED", str(e), 500)

# Error handler for API errors
@app.errorhandler(400)
def handle_bad_request(e):
    """Handle 400 errors with consistent JSON response"""
    return api_error("BAD_REQUEST", "Invalid request", 400)

@app.errorhandler(401)
def handle_unauthorized(e):
    """Handle 401 errors with consistent JSON response"""
    return api_error("UNAUTHORIZED", "Authentication required", 401)

@app.errorhandler(403)
def handle_forbidden(e):
    """Handle 403 errors with consistent JSON response"""
    return api_error("FORBIDDEN", "Access denied", 403)

@app.errorhandler(404)
def handle_not_found(e):
    """Handle 404 errors with consistent JSON response"""
    if request.path.startswith('/api/'):
        return api_error("NOT_FOUND", "Resource not found", 404)
    # For non-API routes, let Flask handle normally
    return e

@app.errorhandler(429)
def handle_rate_limit(e):
    """Handle rate limit errors"""
    return api_error("RATE_LIMIT_EXCEEDED", "Too many requests", 429)

@app.errorhandler(500)
def handle_server_error(e):
    """Handle 500 errors with consistent JSON response"""
    logging.error(f"Server error: {e}")
    if request.path.startswith('/api/'):
        return api_error("INTERNAL_ERROR", "Internal server error", 500)
    # For non-API routes, let Flask handle normally
    return e