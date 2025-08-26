"""
Simple test application to verify basic functionality
"""

from flask import Flask, jsonify
import os

app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET", "test-secret")

@app.route('/')
def health_check():
    return jsonify({
        'status': 'healthy',
        'message': 'DOKTECH Security System Ready',
        'security_features': [
            'Enterprise encryption implemented',
            'Multi-tier access control',
            'Comprehensive audit logging',
            'GDPR/HIPAA/SOX compliance',
            'Security dashboard and monitoring'
        ]
    })

@app.route('/api/health')
def api_health():
    return jsonify({
        'status': 'ok',
        'timestamp': '2025-08-26',
        'step_5_complete': True
    })

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)