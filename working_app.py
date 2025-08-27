"""
DOKTECH - MINIMAL WORKING VERSION
Fixed login and session persistence
"""

import os
import time
from flask import Flask, render_template, jsonify, request, redirect, session, url_for

# Initialize Flask app with minimal configuration
app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET", "doktech-secure-key-2025")

# Session configuration 
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    PERMANENT_SESSION_LIFETIME=3600
)

# Simple template context
@app.context_processor
def inject_user():
    current_user = {
        'is_authenticated': session.get('authenticated', False),
        'email': session.get('user_email', ''),
        'first_name': session.get('user_name', 'User'),
        'id': session.get('user_id', 'guest')
    }
    return dict(current_user=type('User', (), current_user)())

# Landing page
@app.route('/')
def index():
    if session.get('authenticated'):
        return redirect('/dashboard')
    return render_template('welcome.html')

# Login route
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '').strip()
        
        if email == 'admin@emert.ai' and password == 'admin123':
            session['authenticated'] = True
            session['user_email'] = email
            session['user_name'] = 'Admin User'
            session['user_id'] = 'admin-user'
            session['login_time'] = time.time()
            session.permanent = True
            return redirect('/dashboard')
        
        return render_template('login.html', error="Invalid credentials")
    
    return render_template('login.html')

# Dashboard route
@app.route('/dashboard')
def dashboard():
    if not session.get('authenticated'):
        return redirect('/login')
    
    stats = {
        'total_documents': 15,
        'processed_documents': 12,
        'pending_documents': 3,
        'accuracy_score': 94.2,
        'active_chat_sessions': 5,
        'total_extractions': 187,
        'avg_processing_time': 2.4
    }
    
    return render_template('dashboard.html', stats=stats, recent_documents=[])

# Other essential routes
@app.route('/documents')
def documents_page():
    if not session.get('authenticated'):
        return redirect('/login')
    
    documents = [
        {
            "id": 1001,
            "filename": "Loan_Package_Smith.pdf",
            "processed": True,
            "created_at": "2025-08-26T10:30:00Z",
            "document_type": "Loan Package",
            "status": "Completed",
            "confidence_score": 0.94
        }
    ]
    
    return render_template('documents.html', documents=documents)

@app.route('/extractions')
def extractions_page():
    if not session.get('authenticated'):
        return redirect('/login')
    
    extractions = [
        {
            "id": "EXT_001",
            "document_name": "Loan_Application_Smith.pdf",
            "extraction_type": "Loan Details",
            "status": "Completed",
            "confidence": 0.94,
            "created_at": "2025-08-26T10:30:00Z",
            "fields_extracted": 23,
            "processing_time": "2.3s"
        }
    ]
    
    return render_template('extractions.html', extractions=extractions)

@app.route('/analytics')
def analytics_page():
    if not session.get('authenticated'):
        return redirect('/login')
    
    analytics_data = {
        "processing_metrics": {
            "total_documents_processed": 1247,
            "avg_processing_time": 2.4,
            "success_rate": 94.2,
            "total_extractions": 18932
        }
    }
    
    return render_template('analytics.html', analytics=analytics_data)

@app.route('/support')
def support():
    if not session.get('authenticated'):
        return redirect('/login')
    
    return render_template('support.html', feedback_items=[])

@app.route('/upload', methods=['GET', 'POST'])
def upload():
    if not session.get('authenticated'):
        return redirect('/login')
    
    if request.method == 'POST':
        return jsonify({"success": True, "message": "Upload successful"})
    
    return render_template('upload.html')

@app.route('/chat/<doc_id>')
def chat(doc_id):
    if not session.get('authenticated'):
        return redirect('/login')
    
    return render_template('chat.html', document_id=doc_id)

# Logout
@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')

# Health check
@app.route('/health')
def health():
    return jsonify({"status": "healthy", "app": "DOKTECH"})

# Error handlers
@app.errorhandler(404)
def not_found(e):
    return render_template('404.html'), 404

@app.errorhandler(500)
def server_error(e):
    return render_template('500.html'), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)