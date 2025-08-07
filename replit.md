# Universal Document Intelligence Platform

## Overview
This Flask-based platform provides intelligent document processing for various industries (legal, medical, finance, etc.). It offers OCR, AI-powered analysis using OpenAI's GPT-4o, interactive chat, section extraction, and advanced document insights. The system handles multi-format document uploads (PDF, image) with a 7-step automated pipeline for requirement extraction and loan package creation, emphasizing user control and professional presentation. It aims to be a market-ready platform for licensed professionals, ensuring privacy and compliance while leveraging enterprise-grade AI partners.

## User Preferences
Preferred communication style: Simple, everyday language.

## Recent Changes

### 2025-08-07: Complete Codebase Audit and Debug Sweep
- **Comprehensive Code Review**: Analyzed all Python, HTML, and configuration files
  - Fixed bare except clause for better error handling (routes.py:292)
  - Fixed unbound file_type variable issues (routes.py:168-174)
  - Added None reference protection for AI response parsing
  - Identified constructor argument mismatches requiring attention

- **Performance Analysis**: 
  - Identified synchronous OCR processing bottleneck
  - Found missing database indexes on frequently queried fields
  - Discovered lack of caching for repeated AI operations
  - Database has 42 session calls but only 2 rollback handlers

- **Security Audit Results**:
  - ✅ Secure filename handling and SQL injection protection
  - ⚠️ Missing CSRF protection on forms
  - ⚠️ No rate limiting for API endpoints
  - ⚠️ Default API key present in ai_service.py

- **Production Readiness**: Platform assessed at 70% ready
  - Core functionality operational with authentication
  - Needs async processing, proper testing suite, monitoring
  - Created comprehensive CODEBASE_AUDIT_REPORT.md with full findings

## System Architecture

### UI/UX Decisions
The platform features a cutting-edge 2025 SaaS dashboard design with glassmorphism effects, a professional dark theme, and modern sidebar navigation. It includes drag-and-drop file upload, interactive document cards, and an advanced tabbed document detail interface. Design principles prioritize accessibility (WCAG 2.1 AA Compliance) for elements like login/register forms, screen reader support, keyboard navigation, and color contrast. The welcome page is enterprise-grade, targeting professionals with trust-focused messaging and security badges.

### Technical Implementations
The frontend uses traditional server-rendered HTML with Flask templates, Bootstrap 5 (dark theme), vanilla JavaScript, and custom CSS. The backend is built with Flask, SQLAlchemy for ORM, and Werkzeug for file handling. A 7-step automated workflow processes documents from upload to package creation, including OCR, AI-powered requirement extraction from the first 5 pages, smart package recommendations, and interactive page selection. The system manages comprehensive authentication with Flask-Login, including professional email/password registration and secure password hashing.

### Feature Specifications
Key capabilities include:
- Multi-format document upload (PDF, image, scanned) with automatic detection and image-to-PDF conversion.
- Automated OCR processing with text layer detection.
- AI-powered requirement extraction and smart package recommendations.
- High-resolution page preview generation and interactive page selection for package creation.
- Comprehensive loan package creation with AI analysis, user overrides, and professional PDF output.
- Real-time, context-aware chat interface using document content.
- Document text search, AI-powered section extraction, categorization, and summarization.
- Automated lender requirement identification and PDF generation for extracted pages.
- Robust error handling and user feedback throughout the processing pipeline.

### System Design Choices
The architecture follows a traditional MVC pattern. Document processing involves a robust pipeline: upload, OCR, AI analysis, and storage. Data flow is designed for secure file uploads, AI-driven analysis, and context-aware chat interactions. The system prioritizes modularity, allowing for extension with additional language models. Security features include secure filename handling, file type validation, and session management.

## External Dependencies

- **OpenAI API**: Used for GPT-4o model for document analysis, chat functionality, and AI-powered insights.
- **Google Cloud Vision API**: Provides advanced OCR capabilities, including handwriting recognition, document structure analysis, and multi-language support (primary OCR).
- **Tesseract OCR**: Serves as a fallback for text extraction from PDF images if Vision API fails.
- **pdf2image**: Converts PDFs to images for OCR processing.
- **PIL/Pillow**: Handles image processing for OCR optimization.
- **ReportLab**: Used for generating PDF packages from extracted requirements.
- **PyPDF2**: Utilized for PDF manipulation and page extraction.
- **NumPy**: Employed for advanced image processing, particularly in relation to the Vision API.
- **Bootstrap 5**: UI framework.
- **Font Awesome**: Icon library.