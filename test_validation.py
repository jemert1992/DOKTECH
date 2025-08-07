#!/usr/bin/env python3
"""
DOKTECH Final Testing Validation Script
Tests all critical functionality to ensure production readiness
"""

import os
import sys
import json
import time
import logging
from datetime import datetime

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Test results collector
test_results = {
    'passed': [],
    'failed': [],
    'warnings': []
}

def check_result(test_name, condition, error_msg=""):
    """Helper to check test results."""
    if condition:
        test_results['passed'].append(test_name)
        logger.info(f"✅ PASS: {test_name}")
        return True
    else:
        test_results['failed'].append(f"{test_name}: {error_msg}")
        logger.error(f"❌ FAIL: {test_name}: {error_msg}")
        return False

def test_imports():
    """Test 1: Verify all required modules can be imported."""
    logger.info("\n=== Testing Module Imports ===")
    
    modules_to_test = [
        'flask', 'flask_sqlalchemy', 'flask_login', 'flask_wtf',
        'flask_limiter', 'PyPDF2', 'PIL', 'openai', 'reportlab',
        'pdf2image', 'numpy', 'werkzeug', 'sqlalchemy'
    ]
    
    for module in modules_to_test:
        try:
            __import__(module)
            check_result(f"Import {module}", True)
        except ImportError as e:
            check_result(f"Import {module}", False, str(e))

def test_environment_variables():
    """Test 2: Check critical environment variables."""
    logger.info("\n=== Testing Environment Variables ===")
    
    required_vars = [
        'DATABASE_URL', 'SESSION_SECRET', 
        'OPENAI_API_KEY', 'GOOGLE_CLOUD_API_KEY'
    ]
    
    for var in required_vars:
        value = os.environ.get(var)
        check_result(
            f"Environment variable {var}",
            value is not None and value != "",
            "Not set or empty"
        )

def test_database_connection():
    """Test 3: Verify database connectivity."""
    logger.info("\n=== Testing Database Connection ===")
    
    try:
        from app import db, app
        with app.app_context():
            # Try a simple query
            result = db.session.execute(db.text("SELECT 1")).scalar()
            check_result("Database connection", result == 1)
            
            # Check tables exist
            from models import Document, User, LenderRequirement
            
            tables = ['users', 'documents', 'lender_requirements', 
                     'extraction_packages', 'document_sections']
            
            for table in tables:
                try:
                    count = db.session.execute(
                        db.text(f"SELECT COUNT(*) FROM {table}")
                    ).scalar()
                    check_result(f"Table {table} exists", True)
                except Exception as e:
                    check_result(f"Table {table} exists", False, str(e))
                    
    except Exception as e:
        check_result("Database connection", False, str(e))

def test_file_operations():
    """Test 4: Verify file upload and storage directories."""
    logger.info("\n=== Testing File Operations ===")
    
    directories = ['uploads', 'static', 'templates']
    
    for directory in directories:
        exists = os.path.exists(directory)
        check_result(f"Directory {directory} exists", exists)
        
        if exists:
            writable = os.access(directory, os.W_OK)
            check_result(f"Directory {directory} is writable", writable)

def test_security_features():
    """Test 5: Verify security features are enabled."""
    logger.info("\n=== Testing Security Features ===")
    
    try:
        from app import app, csrf, limiter
        
        # Check CSRF protection
        check_result("CSRF protection enabled", csrf is not None)
        
        # Check rate limiting
        check_result("Rate limiting enabled", limiter is not None)
        
        # Check secret key
        check_result(
            "Secret key configured",
            app.secret_key is not None and app.secret_key != "dev-secret-key"
        )
        
        # Check file upload size limit
        max_size = app.config.get('MAX_CONTENT_LENGTH', 0)
        check_result(
            "File upload size limit set",
            max_size > 0,
            f"Current limit: {max_size} bytes"
        )
        
    except Exception as e:
        check_result("Security features", False, str(e))

def test_ocr_services():
    """Test 6: Verify OCR services are available."""
    logger.info("\n=== Testing OCR Services ===")
    
    try:
        # Test Tesseract
        from ocr_service import TESSERACT_PATH
        check_result(
            "Tesseract OCR available",
            os.path.exists(TESSERACT_PATH),
            f"Path: {TESSERACT_PATH}"
        )
        
        # Test Google Vision API
        api_key = os.environ.get('GOOGLE_CLOUD_API_KEY')
        check_result(
            "Google Vision API configured",
            api_key is not None and len(api_key) > 0
        )
        
    except Exception as e:
        check_result("OCR services", False, str(e))

