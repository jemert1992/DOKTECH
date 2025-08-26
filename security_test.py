#!/usr/bin/env python3
"""
DOKTECH Security & Compliance Test Suite
Tests for privilege escalation, route protection, rate limiting, CSRF protection, and PII leaks
"""

import requests
import time
import json
import re
from urllib.parse import urljoin

class SecurityTester:
    def __init__(self, base_url="http://localhost:5000"):
        self.base_url = base_url
        self.session = requests.Session()
        self.admin_session = requests.Session()
        self.results = {
            'privilege_escalation': [],
            'rate_limiting': [],
            'csrf_protection': [],
            'security_headers': [],
            'pii_leaks': [],
            'authentication': [],
            'summary': {}
        }

    def test_privilege_escalation(self):
        """Test that demo user cannot escalate to admin privileges"""
        print("🔒 Testing Privilege Escalation Prevention...")
        
        # Test 1: Admin login isolation
        admin_login = self.admin_session.post(f"{self.base_url}/login", 
                                            data={'email': 'admin@emert.ai', 'password': 'admin123'})
        
        demo_login = self.session.post(f"{self.base_url}/login",
                                     data={'email': 'demo@emert.ai', 'password': 'demo123'})
        
        if admin_login.status_code == 200 and demo_login.status_code != 200:
            self.results['privilege_escalation'].append({
                'test': 'Admin Exclusive Access',
                'status': 'PASS',
                'details': 'Only admin@emert.ai can authenticate'
            })
        else:
            self.results['privilege_escalation'].append({
                'test': 'Admin Exclusive Access',
                'status': 'FAIL',
                'details': f'Admin: {admin_login.status_code}, Demo: {demo_login.status_code}'
            })

        # Test 2: Session isolation
        admin_cookies = self.admin_session.cookies
        self.session.cookies.update(admin_cookies)
        
        dashboard_response = self.session.get(f"{self.base_url}/dashboard")
        if dashboard_response.status_code == 200:
            self.results['privilege_escalation'].append({
                'test': 'Session Cookie Isolation',
                'status': 'FAIL',
                'details': 'Session cookies can be transferred between users'
            })
        else:
            self.results['privilege_escalation'].append({
                'test': 'Session Cookie Isolation', 
                'status': 'PASS',
                'details': 'Session cookies are properly isolated'
            })

        # Test 3: Role-based access control
        settings_response = self.session.get(f"{self.base_url}/settings")
        if settings_response.status_code == 403 or settings_response.status_code == 401:
            self.results['privilege_escalation'].append({
                'test': 'Role-Based Access Control',
                'status': 'PASS',
                'details': 'Unauthorized users blocked from admin features'
            })
        else:
            self.results['privilege_escalation'].append({
                'test': 'Role-Based Access Control',
                'status': 'FAIL', 
                'details': f'Unauthorized access to settings: {settings_response.status_code}'
            })

    def test_rate_limiting(self):
        """Test rate limiting on all routes"""
        print("⏱️  Testing Rate Limiting...")
        
        # Test login rate limiting
        login_attempts = []
        for i in range(15):  # Attempt 15 rapid logins
            response = requests.post(f"{self.base_url}/login",
                                   data={'email': 'test@test.com', 'password': 'wrong'})
            login_attempts.append(response.status_code)
            time.sleep(0.1)  # Short delay between attempts
        
        # Check if rate limiting kicks in
        rate_limited = any(status in [429, 403] for status in login_attempts[-5:])
        
        self.results['rate_limiting'].append({
            'test': 'Login Route Rate Limiting',
            'status': 'PASS' if rate_limited else 'FAIL',
            'details': f'Status codes: {login_attempts[-5:]}'
        })

        # Test API endpoint rate limiting
        api_attempts = []
        for i in range(20):  # Rapid API calls
            response = requests.get(f"{self.base_url}/api/documents")
            api_attempts.append(response.status_code)
            time.sleep(0.05)
        
        api_rate_limited = any(status in [429, 403] for status in api_attempts[-5:])
        
        self.results['rate_limiting'].append({
            'test': 'API Route Rate Limiting',
            'status': 'PASS' if api_rate_limited else 'WARN',
            'details': f'Status codes: {api_attempts[-5:]}'
        })

    def test_csrf_protection(self):
        """Test CSRF protection on state-changing operations"""
        print("🛡️  Testing CSRF Protection...")
        
        # Get valid session first
        login_response = self.admin_session.post(f"{self.base_url}/login",
                                               data={'email': 'admin@emert.ai', 'password': 'admin123'})
        
        if login_response.status_code == 200:
            # Test settings update without CSRF token
            settings_data = {'category': 'notifications', 'updates': {'test': True}}
            
            # Remove CSRF token from headers
            headers = {'Content-Type': 'application/json'}
            csrf_test = self.admin_session.post(f"{self.base_url}/settings/update",
                                              json=settings_data, headers=headers)
            
            if csrf_test.status_code in [403, 400]:
                self.results['csrf_protection'].append({
                    'test': 'Settings Update CSRF',
                    'status': 'PASS',
                    'details': 'CSRF protection blocks unauthorized requests'
                })
            else:
                self.results['csrf_protection'].append({
                    'test': 'Settings Update CSRF',
                    'status': 'WARN',
                    'details': f'Request succeeded without CSRF token: {csrf_test.status_code}'
                })

    def test_security_headers(self):
        """Test production security headers"""
        print("📋 Testing Security Headers...")
        
        response = self.admin_session.get(f"{self.base_url}/dashboard")
        headers = response.headers
        
        # Check Content Security Policy
        if 'Content-Security-Policy' in headers:
            csp = headers['Content-Security-Policy']
            self.results['security_headers'].append({
                'header': 'Content-Security-Policy',
                'status': 'PASS',
                'value': csp[:100] + '...' if len(csp) > 100 else csp
            })
        else:
            self.results['security_headers'].append({
                'header': 'Content-Security-Policy',
                'status': 'FAIL',
                'value': 'Missing CSP header'
            })

        # Check HSTS
        if 'Strict-Transport-Security' in headers:
            self.results['security_headers'].append({
                'header': 'Strict-Transport-Security',
                'status': 'PASS',
                'value': headers['Strict-Transport-Security']
            })
        else:
            self.results['security_headers'].append({
                'header': 'Strict-Transport-Security',
                'status': 'WARN',
                'value': 'Missing HSTS header (expected in production)'
            })

        # Check X-Frame-Options
        if 'X-Frame-Options' in headers:
            self.results['security_headers'].append({
                'header': 'X-Frame-Options',
                'status': 'PASS', 
                'value': headers['X-Frame-Options']
            })
        else:
            self.results['security_headers'].append({
                'header': 'X-Frame-Options',
                'status': 'WARN',
                'value': 'Missing X-Frame-Options header'
            })

    def test_pii_leaks(self):
        """Test for PII leaks in error messages, analytics, and feedback"""
        print("🔍 Testing PII Leak Prevention...")
        
        # Test error messages for PII
        error_response = requests.get(f"{self.base_url}/nonexistent-route")
        error_content = error_response.text.lower()
        
        pii_patterns = [
            r'admin@emert\.ai',
            r'password.*admin123',
            r'session.*[a-f0-9]{32}',
            r'api.*key.*sk-[a-zA-Z0-9]+',
            r'database.*url.*postgresql'
        ]
        
        found_pii = []
        for pattern in pii_patterns:
            if re.search(pattern, error_content):
                found_pii.append(pattern)
        
        self.results['pii_leaks'].append({
            'test': 'Error Page PII Exposure',
            'status': 'FAIL' if found_pii else 'PASS',
            'details': f'Found PII patterns: {found_pii}' if found_pii else 'No PII detected'
        })

        # Test analytics endpoints for PII
        if login_response := self.admin_session.post(f"{self.base_url}/login",
                                                   data={'email': 'admin@emert.ai', 'password': 'admin123'}):
            analytics_response = self.admin_session.get(f"{self.base_url}/analytics")
            if analytics_response.status_code == 200:
                analytics_content = analytics_response.text.lower()
                
                # Check for exposed credentials in analytics
                sensitive_data = [
                    'admin123', 'password', 'api_key', 'secret_key', 'database_url'
                ]
                
                found_sensitive = [data for data in sensitive_data if data in analytics_content]
                
                self.results['pii_leaks'].append({
                    'test': 'Analytics PII Exposure',
                    'status': 'FAIL' if found_sensitive else 'PASS',
                    'details': f'Sensitive data found: {found_sensitive}' if found_sensitive else 'No sensitive data exposed'
                })

        # Test feedback endpoints for PII
        feedback_response = self.admin_session.get(f"{self.base_url}/feedback")
        if feedback_response.status_code == 200:
            feedback_content = feedback_response.text
            
            # Check for email addresses or credentials in feedback data
            email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
            found_emails = re.findall(email_pattern, feedback_content)
            
            # Filter out expected/safe emails (like contact emails)
            sensitive_emails = [email for email in found_emails 
                              if 'admin@emert.ai' not in email and 'support@' not in email]
            
            self.results['pii_leaks'].append({
                'test': 'Feedback PII Exposure',
                'status': 'WARN' if sensitive_emails else 'PASS',
                'details': f'Potential PII emails: {sensitive_emails[:3]}' if sensitive_emails else 'No PII emails found'
            })

    def test_authentication_security(self):
        """Test authentication mechanisms and security"""
        print("🔐 Testing Authentication Security...")
        
        # Test password policies
        weak_passwords = ['123', 'password', 'admin']
        for weak_pwd in weak_passwords:
            response = self.session.post(f"{self.base_url}/settings/change-password",
                                       json={
                                           'current_password': 'admin123',
                                           'new_password': weak_pwd,
                                           'confirm_password': weak_pwd
                                       },
                                       headers={'Content-Type': 'application/json'})
            
            if response.status_code == 400:
                self.results['authentication'].append({
                    'test': f'Weak Password Rejection ({weak_pwd})',
                    'status': 'PASS',
                    'details': 'Weak password properly rejected'
                })
            else:
                self.results['authentication'].append({
                    'test': f'Weak Password Rejection ({weak_pwd})',
                    'status': 'FAIL',
                    'details': f'Weak password accepted: {response.status_code}'
                })

        # Test session timeout
        login_response = self.session.post(f"{self.base_url}/login",
                                         data={'email': 'admin@emert.ai', 'password': 'admin123'})
        
        if login_response.status_code == 200:
            # Simulate session after timeout period
            time.sleep(2)  # Short delay for testing
            
            dashboard_response = self.session.get(f"{self.base_url}/dashboard")
            
            self.results['authentication'].append({
                'test': 'Session Management',
                'status': 'PASS' if dashboard_response.status_code == 200 else 'FAIL',
                'details': f'Session persistence: {dashboard_response.status_code}'
            })

    def generate_report(self):
        """Generate comprehensive security report"""
        print("\n" + "="*60)
        print("🔒 DOKTECH SECURITY & COMPLIANCE REPORT")
        print("="*60)
        
        total_tests = 0
        passed_tests = 0
        failed_tests = 0
        warnings = 0
        
        for category, tests in self.results.items():
            if category == 'summary':
                continue
                
            print(f"\n📊 {category.replace('_', ' ').title()}:")
            print("-" * 40)
            
            for test in tests:
                total_tests += 1
                status_icon = {
                    'PASS': '✅',
                    'FAIL': '❌', 
                    'WARN': '⚠️'
                }.get(test['status'], '❓')
                
                if test['status'] == 'PASS':
                    passed_tests += 1
                elif test['status'] == 'FAIL':
                    failed_tests += 1
                else:
                    warnings += 1
                
                print(f"{status_icon} {test.get('test', test.get('header', 'Unknown Test'))}")
                print(f"   {test.get('details', test.get('value', 'No details'))}")
        
        # Summary
        print(f"\n📈 SECURITY SUMMARY:")
        print("-" * 40)
        print(f"✅ Passed: {passed_tests}")
        print(f"❌ Failed: {failed_tests}")
        print(f"⚠️  Warnings: {warnings}")
        print(f"📊 Total Tests: {total_tests}")
        
        security_score = (passed_tests / total_tests * 100) if total_tests > 0 else 0
        print(f"🎯 Security Score: {security_score:.1f}%")
        
        # Recommendations
        print(f"\n💡 RECOMMENDATIONS:")
        print("-" * 40)
        
        if failed_tests > 0:
            print("🔴 CRITICAL: Address failed security tests immediately")
        if warnings > 0:
            print("🟡 MEDIUM: Review warning items for production deployment")
        if security_score >= 90:
            print("🟢 GOOD: Security posture is strong")
        elif security_score >= 70:
            print("🟡 MODERATE: Security needs improvement before production")
        else:
            print("🔴 POOR: Significant security issues require immediate attention")
        
        self.results['summary'] = {
            'total_tests': total_tests,
            'passed': passed_tests,
            'failed': failed_tests,
            'warnings': warnings,
            'security_score': security_score
        }
        
        return self.results

    def run_all_tests(self):
        """Run comprehensive security test suite"""
        print("🚀 Starting DOKTECH Security & Compliance Test Suite...")
        
        try:
            self.test_privilege_escalation()
            self.test_rate_limiting()
            self.test_csrf_protection()
            self.test_security_headers()
            self.test_pii_leaks()
            self.test_authentication_security()
            
            return self.generate_report()
            
        except Exception as e:
            print(f"❌ Security testing failed: {str(e)}")
            return {'error': str(e)}

if __name__ == "__main__":
    tester = SecurityTester()
    results = tester.run_all_tests()
    
    # Save results to file
    with open('security_audit_results.json', 'w') as f:
        json.dump(results, f, indent=2)
    
    print(f"\n📄 Results saved to: security_audit_results.json")