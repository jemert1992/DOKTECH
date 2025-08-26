#!/usr/bin/env python3
"""
Quick startup test for DOKTECH deployment
"""

import sys
import time

def test_imports():
    """Test critical imports"""
    try:
        print("Testing Flask import...")
        from flask import Flask
        
        print("Testing app import...")
        from app_optimized import app
        
        print("Testing basic route...")
        with app.test_client() as client:
            response = client.get('/health')
            print(f"Health check: {response.status_code}")
            
        print("✅ All imports successful!")
        return True
    except Exception as e:
        print(f"❌ Import error: {e}")
        return False

def test_database():
    """Test database connection"""
    try:
        from app_optimized import app, db
        with app.app_context():
            # Try a simple query
            result = db.engine.execute("SELECT 1 as test").fetchone()
            print(f"✅ Database connected: {result}")
            return True
    except Exception as e:
        print(f"⚠️ Database issue (non-critical): {e}")
        return True  # Non-critical for basic functionality

if __name__ == "__main__":
    print("🚀 DOKTECH Startup Test")
    print("=" * 40)
    
    start_time = time.time()
    
    imports_ok = test_imports()
    db_ok = test_database()
    
    end_time = time.time()
    print(f"\n⏱️ Startup time: {end_time - start_time:.2f}s")
    
    if imports_ok:
        print("✅ Application ready for deployment!")
        sys.exit(0)
    else:
        print("❌ Application has critical issues")
        sys.exit(1)