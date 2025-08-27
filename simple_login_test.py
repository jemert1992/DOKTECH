#!/usr/bin/env python3
"""
EMERGENCY LOGIN FIX FOR INVESTOR DEMO
Creates a minimal Flask app to test login functionality
"""

from flask import Flask, render_template, request, session, redirect
import os

app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET", "emergency-key-12345")

@app.route('/test-login', methods=['GET', 'POST'])
def test_login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '').strip()
        
        print(f"[TEST] Login attempt: {email} / {password}")
        
        if email == 'admin@emert.ai' and password == 'admin123':
            session['authenticated'] = True
            session['user_email'] = email
            print(f"[TEST] Session set: {dict(session)}")
            return f"<h1>LOGIN SUCCESS!</h1><p>Session: {dict(session)}</p><a href='/test-dashboard'>Go to Dashboard</a>"
        else:
            return f"<h1>LOGIN FAILED</h1><p>Email: {email}, Password: {password}</p>"
    
    return '''
    <form method="post">
        <input type="email" name="email" placeholder="Email" value="admin@emert.ai"><br>
        <input type="password" name="password" placeholder="Password" value="admin123"><br>
        <input type="submit" value="Login">
    </form>
    '''

@app.route('/test-dashboard')
def test_dashboard():
    if not session.get('authenticated'):
        return f"<h1>NOT AUTHENTICATED</h1><p>Session: {dict(session)}</p><a href='/test-login'>Login</a>"
    
    return f"<h1>DASHBOARD SUCCESS!</h1><p>User: {session.get('user_email')}</p><p>Session: {dict(session)}</p>"

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5001, debug=True)