def test_ai_services():
    """Test 7: Verify AI services configuration."""
    logger.info("\n=== Testing AI Services ===")
    
    try:
        api_key = os.environ.get('OPENAI_API_KEY')
        check_result(
            "OpenAI API configured",
            api_key is not None and len(api_key) > 0
        )
        
        # Check if we can import the AI service
        from ai_service import analyze_document_structure
        check_result("AI service module loads", True)
        
    except Exception as e:
        check_result("AI services", False, str(e))

def test_pdf_processing():
    """Test 8: Verify PDF processing capabilities."""
    logger.info("\n=== Testing PDF Processing ===")
    
    try:
        from PyPDF2 import PdfReader
        from reportlab.pdfgen import canvas
        from pdf2image import convert_from_path
        
        check_result("PDF libraries available", True)
        
    except Exception as e:
        check_result("PDF processing", False, str(e))

def test_routes_and_endpoints():
    """Test 9: Verify critical routes are accessible."""
    logger.info("\n=== Testing Routes and Endpoints ===")
    
    try:
        from app import app
        
        critical_routes = [
            '/', '/dashboard', '/auth/login', '/auth/register',
            '/documents', '/completed-packages'
        ]
        
        with app.test_client() as client:
            for route in critical_routes:
                try:
                    response = client.get(route)
                    # We expect either 200 (OK) or 302 (redirect to login)
                    success = response.status_code in [200, 302]
                    check_result(
                        f"Route {route}",
                        success,
                        f"Status: {response.status_code}"
                    )
                except Exception as e:
                    check_result(f"Route {route}", False, str(e))
                    
    except Exception as e:
        check_result("Routes testing", False, str(e))

def test_form_validation():
    """Test 10: Verify CSRF tokens in forms."""
    logger.info("\n=== Testing Form Validation ===")
    
    try:
        from app import app
        
        with app.test_client() as client:
            # Test login page has CSRF token
            response = client.get('/auth/login')
            if response.status_code == 200:
                has_csrf = b'csrf_token' in response.data
                check_result(
                    "CSRF token in login form",
                    has_csrf,
                    "Token not found in form"
                )
                
    except Exception as e:
        check_result("Form validation", False, str(e))

def generate_report():
    """Generate final test report."""
    logger.info("\n" + "="*60)
    logger.info("DOKTECH VALIDATION REPORT")
    logger.info("="*60)
    logger.info(f"Test Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("-"*60)
    
    total_tests = len(test_results['passed']) + len(test_results['failed'])
    pass_rate = (len(test_results['passed']) / total_tests * 100) if total_tests > 0 else 0
    
    logger.info(f"Tests Passed: {len(test_results['passed'])}/{total_tests}")
    logger.info(f"Pass Rate: {pass_rate:.1f}%")
    logger.info("-"*60)
    
    if test_results['failed']:
        logger.info("\n❌ FAILED TESTS:")
        for failure in test_results['failed']:
            logger.error(f"  - {failure}")
    
    if test_results['warnings']:
        logger.info("\n⚠️  WARNINGS:")
        for warning in test_results['warnings']:
            logger.warning(f"  - {warning}")
    
    if pass_rate >= 90:
        logger.info("\n✅ PLATFORM IS PRODUCTION READY!")
    elif pass_rate >= 70:
        logger.info("\n⚠️  PLATFORM NEEDS MINOR FIXES")
    else:
        logger.error("\n❌ PLATFORM NOT READY FOR PRODUCTION")
    
    logger.info("="*60)
    
    # Write report to file
    with open('validation_report.txt', 'w') as f:
        f.write(f"DOKTECH Validation Report\n")
        f.write(f"Date: {datetime.now()}\n")
        f.write(f"Pass Rate: {pass_rate:.1f}%\n\n")
        f.write(f"Passed Tests ({len(test_results['passed'])}):\n")
        for test in test_results['passed']:
            f.write(f"  ✅ {test}\n")
        f.write(f"\nFailed Tests ({len(test_results['failed'])}):\n")
        for test in test_results['failed']:
            f.write(f"  ❌ {test}\n")

def main():
    """Run all validation tests."""
    logger.info("Starting DOKTECH Platform Validation...")
    
    # Run all tests
    test_imports()
    test_environment_variables()
    test_database_connection()
    test_file_operations()
    test_security_features()
    test_ocr_services()
    test_ai_services()
    test_pdf_processing()
    test_routes_and_endpoints()
    test_form_validation()
    
    # Generate report
    generate_report()

if __name__ == "__main__":
    main()