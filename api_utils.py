"""
API utility functions for standardized responses and error handling
"""
import logging
import uuid
from functools import wraps
from flask import jsonify, request, g
from flask_login import current_user

# Request ID generation for logging
def generate_request_id():
    return str(uuid.uuid4())[:8]

def get_request_id():
    if not hasattr(g, 'request_id'):
        g.request_id = generate_request_id()
    return g.request_id

# Standardized API responses
def api_success(data=None, message=None):
    """Return standardized success response"""
    response = {
        "ok": True,
        "request_id": get_request_id()
    }
    if data is not None:
        response["data"] = data
    if message:
        response["message"] = message
    return jsonify(response)

def api_error(code, message, status_code=400, details=None):
    """Return standardized error response"""
    response = {
        "ok": False,
        "error": {
            "code": code,
            "message": message,
            "request_id": get_request_id()
        }
    }
    if details:
        response["error"]["details"] = details
    
    # Log the error
    logging.error(f"API Error [{get_request_id()}]: {code} - {message}", 
                  extra={"request_id": get_request_id(), "user_id": getattr(current_user, 'id', None)})
    
    return jsonify(response), status_code

# Common error responses
def validation_error(message, details=None):
    return api_error("VALIDATION_ERROR", message, 400, details)

def not_found_error(resource="Resource"):
    return api_error("NOT_FOUND", f"{resource} not found", 404)

def unauthorized_error():
    return api_error("UNAUTHORIZED", "Authentication required", 401)

def forbidden_error(message="Access denied"):
    return api_error("FORBIDDEN", message, 403)

def rate_limit_error():
    return api_error("RATE_LIMIT_EXCEEDED", "Too many requests. Please try again later.", 429)

def server_error(message="Internal server error"):
    return api_error("INTERNAL_ERROR", message, 500)

def openai_error(original_error):
    """Convert OpenAI errors to standardized format"""
    error_msg = str(original_error)
    
    if "rate_limit_exceeded" in error_msg or "429" in error_msg:
        return api_error("RATE_LIMIT_EXCEEDED", 
                        "AI service is temporarily overloaded. Please try again in a moment.", 
                        429)
    elif "token" in error_msg.lower() and ("limit" in error_msg.lower() or "large" in error_msg.lower()):
        return api_error("TOKEN_LIMIT_EXCEEDED", 
                        "Document is too large for AI processing. Please try with a smaller document.", 
                        400)
    elif "unauthorized" in error_msg.lower() or "401" in error_msg:
        return api_error("AI_SERVICE_ERROR", 
                        "AI service authentication failed. Please contact support.", 
                        503)
    else:
        return api_error("AI_SERVICE_ERROR", 
                        "AI service is temporarily unavailable. Please try again later.", 
                        503)

# Request validation decorator
def validate_document_access(f):
    """Decorator to validate document ownership"""
    @wraps(f)
    def decorated_function(document_id, *args, **kwargs):
        from models import Document
        
        document = Document.query.get(document_id)
        if not document:
            return not_found_error("Document")
        
        if document.user_id != current_user.id:
            return forbidden_error("You don't have access to this document")
        
        g.document = document
        return f(document_id, *args, **kwargs)
    
    return decorated_function

# JSON-only endpoint decorator
def json_required(f):
    """Ensure endpoint only accepts JSON content type"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if request.content_type != 'application/json':
            return validation_error("Content-Type must be application/json")
        return f(*args, **kwargs)
    return decorated_function

# Request logging middleware
def log_request():
    """Log API request with request ID"""
    request_id = get_request_id()
    user_id = getattr(current_user, 'id', 'anonymous')
    logging.info(f"API Request [{request_id}]: {request.method} {request.path}", 
                 extra={"request_id": request_id, "user_id": user_id, "endpoint": request.endpoint})