"""
Enhanced file upload validation module for DOKTECH
Provides robust validation, error handling, and security checks
"""

import os
from werkzeug.utils import secure_filename

class FileValidator:
    """Enhanced file validation with security checks"""
    
    def __init__(self):
        self.allowed_extensions = {'pdf', 'png', 'jpg', 'jpeg', 'tiff', 'bmp'}
        self.max_file_size = 16 * 1024 * 1024  # 16MB
        self.dangerous_patterns = [
            b'<script', b'javascript:', b'<?php', b'#!/bin/',
            b'eval(', b'exec(', b'import os', b'__import__'
        ]

    def validate_file(self, file):
        """Comprehensive file validation"""
        try:
            # Basic checks
            if not file or not file.filename:
                return False, "No file provided"
            
            # Secure filename
            safe_filename = secure_filename(file.filename)
            if not safe_filename:
                return False, "Invalid filename"
            
            # Extension check
            file_extension = safe_filename.rsplit('.', 1)[1].lower() if '.' in safe_filename else ''
            if file_extension not in self.allowed_extensions:
                return False, f"Unsupported file type: .{file_extension}"
            
            # File size check
            file.seek(0, 2)
            file_size = file.tell()
            file.seek(0)
            
            if file_size == 0:
                return False, "Empty file not allowed"
            
            if file_size > self.max_file_size:
                return False, f"File too large (max {self.max_file_size // (1024*1024)}MB)"
            
            # Content validation
            is_valid, message = self._validate_content(file, file_extension)
            if not is_valid:
                return False, message
                
            # Security scan
            is_safe, message = self._security_scan(file)
            if not is_safe:
                return False, message
                
            return True, "File validation passed"
            
        except Exception as e:
            return False, f"Validation error: {str(e)}"
        finally:
            file.seek(0)  # Reset file pointer

    def _validate_content(self, file, extension):
        """Validate file content matches extension"""
        try:
            file_data = file.read(1024)
            file.seek(0)
            
            if extension == 'pdf':
                return self._validate_pdf_content(file_data)
            elif extension in ['jpg', 'jpeg']:
                return self._validate_jpeg_content(file_data)
            elif extension == 'png':
                return self._validate_png_content(file_data)
                
            return True, "Content validation passed"
            
        except Exception as e:
            return False, f"Content validation failed: {str(e)}"

    def _validate_pdf_content(self, data):
        """Validate PDF file signature"""
        if not data.startswith(b'%PDF-'):
            return False, "Invalid PDF file signature"
        return True, "PDF validation passed"

    def _validate_jpeg_content(self, data):
        """Validate JPEG file signature"""
        if not (data.startswith(b'\xff\xd8\xff') or data.startswith(b'\xff\xd8')):
            return False, "Invalid JPEG file signature"
        return True, "JPEG validation passed"

    def _validate_png_content(self, data):
        """Validate PNG file signature"""
        if not data.startswith(b'\x89PNG\r\n\x1a\n'):
            return False, "Invalid PNG file signature"
        return True, "PNG validation passed"

    def _security_scan(self, file):
        """Scan for malicious patterns"""
        try:
            file_data = file.read(8192)  # Read first 8KB
            file.seek(0)
            
            file_sample = file_data.lower()
            
            for pattern in self.dangerous_patterns:
                if pattern in file_sample:
                    return False, "File contains potentially malicious content"
            
            return True, "Security scan passed"
            
        except Exception as e:
            return False, f"Security scan failed: {str(e)}"

    def handle_upload_error(self, error_type, details=""):
        """Provide user-friendly error messages"""
        error_messages = {
            'no_file': 'Please select a file to upload.',
            'empty_file': 'The uploaded file is empty. Please select a valid file.',
            'file_too_large': f'File is too large. Maximum size is {self.max_file_size // (1024*1024)}MB.',
            'invalid_type': 'File type not supported. Please upload PDF, PNG, JPG, JPEG, TIFF, or BMP files.',
            'corrupt_file': 'The file appears to be corrupted or invalid.',
            'security_risk': 'File upload blocked for security reasons.',
            'processing_error': 'An error occurred while processing the file. Please try again.',
            'invalid_filename': 'Invalid filename. Please use only standard characters.',
            'malicious_content': 'File contains potentially harmful content and cannot be uploaded.'
        }
        
        base_message = error_messages.get(error_type, 'An unknown error occurred.')
        return f"{base_message} {details}".strip()