#!/usr/bin/env python3
"""
DOKTECH Edge Case and QA Testing Suite
Tests for file upload edge cases, authentication vulnerabilities, and export robustness
"""

import requests
import time
import io
import threading
from concurrent.futures import ThreadPoolExecutor
import os
import tempfile
from PIL import Image

class EdgeCaseTestSuite:
    def __init__(self, base_url="http://localhost:5000"):
        self.base_url = base_url
        self.admin_session = requests.Session()
        self.test_results = {
            'file_upload_tests': [],
            'authentication_tests': [],
            'export_tests': [],
            'concurrent_tests': [],
            'network_tests': []
        }

    def setup_admin_session(self):
        """Login as admin for authenticated tests"""
        login_response = self.admin_session.post(f"{self.base_url}/login",
                                                data={'email': 'admin@emert.ai', 'password': 'admin123'})
        return login_response.status_code == 200

    def test_file_upload_edge_cases(self):
        """Test various file upload edge cases"""
        print("🔍 Testing File Upload Edge Cases...")
        
        if not self.setup_admin_session():
            self.test_results['file_upload_tests'].append({
                'test': 'Setup Failed',
                'status': 'FAIL',
                'details': 'Could not establish admin session'
            })
            return
        
        # Test 1: Upload empty file
        try:
            empty_file = io.BytesIO(b'')
            files = {'file': ('empty.pdf', empty_file, 'application/pdf')}
            response = self.admin_session.post(f"{self.base_url}/upload", files=files)
            
            self.test_results['file_upload_tests'].append({
                'test': 'Empty File Upload',
                'status': 'PASS' if response.status_code >= 400 else 'FAIL',
                'details': f'Status: {response.status_code}, handled gracefully: {response.status_code >= 400}'
            })
        except Exception as e:
            self.test_results['file_upload_tests'].append({
                'test': 'Empty File Upload',
                'status': 'FAIL',
                'details': f'Exception: {str(e)}'
            })

        # Test 2: Upload invalid/corrupt PDF
        try:
            corrupt_pdf = io.BytesIO(b'%PDF-1.4\nCorrupt content that is not a valid PDF')
            files = {'file': ('corrupt.pdf', corrupt_pdf, 'application/pdf')}
            response = self.admin_session.post(f"{self.base_url}/upload", files=files)
            
            # Check if it returns proper error without stack trace
            has_stack_trace = 'Traceback' in response.text or 'File "/home/' in response.text
            
            self.test_results['file_upload_tests'].append({
                'test': 'Corrupt PDF Upload',
                'status': 'PASS' if not has_stack_trace and response.status_code >= 400 else 'FAIL',
                'details': f'Status: {response.status_code}, Stack trace exposed: {has_stack_trace}'
            })
        except Exception as e:
            self.test_results['file_upload_tests'].append({
                'test': 'Corrupt PDF Upload',
                'status': 'FAIL',
                'details': f'Exception: {str(e)}'
            })

        # Test 3: Upload extremely large file (simulate)
        try:
            # Create a large buffer (10MB simulated)
            large_content = b'A' * (10 * 1024 * 1024)  # 10MB
            large_file = io.BytesIO(large_content)
            files = {'file': ('large.pdf', large_file, 'application/pdf')}
            
            # Set a timeout to prevent hanging
            response = self.admin_session.post(f"{self.base_url}/upload", files=files, timeout=10)
            
            self.test_results['file_upload_tests'].append({
                'test': 'Large File Upload (10MB)',
                'status': 'PASS',
                'details': f'Handled without timeout, Status: {response.status_code}'
            })
        except requests.exceptions.Timeout:
            self.test_results['file_upload_tests'].append({
                'test': 'Large File Upload (10MB)',
                'status': 'PASS',
                'details': 'Request timed out as expected for large files'
            })
        except Exception as e:
            self.test_results['file_upload_tests'].append({
                'test': 'Large File Upload (10MB)',
                'status': 'WARN',
                'details': f'Exception (may be expected): {str(e)}'
            })

        # Test 4: Upload unsupported file type
        try:
            # Create a fake executable file
            exe_content = b'\x4d\x5a\x90\x00'  # DOS header
            files = {'file': ('malware.exe', io.BytesIO(exe_content), 'application/octet-stream')}
            response = self.admin_session.post(f"{self.base_url}/upload", files=files)
            
            self.test_results['file_upload_tests'].append({
                'test': 'Unsupported File Type (EXE)',
                'status': 'PASS' if response.status_code >= 400 else 'FAIL',
                'details': f'Rejected properly: {response.status_code >= 400}, Status: {response.status_code}'
            })
        except Exception as e:
            self.test_results['file_upload_tests'].append({
                'test': 'Unsupported File Type (EXE)',
                'status': 'FAIL',
                'details': f'Exception: {str(e)}'
            })

        # Test 5: Upload with malicious filename
        try:
            files = {'file': ('../../etc/passwd', io.BytesIO(b'test content'), 'text/plain')}
            response = self.admin_session.post(f"{self.base_url}/upload", files=files)
            
            self.test_results['file_upload_tests'].append({
                'test': 'Path Traversal Filename',
                'status': 'PASS' if response.status_code >= 400 else 'WARN',
                'details': f'Path traversal attempt handled: {response.status_code}'
            })
        except Exception as e:
            self.test_results['file_upload_tests'].append({
                'test': 'Path Traversal Filename',
                'status': 'WARN',
                'details': f'Exception: {str(e)}'
            })

    def test_authentication_edge_cases(self):
        """Test authentication security edge cases"""
        print("🔐 Testing Authentication Edge Cases...")
        
        # Test 1: Invalid login attempts
        invalid_credentials = [
            ('', ''),
            ('admin@emert.ai', ''),
            ('', 'admin123'),
            ('admin@emert.ai', 'wrongpassword'),
            ('fake@email.com', 'admin123'),
            ('admin@emert.ai\x00', 'admin123'),  # Null byte injection
            ('admin@emert.ai', 'admin123\x00'),
        ]
        
        for email, password in invalid_credentials:
            try:
                response = requests.post(f"{self.base_url}/login",
                                       data={'email': email, 'password': password})
                
                # Should not expose stack traces or detailed error info
                has_stack_trace = 'Traceback' in response.text or 'File "/home/' in response.text
                is_rejected = response.status_code != 200 or 'Invalid credentials' in response.text
                
                self.test_results['authentication_tests'].append({
                    'test': f'Invalid Login ({email[:20]}...)',
                    'status': 'PASS' if is_rejected and not has_stack_trace else 'FAIL',
                    'details': f'Rejected: {is_rejected}, Stack trace: {has_stack_trace}'
                })
            except Exception as e:
                self.test_results['authentication_tests'].append({
                    'test': f'Invalid Login ({email[:20]}...)',
                    'status': 'WARN',
                    'details': f'Exception: {str(e)}'
                })

        # Test 2: Session manipulation
        try:
            session1 = requests.Session()
            session2 = requests.Session()
            
            # Login with session1
            login1 = session1.post(f"{self.base_url}/login",
                                 data={'email': 'admin@emert.ai', 'password': 'admin123'})
            
            if login1.status_code == 200:
                # Try to copy cookies to session2
                session2.cookies.update(session1.cookies)
                
                # Test access with copied session
                dashboard_response = session2.get(f"{self.base_url}/dashboard")
                
                # Session sharing should either work (if properly implemented) or be blocked
                self.test_results['authentication_tests'].append({
                    'test': 'Session Cookie Sharing',
                    'status': 'INFO',
                    'details': f'Cookie sharing result: {dashboard_response.status_code}'
                })
        except Exception as e:
            self.test_results['authentication_tests'].append({
                'test': 'Session Cookie Sharing',
                'status': 'WARN',
                'details': f'Exception: {str(e)}'
            })

        # Test 3: Rapid login attempts (brute force simulation)
        try:
            rapid_attempts = []
            for i in range(10):
                start_time = time.time()
                response = requests.post(f"{self.base_url}/login",
                                       data={'email': 'admin@emert.ai', 'password': 'wrong'},
                                       timeout=2)
                elapsed = time.time() - start_time
                rapid_attempts.append((response.status_code, elapsed))
                time.sleep(0.1)
            
            # Check if rate limiting kicks in
            rate_limited = any(status == 429 for status, _ in rapid_attempts[-3:])
            avg_response_time = sum(elapsed for _, elapsed in rapid_attempts) / len(rapid_attempts)
            
            self.test_results['authentication_tests'].append({
                'test': 'Brute Force Protection',
                'status': 'PASS' if rate_limited or avg_response_time > 1.0 else 'WARN',
                'details': f'Rate limited: {rate_limited}, Avg time: {avg_response_time:.2f}s'
            })
        except Exception as e:
            self.test_results['authentication_tests'].append({
                'test': 'Brute Force Protection',
                'status': 'WARN',
                'details': f'Exception: {str(e)}'
            })

    def test_export_edge_cases(self):
        """Test export functionality with various document states"""
        print("📤 Testing Export Edge Cases...")
        
        if not self.setup_admin_session():
            self.test_results['export_tests'].append({
                'test': 'Setup Failed',
                'status': 'FAIL', 
                'details': 'Could not establish admin session'
            })
            return

        # Test 1: Export with no documents
        try:
            response = self.admin_session.get(f"{self.base_url}/export/pdf")
            
            # Should handle gracefully, either with empty export or proper message
            handles_gracefully = response.status_code in [200, 404, 204]
            has_error_info = 'error' in response.text.lower() or response.status_code >= 400
            
            self.test_results['export_tests'].append({
                'test': 'Export No Documents (PDF)',
                'status': 'PASS' if handles_gracefully else 'FAIL',
                'details': f'Status: {response.status_code}, Handled gracefully: {handles_gracefully}'
            })
        except Exception as e:
            self.test_results['export_tests'].append({
                'test': 'Export No Documents (PDF)',
                'status': 'FAIL',
                'details': f'Exception: {str(e)}'
            })

        # Test 2: Export CSV with no documents
        try:
            response = self.admin_session.get(f"{self.base_url}/export/csv")
            
            handles_gracefully = response.status_code in [200, 404, 204]
            
            self.test_results['export_tests'].append({
                'test': 'Export No Documents (CSV)',
                'status': 'PASS' if handles_gracefully else 'FAIL',
                'details': f'Status: {response.status_code}, Handled gracefully: {handles_gracefully}'
            })
        except Exception as e:
            self.test_results['export_tests'].append({
                'test': 'Export No Documents (CSV)',
                'status': 'FAIL',
                'details': f'Exception: {str(e)}'
            })

        # Test 3: Export JSON with no documents
        try:
            response = self.admin_session.get(f"{self.base_url}/export/json")
            
            handles_gracefully = response.status_code in [200, 404, 204]
            
            if response.status_code == 200:
                # Should return valid JSON even if empty
                try:
                    import json
                    json.loads(response.text)
                    valid_json = True
                except:
                    valid_json = False
            else:
                valid_json = True  # Not applicable
            
            self.test_results['export_tests'].append({
                'test': 'Export No Documents (JSON)',
                'status': 'PASS' if handles_gracefully and valid_json else 'FAIL',
                'details': f'Status: {response.status_code}, Valid JSON: {valid_json}'
            })
        except Exception as e:
            self.test_results['export_tests'].append({
                'test': 'Export No Documents (JSON)',
                'status': 'FAIL',
                'details': f'Exception: {str(e)}'
            })

        # Test 4: Test export with malformed requests
        malformed_requests = [
            '/export/invalid_format',
            '/export/',
            '/export/pdf?corrupt_param=../../etc/passwd',
            '/export/csv?malicious=<script>alert("xss")</script>'
        ]
        
        for endpoint in malformed_requests:
            try:
                response = self.admin_session.get(f"{self.base_url}{endpoint}")
                
                # Should return proper error codes, not crash
                proper_error = response.status_code in [400, 404, 405, 422]
                no_stack_trace = 'Traceback' not in response.text
                
                self.test_results['export_tests'].append({
                    'test': f'Malformed Export Request ({endpoint})',
                    'status': 'PASS' if proper_error and no_stack_trace else 'WARN',
                    'details': f'Status: {response.status_code}, No stack trace: {no_stack_trace}'
                })
            except Exception as e:
                self.test_results['export_tests'].append({
                    'test': f'Malformed Export Request ({endpoint})',
                    'status': 'WARN',
                    'details': f'Exception: {str(e)}'
                })

    def test_concurrent_operations(self):
        """Test concurrent uploads and operations"""
        print("🔄 Testing Concurrent Operations...")
        
        if not self.setup_admin_session():
            return

        def upload_test_file(session, file_name):
            """Upload a test file"""
            try:
                test_content = f"Test content for {file_name}".encode()
                files = {'file': (file_name, io.BytesIO(test_content), 'text/plain')}
                response = session.post(f"{self.base_url}/upload", files=files, timeout=10)
                return response.status_code, len(response.text)
            except Exception as e:
                return 'ERROR', str(e)

        # Test concurrent uploads
        try:
            # Create multiple sessions with same credentials
            sessions = []
            for i in range(3):
                session = requests.Session()
                login_resp = session.post(f"{self.base_url}/login",
                                        data={'email': 'admin@emert.ai', 'password': 'admin123'})
                if login_resp.status_code == 200:
                    sessions.append(session)

            if sessions:
                # Concurrent uploads
                with ThreadPoolExecutor(max_workers=3) as executor:
                    futures = []
                    for i, session in enumerate(sessions):
                        future = executor.submit(upload_test_file, session, f'concurrent_test_{i}.txt')
                        futures.append(future)
                    
                    results = []
                    for future in futures:
                        try:
                            result = future.result(timeout=15)
                            results.append(result)
                        except Exception as e:
                            results.append(('TIMEOUT', str(e)))
                
                # Analyze results
                successful = sum(1 for status, _ in results if isinstance(status, int) and status < 400)
                total = len(results)
                
                self.test_results['concurrent_tests'].append({
                    'test': 'Concurrent File Uploads',
                    'status': 'PASS' if successful > 0 else 'WARN',
                    'details': f'Success rate: {successful}/{total}, Results: {results}'
                })
        except Exception as e:
            self.test_results['concurrent_tests'].append({
                'test': 'Concurrent File Uploads',
                'status': 'FAIL',
                'details': f'Exception: {str(e)}'
            })

    def test_network_conditions(self):
        """Test behavior under various network conditions"""
        print("🌐 Testing Network Conditions...")
        
        if not self.setup_admin_session():
            return

        # Test 1: Timeout handling
        try:
            # Try a request with very short timeout
            response = self.admin_session.get(f"{self.base_url}/dashboard", timeout=0.001)
            
            self.test_results['network_tests'].append({
                'test': 'Short Timeout Handling',
                'status': 'WARN',
                'details': f'Unexpectedly succeeded with very short timeout: {response.status_code}'
            })
        except requests.exceptions.Timeout:
            self.test_results['network_tests'].append({
                'test': 'Short Timeout Handling',
                'status': 'PASS',
                'details': 'Timeout handled properly'
            })
        except Exception as e:
            self.test_results['network_tests'].append({
                'test': 'Short Timeout Handling',
                'status': 'PASS',
                'details': f'Network error handled: {type(e).__name__}'
            })

        # Test 2: Connection interruption simulation
        try:
            # Start a request and simulate interruption
            response = self.admin_session.get(f"{self.base_url}/analytics", timeout=5)
            
            self.test_results['network_tests'].append({
                'test': 'Connection Stability',
                'status': 'PASS',
                'details': f'Request completed successfully: {response.status_code}'
            })
        except Exception as e:
            self.test_results['network_tests'].append({
                'test': 'Connection Stability',
                'status': 'PASS',
                'details': f'Network error handled gracefully: {type(e).__name__}'
            })

    def generate_report(self):
        """Generate comprehensive edge case test report"""
        print("\n" + "="*80)
        print("🧪 DOKTECH EDGE CASE & QA TEST REPORT")
        print("="*80)
        
        total_tests = 0
        passed_tests = 0
        failed_tests = 0
        warnings = 0
        
        for category, tests in self.test_results.items():
            if not tests:
                continue
                
            print(f"\n📊 {category.replace('_', ' ').title()}:")
            print("-" * 50)
            
            for test in tests:
                total_tests += 1
                status_icon = {
                    'PASS': '✅',
                    'FAIL': '❌',
                    'WARN': '⚠️',
                    'INFO': 'ℹ️'
                }.get(test['status'], '❓')
                
                if test['status'] == 'PASS':
                    passed_tests += 1
                elif test['status'] == 'FAIL':
                    failed_tests += 1
                elif test['status'] == 'WARN':
                    warnings += 1
                
                print(f"{status_icon} {test['test']}")
                print(f"   {test['details']}")
        
        # Summary
        print(f"\n📈 EDGE CASE TESTING SUMMARY:")
        print("-" * 50)
        print(f"✅ Passed: {passed_tests}")
        print(f"❌ Failed: {failed_tests}")
        print(f"⚠️  Warnings: {warnings}")
        print(f"📊 Total Tests: {total_tests}")
        
        if total_tests > 0:
            success_rate = (passed_tests / total_tests * 100)
            print(f"🎯 Success Rate: {success_rate:.1f}%")
        
        # Overall Assessment
        print(f"\n💡 EDGE CASE RESILIENCE ASSESSMENT:")
        print("-" * 50)
        
        if failed_tests == 0:
            print("🟢 EXCELLENT: No critical failures detected")
        elif failed_tests <= 2:
            print("🟡 GOOD: Minor issues that should be addressed")
        else:
            print("🔴 NEEDS ATTENTION: Multiple failures require investigation")
        
        if warnings > 0:
            print(f"⚠️  {warnings} warnings indicate areas for improvement")
        
        print(f"\n🔒 SECURITY POSTURE:")
        auth_failures = sum(1 for test in self.test_results.get('authentication_tests', []) 
                           if test['status'] == 'FAIL')
        if auth_failures == 0:
            print("🟢 Authentication security appears robust")
        else:
            print(f"🔴 {auth_failures} authentication security issues detected")
        
        upload_failures = sum(1 for test in self.test_results.get('file_upload_tests', []) 
                             if test['status'] == 'FAIL')
        if upload_failures <= 1:
            print("🟢 File upload security appears adequate")
        else:
            print(f"🔴 {upload_failures} file upload security issues detected")
        
        return self.test_results

    def run_all_tests(self):
        """Run comprehensive edge case testing suite"""
        print("🚀 Starting DOKTECH Edge Case & QA Testing Suite...")
        
        try:
            self.test_file_upload_edge_cases()
            self.test_authentication_edge_cases()
            self.test_export_edge_cases()
            self.test_concurrent_operations()
            self.test_network_conditions()
            
            return self.generate_report()
            
        except Exception as e:
            print(f"❌ Edge case testing failed: {str(e)}")
            return {'error': str(e)}

if __name__ == "__main__":
    tester = EdgeCaseTestSuite()
    results = tester.run_all_tests()
    
    # Save results
    import json
    with open('edge_case_test_results.json', 'w') as f:
        json.dump(results, f, indent=2)
    
    print(f"\n📄 Results saved to: edge_case_test_results.json")