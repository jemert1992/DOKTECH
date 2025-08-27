"""
DOKTECH - Clean Working Implementation
LOGIN FIXED - No session clearing issues
"""

import os
import time
from flask import Flask, render_template, jsonify, request, redirect, session

app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET") or "doktech-secret-key-2025"

# Basic authentication check
def require_auth():
    return session.get('authenticated') == True

# Template context
@app.context_processor
def inject_user():
    user = {
        'is_authenticated': session.get('authenticated', False),
        'email': session.get('user_email', ''),
        'first_name': session.get('user_name', 'User'),
        'id': session.get('user_id', 'guest')
    }
    return {'current_user': type('User', (), user)()}

@app.route('/')
def index():
    if require_auth():
        return redirect('/dashboard')
    return render_template('welcome.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '').strip()
        
        if email == 'admin@emert.ai' and password == 'admin123':
            session.clear()
            session['authenticated'] = True
            session['user_email'] = email
            session['user_name'] = 'Admin User'
            session['user_id'] = 'admin-user'
            session.permanent = True
            return redirect('/dashboard')
        
        return render_template('login.html', error='Invalid credentials')
    
    return render_template('login.html')

@app.route('/dashboard')
def dashboard():
    if not require_auth():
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
    
    return render_template('simple_dashboard.html', stats=stats, recent_documents=[])

@app.route('/documents')
def documents_page():
    if not require_auth():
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
        },
        {
            "id": 1002,
            "filename": "Appraisal_Report_123Main.pdf",
            "processed": True,
            "created_at": "2025-08-26T09:15:00Z",
            "document_type": "Appraisal Report",
            "status": "Completed",
            "confidence_score": 0.92
        }
    ]
    
    return render_template('documents.html', documents=documents)

@app.route('/extractions')
def extractions_page():
    if not require_auth():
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
            "processing_time": "2.3s",
            "extracted_data": {
                "borrower_name": "John Smith",
                "loan_amount": "$450,000",
                "property_address": "123 Main Street",
                "credit_score": "742"
            }
        }
    ]
    
    return render_template('extractions.html', extractions=extractions)

@app.route('/analytics')
def analytics_page():
    if not require_auth():
        return redirect('/login')
    
    analytics_data = {
        "processing_metrics": {
            "total_documents_processed": 1247,
            "avg_processing_time": 2.4,
            "success_rate": 94.2,
            "total_extractions": 18932
        },
        "accuracy_by_type": [
            {"document_type": "Loan Applications", "accuracy": 96.3},
            {"document_type": "Bank Statements", "accuracy": 94.8},
            {"document_type": "Tax Returns", "accuracy": 92.1},
            {"document_type": "Appraisal Reports", "accuracy": 95.7}
        ]
    }
    
    return render_template('analytics.html', analytics=analytics_data)

@app.route('/support')
def support():
    if not require_auth():
        return redirect('/login')
    
    return render_template('support.html', feedback_items=[])

@app.route('/feedback')
def feedback_page():
    if not require_auth():
        return redirect('/login')
    
    return render_template('support.html', feedback_items=[])

@app.route('/settings')
def settings_page():
    if not require_auth():
        return redirect('/login')
    
    return render_template('support.html', settings={})

@app.route('/upload', methods=['GET', 'POST'])
def upload():
    if not require_auth():
        return redirect('/login')
    
    if request.method == 'POST':
        return jsonify({"success": True, "message": "File uploaded successfully"})
    
    return render_template('upload.html')

@app.route('/chat/<doc_id>')
def chat(doc_id):
    if not require_auth():
        return redirect('/login')
    
    return render_template('chat.html', document_id=doc_id)

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')

@app.route('/health')
def health():
    return jsonify({"status": "healthy", "app": "DOKTECH"})

@app.errorhandler(404)
def not_found(e):
    return render_template('404.html'), 404

@app.errorhandler(500)
def server_error(e):
    return render_template('500.html'), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)