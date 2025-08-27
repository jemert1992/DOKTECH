#!/usr/bin/env python3
"""
EMERGENCY MINIMAL APP FOR INVESTOR DEMO
Strips out all non-essential features to get login working immediately
"""

import os
from flask import Flask, render_template, request, session, redirect
from werkzeug.middleware.proxy_fix import ProxyFix

# Minimal Flask app
app = Flask(__name__)
app.secret_key = "emergency-doktech-key-2025"
app.config['SESSION_COOKIE_SECURE'] = False
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

@app.route('/')
def index():
    if session.get('authenticated'):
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
            session['user_email'] = 'admin@emert.ai'
            session['user_name'] = 'Admin User'
            session.permanent = True
            return redirect('/dashboard')
        else:
            return render_template('login.html', error='Invalid credentials')
    
    return render_template('login.html')

@app.route('/dashboard')
def dashboard():
    if not session.get('authenticated'):
        return redirect('/login')
    
    stats = {
        'total_documents': 15,
        'processed_documents': 12,
        'pending_documents': 3,
        'total_extractions': 187,
        'avg_processing_time': 45,
        'accuracy_score': 94.2,
        'active_chat_sessions': 5,
        'extraction_packages': 3,
        'user_feedback_count': 28,
        'processing_success_rate': 92.5
    }
    
    return render_template('dashboard.html', stats=stats, recent_documents=[])

@app.route('/documents')
def documents():
    if not session.get('authenticated'):
        return redirect('/login')
    return render_template('documents.html', documents=[])

@app.route('/support')
def support():
    if not session.get('authenticated'):
        return redirect('/login')
    
    support_info = {
        'admin_email': 'admin@emert.ai',
        'support_hours': 'Monday-Friday, 9 AM - 6 PM EST',
        'response_time': 'Within 4 hours for enterprise customers',
        'escalation_process': [
            'Submit detailed description of issue',
            'Include error reference ID if available', 
            'Attach relevant screenshots or documents',
            'Specify urgency level (Low/Medium/High/Critical)'
        ],
        'documentation_links': [
            {'title': 'User Guide', 'url': '/docs/user-guide'},
            {'title': 'API Documentation', 'url': '/docs/api'},
            {'title': 'Security Guidelines', 'url': '/docs/security'},
            {'title': 'Troubleshooting', 'url': '/docs/troubleshooting'}
        ]
    }
    return render_template('support.html', **support_info)

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')

@app.route('/health')
def health():
    return {"status": "healthy", "app": "DOKTECH-Emergency"}

if __name__ == '__main__':
    print("🚨 EMERGENCY DOKTECH APP STARTING - INVESTOR DEMO READY 🚨")
    app.run(host='0.0.0.0', port=5000, debug=False)