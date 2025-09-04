import os
import time
import json
import logging
import io
import csv
from datetime import datetime
from datetime import datetime
from flask import render_template, request, jsonify, redirect, url_for, flash, session, send_file, current_app
from werkzeug.utils import secure_filename
from flask import g
from app import app, db, limiter, csrf
from api_utils import (
    api_success, api_error, validation_error, not_found_error, 
    forbidden_error, server_error, openai_error, validate_document_access, 
    json_required, log_request
)
from validation_schemas import ChatMessageSchema, FindRequirementsSchema, validate_request
from models import Document, DocumentSection, ChatSession, ChatMessage, User, LenderRequirement, ExtractionPackage
from ocr_service import extract_text_from_pdf
from google_vision_service import vision_service
from ai_service import analyze_document_structure, extract_section_by_query, answer_document_question, categorize_document
from export_service import exporter
from pdf_service import create_requirements_pdf, extract_pages_from_pdf, save_pdf_file
from requirement_extraction_service import extract_comprehensive_requirements
from financial_analysis_service import FinancialAnalysisService
from report_generator import generate_financial_analysis_pdf
# PDF text generation imports
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from io import BytesIO
# Import auth blueprint is handled in auth.py
from flask_login import current_user, login_required

logger = logging.getLogger(__name__)

# Initialize financial analysis service
financial_analyzer = FinancialAnalysisService()

# Global cache for lender requirements during extraction process
lender_requirements_cache = {}

# Make session permanent
@app.before_request
def make_session_permanent():
    session.permanent = True

ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg', 'tiff', 'tif', 'bmp'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_file_type(filename):
    """Determine if file is PDF or image."""
    extension = filename.rsplit('.', 1)[1].lower()
    if extension == 'pdf':
        return 'pdf'
    elif extension in {'png', 'jpg', 'jpeg', 'tiff', 'tif', 'bmp'}:
        return 'image'
    return 'unknown'

def validate_pdf_file(file_path):
    """Validate that the uploaded file is a valid PDF."""
    try:
        from PyPDF2 import PdfReader
        with open(file_path, 'rb') as f:
            reader = PdfReader(f)
            # Check if we can read at least one page
            if len(reader.pages) == 0:
                return False, "PDF file appears to be empty"
            # Try to access first page to ensure it's readable
            _ = reader.pages[0]
            return True, "Valid PDF file"
    except Exception as e:
        return False, f"Invalid PDF file: {str(e)}"

def cleanup_temp_files(file_path):
    """Safely clean up temporary files."""
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
            logger.info(f"Cleaned up temporary file: {file_path}")
    except Exception as e:
        logger.warning(f"Failed to clean up file {file_path}: {e}")

@app.route('/')
def index():
    """Landing page or dashboard based on authentication status."""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    else:
        return render_template('landing.html')

@app.route('/dashboard')
@login_required
def dashboard():
    """Main dashboard with document management and analytics."""
    # Only show current user's documents
    documents = Document.query.filter_by(user_id=current_user.id).order_by(Document.upload_date.desc()).all()
    
    # Get user's document batches (groups of documents uploaded together) 
    from sqlalchemy import func
    batches = db.session.query(Document.batch_id, func.count(Document.id).label('document_count'), func.max(Document.upload_date).label('latest_upload')).filter_by(user_id=current_user.id).filter(Document.batch_id.isnot(None)).filter(Document.batch_id != '').group_by(Document.batch_id).order_by(func.max(Document.upload_date).desc()).limit(10).all()
    
    # Calculate statistics for current user
    stats = {
        'total_documents': len(documents),
        'processed_documents': len([d for d in documents if d.processed]),
        'chat_sessions': ChatSession.query.filter_by(user_id=current_user.id).count(),
        'total_pages': sum(d.page_count or 0 for d in documents),
        'lender_requirements': LenderRequirement.query.join(Document).filter(Document.user_id == current_user.id).count()
    }
    
    return render_template('dashboard.html', documents=documents, batches=batches, stats=stats, user=current_user)

@app.route('/documents')
@login_required
def documents_page():
    """Documents management page."""
    documents = Document.query.filter_by(user_id=current_user.id).order_by(Document.upload_date.desc()).all()
    return render_template('documents.html', documents=documents, user=current_user)

@app.route('/chat-sessions')
@login_required
def chat_sessions_page():
    """Chat sessions management page."""
    sessions = ChatSession.query.filter_by(user_id=current_user.id).join(Document).order_by(ChatSession.created_date.desc()).all()
    return render_template('chat_sessions.html', sessions=sessions, user=current_user)

@app.route('/extractions')
@login_required
def extractions_page():
    """Extractions management page."""
    extractions = ExtractionPackage.query.filter_by(user_id=current_user.id).order_by(ExtractionPackage.created_date.desc()).all()
    return render_template('extractions.html', extractions=extractions, user=current_user)

@app.route('/analytics')
@login_required
def analytics_page():
    """Analytics and reporting page."""
    user_documents = Document.query.filter_by(user_id=current_user.id).all()
    
    analytics_data = {
        'documents_by_type': {},
        'processing_timeline': [],
        'lender_requirements_summary': {}
    }
    
    # Documents by type
    for doc in user_documents:
        doc_type = doc.document_type or 'unknown'
        analytics_data['documents_by_type'][doc_type] = analytics_data['documents_by_type'].get(doc_type, 0) + 1
    
    return render_template('analytics.html', analytics=analytics_data, user=current_user)

@app.route('/settings')
@login_required
def settings_page():
    """User settings page."""
    return render_template('settings.html', user=current_user)

@app.route('/upload', methods=['POST'])
@login_required
@limiter.limit("10 per hour")
def upload_file():
    """Handle PDF file upload and OCR processing."""
    try:
        if 'file' not in request.files:
            flash('No file selected', 'error')
            return redirect(url_for('dashboard'))
        
        file = request.files['file']
        if file.filename == '':
            flash('No file selected', 'error')
            return redirect(url_for('dashboard'))
        
        if file and file.filename and allowed_file(file.filename):
            # Save uploaded file
            filename = secure_filename(file.filename)
            timestamp = str(int(time.time()))
            filename = f"{timestamp}_{filename}"
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            
            # Check file size (16MB limit)
            file.seek(0, 2)  # Seek to end
            file_size = file.tell()
            file.seek(0)  # Reset to beginning
            
            if file_size > 16 * 1024 * 1024:  # 16MB
                flash('File too large. Maximum size is 16MB.', 'error')
                return redirect(url_for('dashboard'))
            
            file.save(file_path)
            
            # Determine file type for processing strategy
            file_type = get_file_type(file.filename)
            
            # Validate file based on type
            if file_type == 'pdf':
                is_valid, validation_message = validate_pdf_file(file_path)
                if not is_valid:
                    cleanup_temp_files(file_path)
                    flash(f'Invalid PDF file: {validation_message}', 'error')
                    return redirect(url_for('dashboard'))
            elif file_type == 'image':
                # For images, just check if file exists and is readable
                try:
                    from PIL import Image
                    with Image.open(file_path) as img:
                        # Basic validation - can we open the image?
                        _ = img.size
                        logger.info(f"Valid image file: {img.format}, {img.size}")
                except Exception as e:
                    cleanup_temp_files(file_path)
                    flash(f'Invalid image file: {str(e)}', 'error')
                    return redirect(url_for('dashboard'))
            
            # Get optional form data
            document_type = request.form.get('document_type', '')
            description = request.form.get('description', '')
            
            # Create document record
            document = Document()
            document.user_id = current_user.id
            document.filename = filename
            document.original_filename = file.filename or ''
            document.file_path = file_path
            document.processed = False
            document.document_type = document_type if document_type else None
            document.description = description if description else None
            document.file_type = file_type  # Store file type for processing
            db.session.add(document)
            db.session.commit()
            
            # Start processing immediately with file type awareness
            if file_type == 'pdf':
                flash('PDF uploaded successfully! Processing has started with OCR and requirement extraction.', 'info')
            elif file_type == 'image':
                flash('Image uploaded successfully! Converting to PDF and running OCR analysis.', 'info')
            else:
                flash('Document uploaded successfully! Processing with automatic format detection.', 'info')
            
            # Process document with robust error handling
            try:
                logger.info(f"Starting enhanced OCR processing for document {document.id}")
                
                # Enhanced processing based on file type
                try:
                    if file_type == 'image':
                        # Convert image to PDF first, then process
                        logger.info(f"Converting image to PDF for document {document.id}")
                        from pdf_service import convert_image_to_pdf
                        pdf_path = convert_image_to_pdf(file_path)
                        
                        # Update file path to point to converted PDF
                        if pdf_path and os.path.exists(pdf_path):
                            document.file_path = pdf_path
                            file_path = pdf_path
                            document.file_type = 'pdf'  # Update since we converted to PDF
                            logger.info(f"Successfully converted image to PDF: {pdf_path}")
                        else:
                            raise Exception("Image to PDF conversion failed")
                    
                    # Extract text using enhanced OCR
                    result = extract_text_from_pdf(file_path)
                    
                    # Handle both old and new return formats
                    if isinstance(result, tuple):
                        extracted_text, document_analysis = result
                        document.document_type = document_analysis.get('document_type', document.document_type)
                        document.page_count = document_analysis.get('page_count', 1)
                        logger.info(f"Document classified as: {document.document_type} with {document_analysis.get('total_confidence', 0):.2f} confidence")
                    else:
                        extracted_text = result
                        logger.info("Using legacy OCR format")
                    
                    # Update document with extracted text
                    document.extracted_text = extracted_text
                    document.processed = True
                    
                except Exception as ocr_error:
                    logger.error(f"Enhanced OCR failed: {ocr_error}")
                    # Fallback to basic processing
                    extracted_text = f"OCR processing failed: {str(ocr_error)}"
                    document.extracted_text = extracted_text
                    document.processed = False
                
                # Handle potential database timeout after long processing
                try:
                    db.session.commit()
                    logger.info(f"✅ Successfully saved document {document.id} to database")
                except Exception as db_error:
                    logger.error(f"Database commit failed: {db_error}")
                    # Rollback and retry
                    db.session.rollback()
                    try:
                        # Update document again after rollback
                        document = db.session.get(Document, document.id)
                        document.extracted_text = extracted_text
                        document.processed = True
                        db.session.commit()
                        logger.info(f"✅ Successfully saved document {document.id} after retry")
                    except Exception as retry_error:
                        logger.error(f"Database retry also failed: {retry_error}")
                        # At least the OCR worked - return success anyway
                        flash('Document processed successfully! (Database save had issues)', 'warning')
                        return redirect(url_for('document_detail', document_id=document.id))
                
                # Automatically extract lender requirements 
                try:
                    logger.info(f"Automatically extracting lender requirements for document {document.id}")
                    requirements_result = extract_comprehensive_requirements(extracted_text)
                    
                    if requirements_result and requirements_result.get('found_requirements'):
                        requirements_list = requirements_result.get('requirements', [])
                        logger.info(f"Successfully extracted {len(requirements_list)} requirements")
                        
                        # Determine package recommendation based on analysis
                        total_pages = document.page_count or 1
                        detected_pages = set()
                        
                        # Store detected requirements with enhanced metadata
                        for i, req in enumerate(requirements_list):
                            requirement = LenderRequirement()
                            requirement.document_id = document.id
                            requirement.requirement_type = req.get('type', 'general')
                            requirement.requirement_title = f"Requirement {i+1}"
                            requirement.requirement_text = req.get('text', str(req))
                            requirement.page_numbers = req.get('page_numbers', '1-5')
                            requirement.priority = req.get('priority', 'medium')
                            # Convert confidence to numeric value
                            confidence_val = req.get('confidence', 0.5)
                            if isinstance(confidence_val, str):
                                confidence_map = {'high': 0.9, 'medium': 0.7, 'low': 0.3}
                                confidence_val = confidence_map.get(confidence_val.lower(), 0.5)
                            requirement.confidence_score = float(confidence_val)
                            db.session.add(requirement)
                            
                            # Track which pages have requirements
                            if req.get('page_numbers'):
                                try:
                                    page_nums = [int(p) for p in str(req.get('page_numbers', '')).split(',') if p.strip().isdigit()]
                                    detected_pages.update(page_nums)
                                except (ValueError, AttributeError) as e:
                                    logger.debug(f"Could not parse page numbers: {e}")
                        
                        # Smart package recommendation
                        if len(detected_pages) >= total_pages * 0.8:  # 80% or more pages have requirements
                            document.package_recommendation = 'whole_document'
                            document.confidence_score = 0.9
                        elif len(detected_pages) > 0:
                            document.package_recommendation = 'sections'
                            document.confidence_score = 0.7
                        else:
                            document.package_recommendation = 'manual'
                            document.confidence_score = 0.3
                        
                        # Store comprehensive analysis as JSON
                        document.requirements_analysis = json.dumps({
                            'detected_requirements': len(requirements_list),
                            'affected_pages': list(detected_pages),
                            'total_pages': total_pages,
                            'extraction_method': requirements_result.get('analysis_method', 'comprehensive'),
                            'timestamp': datetime.now().isoformat()
                        })
                        
                        logger.info(f"Package recommendation: {document.package_recommendation} (confidence: {document.confidence_score})")
                        
                    else:
                        logger.warning(f"No requirements found in document {document.id}")
                        document.package_recommendation = 'manual'
                        document.confidence_score = 0.1
                            
                except Exception as req_error:
                        logger.error(f"Requirement extraction failed for document {document.id}: {req_error}")
                        document.package_recommendation = 'manual'
                        document.confidence_score = 0.0
                else:
                    logger.info(f"Skipping requirement extraction in batch mode for document {document.id}")
                    document.package_recommendation = 'manual'
                    document.confidence_score = 0.0
                
                # Try to analyze document structure (optional, non-blocking)
                try:
                    logger.info(f"Analyzing document structure for document {document.id}")
                    structure_analysis = analyze_document_structure(extracted_text)
                    
                    # Create sections based on analysis
                    for section_data in structure_analysis.get('sections', []):
                        section = DocumentSection()
                        section.document_id = document.id
                        section.section_title = section_data.get('title', 'Untitled Section')
                        section.content = section_data.get('content', '')
                        section.section_type = section_data.get('type', 'general')
                        db.session.add(section)
                    
                    db.session.commit()
                    logger.info(f"Document analysis completed for document {document.id}")
                except Exception as ai_error:
                    logger.warning(f"AI analysis failed for document {document.id}: {ai_error}")
                    # Continue without AI analysis - OCR is still successful
                
                flash('Document processed successfully!', 'success')
                return redirect(url_for('document_detail', document_id=document.id))
                
            except Exception as e:
                logger.error(f"Processing failed for document {document.id}: {e}")
                document.processed = False
                document.extracted_text = f"Processing failed: {str(e)}"
                db.session.commit()
                flash(f'Document uploaded but processing failed: {str(e)}', 'error')
                return redirect(url_for('document_detail', document_id=document.id))
        
        else:
            flash('Invalid file type. Please upload a PDF file.', 'error')
            return redirect(url_for('index'))
            
    except Exception as e:
        logger.error(f"Upload failed: {e}")
        flash(f'Upload failed: {str(e)}', 'error')
        return redirect(url_for('index'))

@app.route('/bulk-upload', methods=['POST'])
@csrf.exempt
@login_required
@limiter.limit("5 per hour")  # More generous limit for bulk operations
def bulk_upload():
    """Handle bulk file upload and processing for financial documents."""
    try:
        if 'files' not in request.files:
            return jsonify({'success': False, 'error': 'No files selected'}), 400
        
        files = request.files.getlist('files')
        if not files or all(f.filename == '' for f in files):
            return jsonify({'success': False, 'error': 'No files selected'}), 400
        
        # Validate file count (max 20 files per bulk upload)
        if len(files) > 20:
            return jsonify({'success': False, 'error': 'Maximum 20 files allowed per bulk upload'}), 400
        
        successful_uploads = []
        failed_uploads = []
        total_size = 0
        
        # Pre-validate all files
        for file in files:
            if file.filename and allowed_file(file.filename):
                # Check file size for each file
                file.seek(0, 2)
                file_size = file.tell()
                file.seek(0)
                
                total_size += file_size
                if file_size > 50 * 1024 * 1024:  # 50MB per file
                    failed_uploads.append({
                        'filename': file.filename,
                        'error': 'File too large (max 50MB)'
                    })
                    continue
            else:
                failed_uploads.append({
                    'filename': file.filename or 'Unknown',
                    'error': 'Invalid file type'
                })
        
        # Check total upload size (max 400MB total)
        if total_size > 400 * 1024 * 1024:
            return jsonify({'success': False, 'error': 'Total upload size exceeds 400MB limit'}), 400
        
        # Get optional form data
        document_type = request.form.get('document_type', 'financial')
        password_attempts = request.form.get('passwords', '').split(',') if request.form.get('passwords') else []
        
        # Determine if we should use fast mode for bulk processing
        use_fast_mode = len(files) > 5  # Fast mode for 6+ files
        logger.info(f"Bulk upload: {len(files)} files, fast_mode={use_fast_mode}")
        
        # Create unified batch_id for ALL files in this upload
        unified_batch_id = str(int(time.time()))
        logger.info(f"📦 Creating unified batch: {unified_batch_id}")
        
        # Process each valid file with unified batch_id
        for file in files:
            if not file.filename or not allowed_file(file.filename):
                continue
                
            # Skip files that failed pre-validation
            if any(f['filename'] == file.filename for f in failed_uploads):
                continue
                
            try:
                # Save uploaded file
                filename = secure_filename(file.filename)
                timestamp = str(int(time.time()))
                unique_filename = f"{timestamp}_{filename}"
                file_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
                
                file.save(file_path)
                file_type = get_file_type(file.filename)
                
                # Create document record - FIX: Don't close session, just rollback on error
                try:
                    document = Document()
                    document.user_id = current_user.id
                    document.filename = unique_filename
                    document.original_filename = file.filename
                    document.file_path = file_path
                    document.processed = False
                    document.document_type = document_type
                    document.file_type = file_type
                    document.batch_id = unified_batch_id  # ALL files get same batch_id
                    db.session.add(document)
                    db.session.commit()
                    logger.info(f"✅ Document saved to database: {document.id} - {file.filename}")
                    
                    # Process document with isolated error handling and fast mode
                    success = process_document_with_passwords(document, file_path, password_attempts, use_fast_mode)
                    
                except Exception as doc_error:
                    logger.error(f"❌ Document creation/processing error: {doc_error}")
                    db.session.rollback()
                    success = False
                    # Create a minimal document record even if processing fails
                    try:
                        document = Document()
                        document.user_id = current_user.id
                        document.filename = unique_filename
                        document.original_filename = file.filename
                        document.file_path = file_path
                        document.processed = False
                        document.document_type = document_type
                        document.file_type = file_type
                        document.batch_id = unified_batch_id
                        document.extracted_text = f"Processing failed: {str(doc_error)}"
                        db.session.add(document)
                        db.session.commit()
                        logger.info(f"⚠️ Created failed document record: {document.id}")
                    except:
                        logger.error("❌ Failed to create even minimal document record")
                
                # Ensure document exists before checking success
                if not 'document' in locals():
                    document = Document()
                    document.id = 0
                    document.processed = False
                    document.document_type = 'unknown'
                
                if success:
                    successful_uploads.append({
                        'document_id': document.id,
                        'filename': file.filename,
                        'status': 'processed' if document.processed else 'processing',
                        'document_type': document.document_type
                    })
                else:
                    failed_uploads.append({
                        'filename': file.filename,
                        'error': 'Processing failed - may be password protected',
                        'document_id': document.id
                    })
                
            except Exception as e:
                logger.error(f"Failed to process file {file.filename}: {e}")
                failed_uploads.append({
                    'filename': file.filename,
                    'error': str(e)
                })
        
        return jsonify({
            'success': True,
            'results': {
                'successful': len(successful_uploads),
                'failed': len(failed_uploads),
                'total': len(files),
                'successful_uploads': successful_uploads,
                'failed_uploads': failed_uploads,
                'batch_id': timestamp
            }
        })
        
    except Exception as e:
        logger.error(f"Bulk upload failed: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

def process_document_with_passwords(document, file_path, password_attempts, fast_mode=False):
    """Process document with password handling for protected PDFs."""
    try:
        file_type = document.file_type
        
        # Handle image conversion first
        if file_type == 'image':
            from pdf_service import convert_image_to_pdf
            pdf_path = convert_image_to_pdf(file_path)
            if pdf_path and os.path.exists(pdf_path):
                document.file_path = pdf_path
                file_path = pdf_path
                document.file_type = 'pdf'
            else:
                raise Exception("Image to PDF conversion failed")
        
        # Handle password-protected PDFs first
        extracted_text = None
        password_used = None
        
        if file_type == 'pdf' and password_attempts:
            # Try to unlock PDF with each password first
            import PyPDF2
            for password in password_attempts:
                password = password.strip()
                if not password:
                    continue
                    
                try:
                    with open(file_path, 'rb') as file:
                        pdf_reader = PyPDF2.PdfReader(file)
                        if pdf_reader.is_encrypted:
                            if pdf_reader.decrypt(password):
                                password_used = password
                                logger.info(f"Successfully unlocked PDF with password for document {document.id}")
                                break
                except Exception as pwd_error:
                    logger.debug(f"Password attempt failed: {pwd_error}")
                    continue
        
        # Try OCR extraction (passwords are handled above)
        try:
            result = extract_text_from_pdf(file_path)
            extracted_text = result
        except Exception as e:
            # Check if this is a password-protected PDF that we couldn't unlock
            if "password" in str(e).lower() or "encrypted" in str(e).lower():
                document.processing_notes = "Document appears to be password protected"
                document.processed = False
                db.session.commit()
                return False
            raise e
        
        # Handle OCR result format
        if isinstance(extracted_text, tuple):
            extracted_text, document_analysis = extracted_text
            document.document_type = document_analysis.get('document_type', document.document_type)
            document.page_count = document_analysis.get('page_count', 1)
        
        # Update document with extracted text
        document.extracted_text = extracted_text
        document.processed = True
        if password_used:
            document.processing_notes = f"Unlocked with provided password"
        
        # Run financial analysis for financial documents (skip in fast mode)
        if not fast_mode and extracted_text and len(extracted_text.strip()) > 100:
            try:
                logger.info(f"Running comprehensive financial analysis for document {document.id}")
                financial_analysis = financial_analyzer.analyze_financial_document(
                    extracted_text, document.document_type or "unknown"
                )
                
                # Store financial analysis results in document
                document.financial_analysis_result = json.dumps({
                    'lending_type_recommendation': financial_analysis.lending_type_recommendation.value,
                    'revenue_analysis': {
                        'total_deposits': financial_analysis.revenue_analysis.total_deposits,
                        'true_revenue': financial_analysis.revenue_analysis.true_revenue,
                        'revenue_percentage': financial_analysis.revenue_analysis.revenue_percentage,
                        'monthly_true_revenue': financial_analysis.revenue_analysis.monthly_true_revenue,
                        'revenue_consistency_score': financial_analysis.revenue_analysis.revenue_consistency_score,
                        'red_flags': financial_analysis.revenue_analysis.red_flags
                    },
                    'cash_advance_detection': {
                        'detected_mcas': financial_analysis.cash_advance_detection.detected_mcas,
                        'total_daily_remittance': financial_analysis.cash_advance_detection.total_daily_remittance,
                        'stacking_risk': financial_analysis.cash_advance_detection.stacking_risk.value,
                        'debt_capacity_utilization': financial_analysis.cash_advance_detection.debt_capacity_utilization,
                        'red_flags': financial_analysis.cash_advance_detection.red_flags
                    },
                    'financial_health': {
                        'average_daily_balance': financial_analysis.financial_health.average_daily_balance,
                        'nsf_incidents': financial_analysis.financial_health.nsf_incidents,
                        'overall_risk_score': financial_analysis.financial_health.overall_risk_score,
                        'risk_level': financial_analysis.financial_health.risk_level.value
                    },
                    'underwriting_recommendation': financial_analysis.underwriting_recommendation,
                    'confidence_score': financial_analysis.confidence_score,
                    'red_flags': financial_analysis.red_flags,
                    'detailed_findings': financial_analysis.detailed_findings
                })
                
                # Update document confidence based on financial analysis
                document.confidence_score = financial_analysis.confidence_score
                
                logger.info(f"Financial analysis completed for document {document.id} with {financial_analysis.confidence_score:.2f} confidence")
                
            except Exception as fin_error:
                logger.warning(f"Financial analysis failed for document {document.id}: {fin_error}")
                document.financial_analysis_result = json.dumps({
                    'error': str(fin_error),
                    'analysis_attempted': True
                })
        else:
            logger.info(f"Fast mode: Skipping financial analysis for document {document.id}")
        
        # Run requirement extraction for financial documents (skip in fast mode)
        if not fast_mode:
            try:
                requirements_result = extract_comprehensive_requirements(extracted_text)
                if requirements_result and requirements_result.get('found_requirements'):
                    requirements_list = requirements_result.get('requirements', [])
                    
                    for i, req in enumerate(requirements_list):
                        requirement = LenderRequirement()
                        requirement.document_id = document.id
                        requirement.requirement_type = req.get('type', 'financial')
                        requirement.requirement_title = f"Requirement {i+1}"
                        requirement.requirement_text = req.get('text', str(req))
                        requirement.page_numbers = req.get('page_numbers', '1-5')
                        requirement.priority = req.get('priority', 'medium')
                        # Convert confidence to numeric value
                        confidence_val = req.get('confidence', 0.5)
                        if isinstance(confidence_val, str):
                            confidence_map = {'high': 0.9, 'medium': 0.7, 'low': 0.3}
                            confidence_val = confidence_map.get(confidence_val.lower(), 0.5)
                        requirement.confidence_score = float(confidence_val)
                        db.session.add(requirement)
                    
                    document.package_recommendation = 'sections'
                    document.confidence_score = 0.8
            except Exception as req_error:
                logger.warning(f"Requirements extraction failed: {req_error}")
        else:
            logger.info(f"Fast mode: Skipping requirement extraction for document {document.id}")
        
        db.session.commit()
        return True
        
    except Exception as e:
        logger.error(f"Document processing failed: {e}")
        document.processed = False
        document.extracted_text = f"Processing failed: {str(e)}"
        document.processing_notes = str(e)
        db.session.commit()
        return False

@app.route('/api/batch-status/<batch_id>')
@login_required
@limiter.limit("60 per minute")
def get_batch_status(batch_id):
    """Get processing status for a batch of documents."""
    try:
        # Get all documents in this batch for the current user
        documents = Document.query.filter_by(batch_id=batch_id, user_id=current_user.id).all()
        
        if not documents:
            return jsonify({'error': 'Batch not found'}), 404
        
        # Calculate batch statistics
        total_docs = len(documents)
        processed_docs = len([d for d in documents if d.processed])
        failed_docs = len([d for d in documents if d.processing_notes and 'failed' in d.processing_notes.lower()])
        
        # Get detailed status for each document
        document_statuses = []
        for doc in documents:
            status = 'completed' if doc.processed else 'processing'
            if doc.processing_notes and 'password' in doc.processing_notes.lower():
                status = 'password_required'
            elif doc.processing_notes and 'failed' in doc.processing_notes.lower():
                status = 'failed'
            
            document_statuses.append({
                'document_id': doc.id,
                'filename': doc.original_filename,
                'status': status,
                'processed': doc.processed,
                'document_type': doc.document_type,
                'page_count': doc.page_count,
                'processing_notes': doc.processing_notes,
                'upload_date': doc.upload_date.isoformat() if doc.upload_date else None
            })
        
        # Determine overall batch status
        if processed_docs == total_docs:
            batch_status = 'completed'
        elif processed_docs == 0:
            batch_status = 'processing'
        else:
            batch_status = 'partial'
            
        progress_percentage = (processed_docs / total_docs) * 100 if total_docs > 0 else 0
        
        return jsonify({
            'batch_id': batch_id,
            'status': batch_status,
            'progress': {
                'total': total_docs,
                'processed': processed_docs,
                'failed': failed_docs,
                'remaining': total_docs - processed_docs,
                'percentage': round(progress_percentage, 2)
            },
            'documents': document_statuses,
            'updated_at': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Failed to get batch status for {batch_id}: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/document/<int:document_id>')
def document_detail(document_id):
    """View document details and extracted text."""
    document = Document.query.get_or_404(document_id)
    sections = DocumentSection.query.filter_by(document_id=document_id).all()
    
    return render_template('document.html', document=document, sections=sections)

@app.route('/document/<int:document_id>/download-text-pdf')
@login_required
def download_text_pdf(document_id):
    """Generate and download a PDF with the extracted text for easy copy/paste."""
    try:
        document = Document.query.get_or_404(document_id)
        
        # Verify user owns the document
        if document.user_id != current_user.id:
            return jsonify({'error': 'Access denied'}), 403
        
        if not document.extracted_text:
            return jsonify({'error': 'No text available for download'}), 400
        
        # Create PDF in memory
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, 
                              rightMargin=72, leftMargin=72, 
                              topMargin=72, bottomMargin=18)
        
        # Get styles
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=16,
            spaceAfter=30,
            alignment=1  # Center alignment
        )
        
        body_style = ParagraphStyle(
            'CustomBody',
            parent=styles['Normal'],
            fontSize=10,
            leading=14,
            spaceAfter=12,
            leftIndent=0,
            rightIndent=0
        )
        
        # Build content
        content = []
        
        # Title
        title = f"Extracted Text - {document.original_filename or document.filename}"
        content.append(Paragraph(title, title_style))
        content.append(Spacer(1, 12))
        
        # Document info
        info_text = f"<b>Document:</b> {document.original_filename or document.filename}<br/>"
        info_text += f"<b>Uploaded:</b> {document.upload_date.strftime('%B %d, %Y')}<br/>"
        info_text += f"<b>Type:</b> {document.document_type or 'Unknown'}<br/>"
        info_text += f"<b>Pages:</b> {document.page_count or 'Unknown'}"
        
        content.append(Paragraph(info_text, styles['Normal']))
        content.append(Spacer(1, 20))
        
        # Add separator line
        content.append(Paragraph("_" * 80, styles['Normal']))
        content.append(Spacer(1, 20))
        
        # Process and add the extracted text
        text_lines = document.extracted_text.split('\n')
        for line in text_lines:
            # Clean up the line and handle special characters
            line = line.strip()
            if line:
                # Escape special characters for ReportLab
                line = line.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
                content.append(Paragraph(line, body_style))
            else:
                content.append(Spacer(1, 6))  # Add small space for empty lines
        
        # Build PDF
        doc.build(content)
        
        # Prepare response
        buffer.seek(0)
        filename = f"extracted_text_{document.original_filename or document.filename}"
        if not filename.endswith('.pdf'):
            filename = filename.rsplit('.', 1)[0] + '_text.pdf'
        
        return send_file(
            buffer,
            as_attachment=True,
            download_name=filename,
            mimetype='application/pdf'
        )
        
    except Exception as e:
        logger.error(f"Error generating text PDF for document {document_id}: {e}")
        return jsonify({'error': 'Failed to generate PDF'}), 500

@app.route('/chat/<int:document_id>')
@login_required
def chat_interface(document_id):
    """Chat interface for document interaction."""
    document = Document.query.get_or_404(document_id)
    
    # Get or create chat session
    chat_session = ChatSession.query.filter_by(document_id=document_id, user_id=current_user.id).first()
    if not chat_session:
        chat_session = ChatSession(document_id=document_id, user_id=current_user.id)
        db.session.add(chat_session)
        db.session.commit()
    
    # Get chat messages
    messages = ChatMessage.query.filter_by(session_id=chat_session.id).order_by(ChatMessage.timestamp).all()
    
    return render_template('chat.html', document=document, chat_session=chat_session, messages=messages)

@app.route('/api/chat/<int:document_id>', methods=['POST'])
@csrf.exempt
@limiter.limit("30 per minute")
@login_required
@validate_document_access
@json_required
def chat_message(document_id):
    """Handle chat messages and AI responses."""
    log_request()
    
    try:
        document = g.document
        
        if not document.processed:
            return api_error("DOCUMENT_NOT_READY", "Document is still being processed", 400)
        
        data = request.get_json() or {}
        
        # Validate request data
        try:
            validated_data = validate_request(ChatMessageSchema, data)
        except Exception as e:
            return validation_error(str(e))
        
        user_message = validated_data['message']
        
        # Get or create chat session
        chat_session = ChatSession.query.filter_by(document_id=document_id, user_id=current_user.id).first()
        if not chat_session:
            chat_session = ChatSession()
            chat_session.document_id = document_id
            chat_session.user_id = current_user.id
            chat_session.title = f"Chat about {document.filename}"
            db.session.add(chat_session)
            db.session.commit()
        
        # Save user message
        user_msg = ChatMessage()
        user_msg.session_id = chat_session.id
        user_msg.message_type = 'user'
        user_msg.content = user_message
        user_msg.timestamp = datetime.utcnow()
        db.session.add(user_msg)
        db.session.commit()
        
        # Get conversation history (limit to avoid token overload)
        from ai_service import answer_document_question
        conversation_history = ChatMessage.query.filter_by(
            session_id=chat_session.id
        ).order_by(ChatMessage.timestamp.desc()).limit(6).all()
        
        # Generate AI response with proper conversation history format
        history_for_ai = []
        for msg in reversed(conversation_history):
            if msg.id != user_msg.id:  # Don't include the message we just added
                history_for_ai.append({
                    'content': msg.content,
                    'is_user': msg.message_type == 'user'
                })
        
        try:
            ai_response = answer_document_question(
                document.extracted_text,
                user_message,
                list(reversed(history_for_ai))  # Reverse to get chronological order
            )
        except Exception as ai_error:
            return openai_error(ai_error)
        
        # Save AI response
        ai_msg = ChatMessage()
        ai_msg.session_id = chat_session.id
        ai_msg.message_type = 'assistant'
        ai_msg.content = ai_response
        ai_msg.timestamp = datetime.utcnow()
        db.session.add(ai_msg)
        db.session.commit()
        
        return api_success({
            'user_message': user_message,
            'ai_response': ai_response,
            'timestamp': ai_msg.timestamp.isoformat()
        })
        
    except Exception as e:
        logging.error(f"Chat error: {e}")
        return server_error(f'Chat error: {str(e)}')

@app.route('/api/document/<int:document_id>/status')
@login_required
def check_document_status(document_id):
    """Check document processing status."""
    try:
        document = Document.query.filter_by(id=document_id, user_id=current_user.id).first_or_404()
        
        status_info = {
            'document_id': document.id,
            'processed': document.processed,
            'filename': document.original_filename or document.filename,
            'upload_date': document.upload_date.isoformat() if document.upload_date else None,
            'page_count': document.page_count,
            'document_type': document.document_type,
            'has_text': bool(document.extracted_text),
            'text_length': len(document.extracted_text) if document.extracted_text else 0,
            'processing_time': None
        }
        
        # Calculate processing time if available
        if document.processed and document.upload_date:
            # In a real app, you'd track processing completion time
            # For now, estimate based on upload time
            status_info['estimated_processing_time'] = '2-5 minutes'
        
        return jsonify(status_info)
        
    except Exception as e:
        logger.error(f"Status check error: {e}")
        return jsonify({'error': 'Failed to check document status'}), 500

@app.route('/api/save-section/<int:document_id>', methods=['POST'])
@login_required
def save_extracted_section(document_id):
    """Save an extracted section to the database."""
    try:
        document = Document.query.filter_by(id=document_id, user_id=current_user.id).first_or_404()
        
        data = request.get_json()
        title = data.get('title', '').strip()
        content = data.get('content', '').strip()
        section_type = data.get('section_type', 'extracted').strip()
        
        if not title or not content:
            return jsonify({'error': 'Title and content are required'}), 400
        
        # Create new section
        section = DocumentSection(
            document_id=document_id,
            title=title,
            content=content,
            section_type=section_type,
            saved=True
        )
        
        db.session.add(section)
        db.session.commit()
        
        logger.info(f"Saved extracted section '{title}' for document {document_id}")
        
        return jsonify({
            'success': True,
            'section_id': section.id,
            'message': 'Section saved successfully'
        })
        
    except Exception as e:
        logger.error(f"Save section error: {e}")
        return jsonify({'error': 'Failed to save section'}), 500

@app.route('/api/update-extracted-field/<int:document_id>', methods=['POST'])
@login_required
def update_extracted_field(document_id):
    """Update a corrected extracted field value."""
    try:
        document = Document.query.filter_by(id=document_id, user_id=current_user.id).first_or_404()
        
        data = request.get_json()
        field_id = data.get('field_id')
        new_value = data.get('new_value', '').strip()
        original_value = data.get('original_value', '')
        field_name = data.get('field_name', '')
        confidence = data.get('confidence', 0)
        
        if not field_id or not new_value:
            return jsonify({'error': 'Field ID and new value are required'}), 400
        
        # Log the correction for potential model retraining
        logger.info(f"User correction - Document {document_id}, Field: {field_name}, "
                   f"Original: '{original_value}' -> New: '{new_value}', "
                   f"Original confidence: {confidence}%")
        
        # In a real implementation, you might store corrections in a separate table
        # For now, we'll just acknowledge the update
        
        return jsonify({
            'success': True,
            'message': 'Field updated successfully',
            'corrected_value': new_value
        })
        
    except Exception as e:
        logger.error(f"Update field error: {e}")
        return jsonify({'error': 'Failed to update field'}), 500

@app.route('/api/extract-section/<int:document_id>', methods=['POST'])
@limiter.limit("20 per minute")
def extract_section(document_id):
    """Extract specific sections based on user query."""
    try:
        document = Document.query.get_or_404(document_id)
        
        if not document.processed:
            return jsonify({'error': 'Document is still being processed'}), 400
        
        data = request.get_json()
        query = data.get('query', '').strip()
        
        if not query:
            return jsonify({'error': 'Query cannot be empty'}), 400
        
        # Extract sections using AI
        result = extract_section_by_query(document.extracted_text, query)
        
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Section extraction error: {e}")
        return jsonify({'error': f'Section extraction error: {str(e)}'}), 500

@app.route('/api/save-section/<int:document_id>', methods=['POST'])
def save_section(document_id):
    """Save an extracted section."""
    try:
        document = Document.query.get_or_404(document_id)
        
        data = request.get_json()
        title = data.get('title', '').strip()
        content = data.get('content', '').strip()
        section_type = data.get('section_type', 'extracted')
        
        if not title or not content:
            return jsonify({'error': 'Title and content are required'}), 400
        
        # Create new section
        section = DocumentSection()
        section.document_id = document_id
        section.section_title = title
        section.content = content
        section.section_type = section_type
        section.extracted = True
        db.session.add(section)
        db.session.commit()
        
        return jsonify({
            'message': 'Section saved successfully',
            'section_id': section.id
        })
        
    except Exception as e:
        logger.error(f"Save section error: {e}")
        return jsonify({'error': f'Save section error: {str(e)}'}), 500

@app.route('/api/search/<int:document_id>')
def search_document(document_id):
    """Search within document content."""
    try:
        document = Document.query.get_or_404(document_id)
        
        if not document.processed:
            return jsonify({'error': 'Document is still being processed'}), 400
        
        query = request.args.get('q', '').strip()
        
        if not query:
            return jsonify({'error': 'Search query is required'}), 400
        
        # Simple text search (can be enhanced with full-text search)
        text = document.extracted_text.lower()
        query_lower = query.lower()
        
        # Find all occurrences
        results = []
        start = 0
        while True:
            pos = text.find(query_lower, start)
            if pos == -1:
                break
            
            # Get context around the match
            context_start = max(0, pos - 100)
            context_end = min(len(text), pos + len(query) + 100)
            context = document.extracted_text[context_start:context_end]
            
            results.append({
                'position': pos,
                'context': context,
                'highlight_start': pos - context_start,
                'highlight_end': pos - context_start + len(query)
            })
            
            start = pos + 1
        
        return jsonify({
            'query': query,
            'results': results,
            'total_matches': len(results)
        })
        
    except Exception as e:
        logger.error(f"Search error: {e}")
        return jsonify({'error': f'Search error: {str(e)}'}), 500


@app.route('/api/find-lender-requirements/<int:document_id>', methods=['POST'])
@csrf.exempt
@limiter.limit("20 per minute")
@login_required
@validate_document_access
@json_required
def find_lender_requirements(document_id):
    """Analyze document and determine package requirements workflow."""
    log_request()
    
    try:
        document = g.document
        
        if not document.processed:
            return api_error("DOCUMENT_NOT_READY", "Document is still being processed", 400)
        
        if not document.extracted_text:
            return api_error("NO_TEXT", "No text found in document", 400)
        
        # Use loan package service for comprehensive analysis
        from loan_package_service import LoanPackageService
        service = LoanPackageService()
        
        try:
            analysis = service.analyze_document_requirements(document)
        except Exception as service_error:
            return openai_error(service_error)
        
        # Format requirements for display
        formatted_requirements = []
        if analysis.get('detected_requirements'):
            # Group requirements by priority
            high_priority = []
            medium_priority = []
            low_priority = []
            
            for req in analysis['detected_requirements'][:20]:  # Limit to 20 to avoid DB issues
                priority = req.get('priority', 'low')
                req_text = req.get('requirement_text', '')
                if priority == 'high':
                    high_priority.append(req_text)
                elif priority == 'medium':
                    medium_priority.append(req_text)
                else:
                    low_priority.append(req_text)
            
            if high_priority:
                formatted_requirements.append({
                    'title': 'High Priority Requirements',
                    'items': high_priority[:5],  # Limit items
                    'pages': [1, 2, 3]
                })
            if medium_priority:
                formatted_requirements.append({
                    'title': 'Medium Priority Requirements',
                    'items': medium_priority[:5],
                    'pages': [1, 2, 3, 4]
                })
            if low_priority:
                formatted_requirements.append({
                    'title': 'Additional Requirements',
                    'items': low_priority[:5],
                    'pages': [1, 2, 3, 4, 5]
                })
        
        return api_success({
            'package_type': analysis.get('package_type', 'unknown'),
            'confidence': analysis.get('confidence', 0),
            'reasoning': analysis.get('reasoning', 'Analysis complete'),
            'lender_name': analysis.get('lender_name', 'Unknown Lender'),
            'buyer_name': analysis.get('buyer_name', 'Unknown Buyer'),
            'suggested_pages': analysis.get('suggested_pages', []),
            'requirements': formatted_requirements,
            'summary': f"Found {len(analysis.get('detected_requirements', []))} requirements in document",
            'total_requirements': len(analysis.get('detected_requirements', [])),
            'document_pages': document.page_count
        })
        
    except Exception as e:
        logging.error(f"Find lender requirements error: {e}", exc_info=True)
        return server_error('Unable to analyze document requirements. Please try again.')

@app.route('/api/get-page-previews/<int:document_id>', methods=['POST'])
@login_required
def get_page_previews(document_id):
    """Get preview images of specific pages from the original document."""
    try:
        document = Document.query.filter_by(id=document_id, user_id=current_user.id).first_or_404()
        
        data = request.get_json()
        page_numbers = data.get('pages', [])
        
        if not page_numbers:
            return jsonify({'error': 'No page numbers provided'}), 400
        
        from loan_package_service import LoanPackageService
        service = LoanPackageService()
        
        previews = service.get_page_previews(document, page_numbers)
        
        return jsonify({
            'previews': previews,
            'total_pages': len(previews),
            'document_name': document.original_filename
        })
        
    except Exception as e:
        logger.error(f"Page preview error: {e}")
        return jsonify({'error': f'Page preview error: {str(e)}'}), 500

@app.route('/api/create-loan-package/<int:document_id>', methods=['POST'])
@csrf.exempt
@limiter.limit("10 per minute")
@login_required
@validate_document_access
@json_required
def create_loan_package(document_id):
    """Create a new loan package from selected pages."""
    log_request()
    
    try:
        document = g.document
        
        data = request.get_json()
        selected_pages = data.get('selected_pages', [])
        package_name = data.get('package_name', 'Loan Package')
        lender_name = data.get('lender_name', 'Unknown Lender')
        buyer_name = data.get('buyer_name', 'Unknown Buyer')
        
        if not selected_pages:
            return validation_error("No pages selected")
        
        from loan_package_service import LoanPackageService
        service = LoanPackageService()
        
        result = service.create_loan_package(
            document, selected_pages, package_name, lender_name, buyer_name
        )
        
        if result['success']:
            return api_success({
                'message': 'Loan package created successfully',
                'package_id': result['package_id'],
                'filename': result['filename'],
                'lender_name': result['lender_name'],
                'buyer_name': result['buyer_name'],
                'pages_included': result['pages_included']
            })
        else:
            return api_error("PACKAGE_CREATION_FAILED", result['error'], 500)
        
    except Exception as e:
        logging.error(f"Create loan package error: {e}")
        return server_error(f'Create loan package error: {str(e)}')

@app.route('/completed-packages')
@login_required
def completed_packages_page():
    """Display completed loan packages organized by lender and buyer."""
    try:
        from loan_package_service import LoanPackageService
        service = LoanPackageService()
        
        packages = service.get_completed_packages(current_user.id)
        
        return render_template('completed_packages.html', packages=packages, user=current_user)
        
    except Exception as e:
        logger.error(f"Completed packages page error: {e}")
        flash('Error loading completed packages', 'error')
        return redirect(url_for('dashboard'))

@app.route('/download-package/<int:package_id>')
@login_required
def download_package(package_id):
    """Download a completed loan package."""
    try:
        package = ExtractionPackage.query.filter_by(id=package_id, user_id=current_user.id).first_or_404()
        
        if not os.path.exists(package.generated_file_path):
            flash('Package file not found', 'error')
            return redirect(url_for('completed_packages_page'))
        
        from flask import send_file
        return send_file(
            package.generated_file_path,
            as_attachment=True,
            download_name=f"{package.package_name}.pdf"
        )
        
    except Exception as e:
        logger.error(f"Package download error: {e}")
        flash('Error downloading package', 'error')
        return redirect(url_for('completed_packages_page'))

@app.route('/api/extract-requirement-pages/<int:document_id>', methods=['POST'])
@csrf.exempt
@limiter.limit("10 per minute")
@login_required
@validate_document_access
def confirm_extraction_plan(document_id):
    """Analyze document to find lender requirements and show what pages will be extracted."""
    log_request()
    
    try:
        document = g.document
        
        if not document.processed:
            return api_error("DOCUMENT_NOT_READY", "Document is still being processed", 400)
        
        # Use the new two-phase extraction to find requirements throughout the document
        from requirement_extraction_service import extract_comprehensive_requirements
        
        requirements_result = extract_comprehensive_requirements(document.extracted_text)
        
        if not requirements_result.get('found_requirements'):
            return api_error("NO_REQUIREMENTS_FOUND", 
                           "No lender requirements found in this document", 404)
        
        requirements = requirements_result.get('requirements', [])
        
        # Prepare extraction plan summary
        total_pages = set()
        requirement_summary = []
        
        for req in requirements:
            requirement_text = req.get('requirement', req.get('requirement_text', ''))
            page_numbers = req.get('pages', [])
            
            total_pages.update(page_numbers)
            requirement_summary.append({
                'requirement': requirement_text[:100] + '...' if len(requirement_text) > 100 else requirement_text,
                'pages': page_numbers,
                'page_count': len(page_numbers)
            })
        
        # Store the requirements data globally for the next step
        global lender_requirements_cache
        lender_requirements_cache = {
            document_id: requirements
        }
        
        return api_success({
            'extraction_plan': {
                'total_requirements': len(requirements),
                'total_pages': len(total_pages),
                'page_numbers': sorted(total_pages),
                'requirements': requirement_summary,
                'document_name': document.original_filename
            }
        })
        
    except Exception as e:
        logging.error(f"Extraction plan error: {e}")
        return server_error(f'Failed to create extraction plan: {str(e)}')


@app.route('/api/execute-extraction/<int:document_id>', methods=['POST'])
@csrf.exempt
@limiter.limit("10 per minute")
@login_required
@validate_document_access
def execute_extraction(document_id):
    """Execute the extraction after user confirmation."""
    log_request()
    
    try:
        document = g.document
        
        if not document.processed:
            return api_error("DOCUMENT_NOT_READY", "Document is still being processed", 400)
        
        # Get requirements from cache (set in the previous step)
        global lender_requirements_cache
        requirements = lender_requirements_cache.get(document_id, [])
        
        if not requirements:
            return validation_error("No requirements data available - please restart the process")
        
        # Extract pages containing the requirements
        extracted_pages = []
        pages_text = document.extracted_text.split('--- Page ')
        document_sections = []
        
        for req in requirements:
            for page_num in req.get('pages', []):
                try:
                    # Find the page content
                    page_content = None
                    for page_text in pages_text:
                        if page_text.strip().startswith(f"{page_num} ---"):
                            page_content = f"--- Page {page_text}"
                            break
                    
                    if page_content:
                        # Create a section for this page
                        section = DocumentSection()
                        section.document_id = document_id
                        section.section_title = f"Lender Requirements - Page {page_num}"
                        section.content = page_content
                        section.section_type = 'lender_requirements'
                        section.extracted = True
                        section.created_date = datetime.utcnow()
                        db.session.add(section)
                        document_sections.append(section)
                        extracted_pages.append(page_num)
                except Exception as page_error:
                    logger.warning(f"Failed to extract page {page_num}: {page_error}")
                    continue
        
        try:
            db.session.commit()
        except Exception as db_error:
            db.session.rollback()
            logging.error(f"Database error during extraction: {db_error}")
            return server_error("Failed to save extracted sections. Please try again.")
        
        # Generate PDF from extracted pages
        pdf_filename = None
        if document_sections:
            try:
                # Create PDF from extracted content
                pdf_bytes = create_requirements_pdf(document_sections, document.original_filename)
                
                # Save PDF file
                pdf_filename = f"requirements_{document.original_filename}_{int(time.time())}.pdf"
                pdf_path = save_pdf_file(pdf_bytes, pdf_filename)
                
                logging.info(f"Generated requirements PDF: {pdf_filename}")
                
            except Exception as pdf_error:
                logging.error(f"Failed to generate PDF: {pdf_error}")
                # Continue without PDF generation
        
        # Clear cache after successful extraction
        if document_id in lender_requirements_cache:
            del lender_requirements_cache[document_id]
        
        return api_success({
            'message': 'Pages extracted successfully',
            'pages_extracted': len(set(extracted_pages)),
            'page_numbers': sorted(set(extracted_pages)),
            'pdf_filename': pdf_filename
        })
        
    except Exception as e:
        db.session.rollback()
        logging.error(f"Execute extraction error: {e}")
        return server_error(f'Execute extraction error: {str(e)}')


@app.route('/api/export-sections/<int:document_id>/<export_format>')
@csrf.exempt
@limiter.limit("20 per hour")
@login_required
@validate_document_access
def export_document_sections(document_id, export_format):
    """Export document sections in various formats (pdf, csv, json)."""
    log_request()
    
    try:
        document = g.document
        
        # Get all sections for this document
        sections = DocumentSection.query.filter_by(document_id=document_id).all()
        
        if not sections:
            return validation_error("No sections available to export")
        
        # Validate export format
        if export_format not in ['pdf', 'csv', 'json']:
            return validation_error("Invalid export format. Use pdf, csv, or json")
        
        document_info = {
            'name': document.original_filename,
            'id': document_id
        }
        
        # Generate export content based on format
        if export_format == 'pdf':
            content = exporter.export_sections_to_pdf(sections, document.original_filename, "sections")
            mimetype = 'application/pdf'
        elif export_format == 'csv':
            content = exporter.export_sections_to_csv(sections, "sections")
            mimetype = 'text/csv'
        else:  # json
            content = exporter.export_sections_to_json(sections, document_info, "sections")
            mimetype = 'application/json'
        
        filename = exporter.get_export_filename(document.original_filename, "sections", export_format)
        
        # Create BytesIO buffer
        buffer = io.BytesIO(content.encode() if isinstance(content, str) else content)
        
        return send_file(
            buffer,
            as_attachment=True,
            download_name=filename,
            mimetype=mimetype
        )
        
    except Exception as e:
        logging.error(f"Export sections error: {e}")
        return server_error(f'Failed to export sections: {str(e)}')


@app.route('/api/export-requirements/<int:document_id>/<export_format>')
@csrf.exempt
@limiter.limit("20 per hour")
@login_required
@validate_document_access
def export_document_requirements(document_id, export_format):
    """Export lender requirements in various formats (pdf, csv, json)."""
    log_request()
    
    try:
        document = g.document
        
        # Get all requirements for this document
        requirements = LenderRequirement.query.filter_by(document_id=document_id).all()
        
        if not requirements:
            return validation_error("No requirements available to export")
        
        # Validate export format
        if export_format not in ['pdf', 'csv', 'json']:
            return validation_error("Invalid export format. Use pdf, csv, or json")
        
        document_info = {
            'name': document.original_filename,
            'id': document_id
        }
        
        # Generate export content based on format
        if export_format == 'pdf':
            content = exporter.export_sections_to_pdf(requirements, document.original_filename, "requirements")
            mimetype = 'application/pdf'
        elif export_format == 'csv':
            content = exporter.export_sections_to_csv(requirements, "requirements")
            mimetype = 'text/csv'
        else:  # json
            content = exporter.export_sections_to_json(requirements, document_info, "requirements")
            mimetype = 'application/json'
        
        filename = exporter.get_export_filename(document.original_filename, "requirements", export_format)
        
        # Create BytesIO buffer
        buffer = io.BytesIO(content.encode() if isinstance(content, str) else content)
        
        return send_file(
            buffer,
            as_attachment=True,
            download_name=filename,
            mimetype=mimetype
        )
        
    except Exception as e:
        logging.error(f"Export requirements error: {e}")
        return server_error(f'Failed to export requirements: {str(e)}')


@app.route('/api/export-combined/<int:document_id>/<export_format>')
@csrf.exempt
@limiter.limit("15 per hour")
@login_required
@validate_document_access
def export_combined(document_id, export_format):
    """Export both sections and requirements in a combined format."""
    log_request()
    
    try:
        document = g.document
        
        # Get both sections and requirements
        sections = DocumentSection.query.filter_by(document_id=document_id).all()
        requirements = LenderRequirement.query.filter_by(document_id=document_id).all()
        
        if not sections and not requirements:
            return validation_error("No content available to export")
        
        # Validate export format
        if export_format not in ['pdf', 'json']:
            return validation_error("Combined export only supports pdf and json formats")
        
        document_info = {
            'name': document.original_filename,
            'id': document_id
        }
        
        combined_data = {
            'sections': sections,
            'requirements': requirements
        }
        
        # Generate export content based on format
        if export_format == 'pdf':
            content = exporter.export_sections_to_pdf(combined_data, document.original_filename, "combined")
            mimetype = 'application/pdf'
        else:  # json
            export_data = {
                'export_metadata': {
                    'export_type': 'combined',
                    'generated_at': datetime.now().isoformat(),
                    'document_name': document.original_filename,
                    'document_id': document_id,
                    'sections_count': len(sections),
                    'requirements_count': len(requirements)
                },
                'sections': [
                    {
                        'title': s.title,
                        'content': s.content,
                        'type': s.section_type,
                        'created_at': s.created_date.isoformat()
                    } for s in sections
                ],
                'requirements': [
                    {
                        'id': r.id,
                        'content': r.requirement_text,
                        'pages': r.pages_found,
                        'type': r.requirement_type,
                        'created_at': r.created_date.isoformat()
                    } for r in requirements
                ]
            }
            content = json.dumps(export_data, indent=2)
            mimetype = 'application/json'
        
        filename = exporter.get_export_filename(document.original_filename, "combined", export_format)
        
        # Create BytesIO buffer
        buffer = io.BytesIO(content.encode() if isinstance(content, str) else content)
        
        return send_file(
            buffer,
            as_attachment=True,
            download_name=filename,
            mimetype=mimetype
        )
        
    except Exception as e:
        logging.error(f"Export combined error: {e}")
        return server_error(f'Failed to export combined data: {str(e)}')


@app.route('/api/bulk-export/<export_type>/<export_format>', methods=['POST'])
@csrf.exempt
@limiter.limit("10 per hour")  
@login_required
def bulk_export_user_data(export_type, export_format):
    """Export all user's documents data in bulk."""
    log_request()
    
    try:
        user_id = current_user.id
        
        # Validate export type and format
        valid_types = ['all', 'sections', 'requirements']
        valid_formats = ['pdf', 'json', 'csv']
        
        if export_type not in valid_types:
            return validation_error(f"Invalid export type. Use: {', '.join(valid_types)}")
        
        if export_format not in valid_formats:
            return validation_error(f"Invalid format. Use: {', '.join(valid_formats)}")
        
        # Get all user's documents
        documents = Document.query.filter_by(user_id=user_id, processed=True).all()
        
        if not documents:
            return validation_error("No processed documents available for export")
        
        # Collect data based on export type
        bulk_data = {
            'export_metadata': {
                'export_type': f'bulk_{export_type}',
                'generated_at': datetime.now().isoformat(),
                'user_id': user_id,
                'total_documents': len(documents),
                'document_names': [doc.original_filename for doc in documents]
            }
        }
        
        if export_type == 'all' or export_type == 'sections':
            # Get all sections from all documents
            sections = []
            for doc in documents:
                doc_sections = DocumentSection.query.filter_by(document_id=doc.id).all()
                sections.extend(doc_sections)
            
            bulk_data['sections'] = [
                {
                    'document_name': next(d.original_filename for d in documents if d.id == s.document_id),
                    'title': s.title,
                    'content': s.content,
                    'type': s.section_type,
                    'created_at': s.created_date.isoformat()
                } for s in sections
            ]
        
        if export_type == 'all' or export_type == 'requirements':
            # Get all requirements from all documents
            requirements = []
            for doc in documents:
                doc_requirements = LenderRequirement.query.filter_by(document_id=doc.id).all()
                requirements.extend(doc_requirements)
            
            bulk_data['requirements'] = [
                {
                    'document_name': next(d.original_filename for d in documents if d.id == r.document_id),
                    'id': r.id,
                    'content': r.requirement_text,
                    'pages': r.pages_found,
                    'type': r.requirement_type,
                    'created_at': r.created_date.isoformat()
                } for r in requirements
            ]
        
        # Generate content based on format
        if export_format == 'json':
            content = json.dumps(bulk_data, indent=2)
            mimetype = 'application/json'
        elif export_format == 'csv':
            # Generate CSV for the requested type
            output = io.StringIO()
            writer = csv.writer(output)
            
            if export_type == 'sections' or (export_type == 'all' and 'sections' in bulk_data):
                writer.writerow(['Document', 'Section Title', 'Content', 'Type', 'Created Date'])
                for section in bulk_data.get('sections', []):
                    writer.writerow([
                        section['document_name'],
                        section['title'],
                        section['content'],
                        section['type'],
                        section['created_at']
                    ])
            elif export_type == 'requirements' or (export_type == 'all' and 'requirements' in bulk_data):
                writer.writerow(['Document', 'Requirement ID', 'Content', 'Pages', 'Type', 'Created Date'])
                for req in bulk_data.get('requirements', []):
                    writer.writerow([
                        req['document_name'],
                        req['id'],
                        req['content'],
                        req['pages'],
                        req['type'],
                        req['created_at']
                    ])
            
            content = output.getvalue()
            output.close()
            mimetype = 'text/csv'
        else:  # pdf
            # For PDF, create a comprehensive report
            all_sections = bulk_data.get('sections', [])
            all_requirements = bulk_data.get('requirements', [])
            
            combined_data = {
                'sections': all_sections,
                'requirements': all_requirements
            }
            
            content = exporter.export_sections_to_pdf(
                combined_data, 
                f"Bulk Export - {len(documents)} Documents", 
                "combined"
            )
            mimetype = 'application/pdf'
        
        # Generate filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"bulk_{export_type}_export_{timestamp}.{export_format}"
        
        # Create BytesIO buffer
        buffer = io.BytesIO(content.encode() if isinstance(content, str) else content)
        
        return send_file(
            buffer,
            as_attachment=True,
            download_name=filename,
            mimetype=mimetype
        )
        
    except Exception as e:
        logging.error(f"Bulk export error: {e}")
        return server_error(f'Failed to generate bulk export: {str(e)}')


def parse_lender_requirements(document_text, ai_response):
    """Parse AI response to extract structured lender requirements with flexible pattern matching."""
    import re
    
    # Look for various requirement patterns in the document text
    requirements = []
    
    # Split document into first few pages for analysis (where requirements typically appear)
    first_pages_text = ""
    pages = document_text.split('--- Page ')
    for i, page in enumerate(pages[:5]):  # Check first 5 pages
        first_pages_text += page
    
    # Multiple patterns to catch different requirement formats
    requirement_patterns = [
        r'(?:LENDER\s+)?REQUIREMENTS?(?:\s+FOR\s+\w+)?[:\s]*\n(.*?)(?=\n\n|\n[A-Z]{2,}|--- Page|\Z)',
        r'HOW\s+TO\s+CLOSE(?:\s+A)?\s+LOAN(?:\s+FOR\s+\w+)?[:\s]*\n(.*?)(?=\n\n|\n[A-Z]{2,}|--- Page|\Z)',
        r'(?:CONDITIONS?|NEXT\s+STEPS?|TO-?DO)[:\s]*\n(.*?)(?=\n\n|\n[A-Z]{2,}|--- Page|\Z)',
        r'PRIOR\s+TO\s+DOCS?[:\s]*\n(.*?)(?=\n\n|\n[A-Z]{2,}|--- Page|\Z)',
        r'(?:CLOSING|SETTLEMENT)\s+(?:PROCEDURES?|INSTRUCTIONS?)[:\s]*\n(.*?)(?=\n\n|\n[A-Z]{2,}|--- Page|\Z)'
    ]
    
    # Extract requirements using patterns
    for pattern in requirement_patterns:
        matches = re.findall(pattern, first_pages_text, re.IGNORECASE | re.DOTALL)
        for match in matches:
            # Find numbered items within the match
            numbered_items = re.findall(r'(\d+\.\s*[^\n]+(?:\n(?!\d+\.)[^\n]*)*)', match)
            for item in numbered_items:
                if len(item.strip()) > 20:  # Filter out very short items
                    requirements.append({
                        'text': item.strip(),
                        'type': 'structured_requirement',
                        'section': 'Document Analysis',
                        'page': 'Early Pages'
                    })
    
    # If no structured requirements found, parse the AI response
    if not requirements and ai_response:
        # Look for bullet points, numbered lists, or action items in AI response
        lines = ai_response.split('\n')
        current_item = []
        
        for line in lines:
            line = line.strip()
            # Check for various list indicators
            if line and (line.startswith('-') or line.startswith('•') or 
                        line.startswith('*') or re.match(r'^\d+\.', line) or
                        line.startswith('✓') or line.startswith('□')):
                
                if current_item:
                    item_text = ' '.join(current_item)
                    if len(item_text) > 15:  # Filter meaningful content
                        requirements.append({
                            'text': item_text,
                            'type': 'ai_identified',
                            'section': 'AI Analysis',
                            'page': 'Multiple'
                        })
                current_item = [line]
            elif line and current_item and not line.isupper():  # Continue multi-line items
                current_item.append(line)
            elif line.isupper() and current_item:  # New section starts
                break
        
        # Add the last item
        if current_item:
            item_text = ' '.join(current_item)
            if len(item_text) > 15:
                requirements.append({
                    'text': item_text,
                    'type': 'ai_identified',
                    'section': 'AI Analysis',
                    'page': 'Multiple'
                })
    
    # If still no requirements, look for any actionable text in the document
    if not requirements:
        action_words = ['must', 'required', 'need', 'obtain', 'provide', 'submit', 'complete', 'ensure', 'verify']
        sentences = re.split(r'[.!?]+', first_pages_text)
        
        for sentence in sentences:
            sentence = sentence.strip()
            if any(word in sentence.lower() for word in action_words) and len(sentence) > 30:
                requirements.append({
                    'text': sentence,
                    'type': 'action_item',
                    'section': 'Document Scan',
                    'page': 'Early Pages'
                })
    
    return requirements
    
    # Look for different requirement categories
    categories = {
        'Purchase': ['purchase', 'buy', 'buying'],
        'Refinance': ['refinance', 'refi'],
        'Standalone': ['standalone', 'separate']
    }
    
    for category, keywords in categories.items():
        # Check if this category is mentioned in the AI response
        if any(keyword in ai_response.lower() for keyword in keywords):
            # Find pages that contain this category
            category_pages = []
            items = []
            
            for page_text in pages:
                if page_text.strip():
                    page_num_match = re.match(r'(\d+) ---', page_text)
                    if page_num_match:
                        page_num = int(page_num_match.group(1))
                        
                        # Check if this page contains the category
                        if any(keyword in page_text.lower() for keyword in keywords):
                            category_pages.append(page_num)
                            
                            # Extract items from this page
                            lines = page_text.split('\n')
                            for line in lines:
                                if any(term in line.lower() for term in ['lender', 'signed', 'required', 'disclosure', 'note', 'deed', 'insurance']):
                                    clean_line = line.strip()
                                    if clean_line and len(clean_line) > 10:
                                        items.append(clean_line)
            
            if category_pages:
                requirements.append({
                    'title': f'{category} Requirements',
                    'pages': category_pages,
                    'items': items[:10]  # Limit to first 10 items
                })
    
    return requirements

@app.route('/download-pdf/<filename>')
def download_pdf(filename):
    """Download generated PDF file."""
    try:
        from flask import send_file
        
        # Security checks
        if not filename.endswith('.pdf'):
            logger.warning(f"Invalid file type requested: {filename}")
            return jsonify({'error': 'Invalid file type'}), 400
            
        # Prevent directory traversal attacks
        if '..' in filename or '/' in filename or '\\' in filename:
            logger.warning(f"Directory traversal attempt: {filename}")
            return jsonify({'error': 'Invalid filename'}), 400
            
        # Check if file exists
        filepath = os.path.join('uploads', filename)
        if not os.path.exists(filepath):
            logger.warning(f"File not found: {filename}")
            return jsonify({'error': 'File not found'}), 404
            
        logger.info(f"Serving PDF download: {filename}")
        return send_file(filepath, as_attachment=True, download_name=filename)
        
    except Exception as e:
        logger.error(f"Download PDF error: {e}")
        return jsonify({'error': f'Download error: {str(e)}'}), 500

# New API endpoints for enhanced UI features with Google Vision integration

@app.route('/api/document/<int:document_id>/stats')
def document_stats(document_id):
    """Get document statistics for modern UI."""
    try:
        document = Document.query.get_or_404(document_id)
        
        word_count = 0
        if document.extracted_text:
            word_count = len(document.extracted_text.split())
        
        return jsonify({
            'word_count': word_count,
            'character_count': len(document.extracted_text or ''),
            'page_count': document.page_count or 0,
            'document_type': document.document_type or 'unknown'
        })
    except Exception as e:
        logger.error(f"Error getting document stats: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/document/<int:document_id>/summary')
def document_summary(document_id):
    """Generate AI summary for document."""
    try:
        document = Document.query.get_or_404(document_id)
        
        if not document.extracted_text:
            return jsonify({'error': 'No text available for analysis'}), 400
        
        # Generate summary using AI
        from ai_service import summarize_document
        summary_result = summarize_document(document.extracted_text)
        
        return jsonify({
            'summary': summary_result.get('summary', 'Summary not available'),
            'document_type': summary_result.get('document_type', document.document_type or 'unknown'),
            'confidence': summary_result.get('confidence', 0.5)
        })
    except Exception as e:
        logger.error(f"Error generating summary: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/document/<int:document_id>/insights')
def document_insights(document_id):
    """Get AI-powered insights for document."""
    try:
        document = Document.query.get_or_404(document_id)
        
        if not document.extracted_text:
            return jsonify({'error': 'No text available for analysis'}), 400
        
        # Generate insights using AI
        from ai_service import generate_document_insights
        insights = generate_document_insights(document.extracted_text)
        
        return jsonify({
            'key_points': insights.get('key_points', []),
            'issues': insights.get('issues', []),
            'analysis': insights.get('analysis', ''),
            'confidence': insights.get('confidence', 0.5)
        })
    except Exception as e:
        logger.error(f"Error generating insights: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/document/<int:document_id>/keywords')
def document_keywords(document_id):
    """Extract keywords and entities from document."""
    try:
        document = Document.query.get_or_404(document_id)
        
        if not document.extracted_text:
            return jsonify({'error': 'No text available for analysis'}), 400
        
        # Extract keywords using AI
        from ai_service import extract_keywords_and_entities  
        keyword_data = extract_keywords_and_entities(document.extracted_text)
        
        return jsonify({
            'keywords': keyword_data.get('keywords', []),
            'entities': keyword_data.get('entities', []),
            'confidence': keyword_data.get('confidence', 0.5)
        })
    except Exception as e:
        logger.error(f"Error extracting keywords: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/document/<int:document_id>/analyze-advanced')
def analyze_document_advanced(document_id):
    """Advanced document analysis using Google Vision API."""
    try:
        document = Document.query.get_or_404(document_id)
        
        if not document.file_path or not os.path.exists(document.file_path):
            return jsonify({'error': 'Document file not found'}), 404
        
        # Use Google Vision for advanced analysis
        from pdf2image import convert_from_path
        images = convert_from_path(document.file_path, dpi=200, first_page=1, last_page=1)
        
        if not images:
            return jsonify({'error': 'Could not convert PDF to image'}), 400
        
        # Convert first page to bytes for Vision API
        import io
        img_byte_arr = io.BytesIO()
        images[0].save(img_byte_arr, format='PNG')
        img_bytes = img_byte_arr.getvalue()
        
        # Analyze with Google Vision
        vision_result = vision_service.analyze_document_advanced(img_bytes)
        
        # Also get handwriting detection
        handwriting_result = vision_service.detect_handwriting(img_bytes)
        
        # Layout analysis
        layout_result = vision_service.analyze_document_layout(img_bytes)
        
        return jsonify({
            'vision_analysis': vision_result,
            'handwriting_detection': handwriting_result,
            'layout_analysis': layout_result,
            'enhanced_features': True
        })
        
    except Exception as e:
        logger.error(f"Error in advanced analysis: {e}")
        return jsonify({'error': str(e)}), 500

# New API routes for universal document analysis features

@app.route('/api/document/<int:document_id>/summary')
def get_document_summary(document_id):
    """Get AI-generated document summary and type detection."""
    try:
        document = Document.query.get_or_404(document_id)
        
        if not document.processed or not document.extracted_text:
            return jsonify({'error': 'Document not processed yet'}), 400
        
        # Use AI to generate summary and detect document type
        summary_prompt = """Please provide a concise summary of this document in 2-3 sentences, and identify the document type (legal, medical, financial, contract, research, government, etc.). 
        
        Format your response as:
        Document Type: [type]
        Summary: [2-3 sentence summary]"""
        
        ai_response = answer_document_question(document.extracted_text, summary_prompt)
        
        # Parse the response
        lines = ai_response.split('\n') if ai_response else []
        doc_type = 'Unknown'
        summary = ai_response or 'No summary available'
        
        for line in lines:
            if line.startswith('Document Type:'):
                doc_type = line.replace('Document Type:', '').strip()
            elif line.startswith('Summary:'):
                summary = line.replace('Summary:', '').strip()
        
        return jsonify({
            'document_type': doc_type,
            'summary': summary
        })
        
    except Exception as e:
        logger.error(f"Error generating summary: {e}")
        return jsonify({'error': 'Failed to generate summary'}), 500

@app.route('/api/document/<int:document_id>/stats')
def get_document_stats(document_id):
    """Get document statistics like word count."""
    try:
        document = Document.query.get_or_404(document_id)
        
        if not document.extracted_text:
            return jsonify({'word_count': 0, 'character_count': 0})
        
        text = document.extracted_text
        word_count = len(text.split())
        character_count = len(text)
        
        return jsonify({
            'word_count': word_count,
            'character_count': character_count,
            'pages': document.page_count or 0
        })
        
    except Exception as e:
        logger.error(f"Error getting stats: {e}")
        return jsonify({'word_count': 0, 'character_count': 0})

@app.route('/api/document/<int:document_id>/insights')
def get_document_insights(document_id):
    """Get AI-powered document insights and analysis."""
    try:
        document = Document.query.get_or_404(document_id)
        
        if not document.processed or not document.extracted_text:
            return jsonify({'error': 'Document not processed yet'}), 400
        
        insights_prompt = """Analyze this document and provide:
        1. Key Points: List 3-5 most important points (one per line starting with "KEY:")
        2. Potential Issues: List any potential issues, risks, or concerns (one per line starting with "ISSUE:")
        3. Document Analysis: Provide a brief analysis of the document's structure and content
        4. Document Type: Legal, Medical, Financial, Contract, Research, Government, or Other
        5. Confidence: Rate your confidence in the analysis (High, Medium, Low)
        6. Language: Primary language of the document
        
        Format each section clearly."""
        
        ai_response = answer_document_question(document.extracted_text, insights_prompt)
        
        # Parse the response
        lines = ai_response.split('\n') if ai_response else []
        key_points = []
        issues = []
        analysis = ""
        doc_type = "Unknown"
        confidence = "Medium"
        language = "Unknown"
        
        for line in lines:
            line = line.strip()
            if line.startswith('KEY:'):
                key_points.append(line.replace('KEY:', '').strip())
            elif line.startswith('ISSUE:'):
                issues.append(line.replace('ISSUE:', '').strip())
            elif 'Document Type:' in line:
                doc_type = line.split(':', 1)[1].strip()
            elif 'Confidence:' in line:
                confidence = line.split(':', 1)[1].strip()
            elif 'Language:' in line:
                language = line.split(':', 1)[1].strip()
            elif line and not line.startswith(('KEY:', 'ISSUE:', 'Document Type:', 'Confidence:', 'Language:')):
                analysis += line + " "
        
        return jsonify({
            'key_points': key_points,
            'issues': issues,
            'analysis': analysis.strip(),
            'document_type': doc_type,
            'confidence': confidence,
            'language': language
        })
        
    except Exception as e:
        logger.error(f"Error generating insights: {e}")
        return jsonify({'error': 'Failed to generate insights'}), 500

@app.route('/api/document/<int:document_id>/keywords')
def get_document_keywords(document_id):
    """Extract keywords and entities from document."""
    try:
        document = Document.query.get_or_404(document_id)
        
        if not document.processed or not document.extracted_text:
            return jsonify({'error': 'Document not processed yet'}), 400
        
        keywords_prompt = """Extract important keywords and named entities from this document.
        
        Provide:
        1. Keywords: Important technical terms, concepts, and key phrases (one per line starting with "KEYWORD:")
        2. Entities: Names of people, organizations, places, dates, amounts (one per line starting with "ENTITY:")
        
        Focus on the most relevant and meaningful terms only."""
        
        ai_response = answer_document_question(document.extracted_text, keywords_prompt)
        
        # Parse keywords and entities
        lines = ai_response.split('\n') if ai_response else []
        keywords = []
        entities = []
        
        for line in lines:
            line = line.strip()
            if line.startswith('KEYWORD:'):
                keywords.append(line.replace('KEYWORD:', '').strip())
            elif line.startswith('ENTITY:'):
                entities.append(line.replace('ENTITY:', '').strip())
        
        return jsonify({
            'keywords': keywords[:20],  # Limit to top 20
            'entities': entities[:20]   # Limit to top 20
        })
        
    except Exception as e:
        logger.error(f"Error extracting keywords: {e}")
        return jsonify({'keywords': [], 'entities': []})

@app.route('/delete/<int:document_id>', methods=['DELETE'])
def delete_document(document_id):
    """Delete a document and all associated data."""
    try:
        document = Document.query.get_or_404(document_id)
        
        # Delete associated file
        try:
            if os.path.exists(document.file_path):
                os.remove(document.file_path)
                logger.info(f"Deleted file: {document.file_path}")
        except Exception as file_error:
            logger.warning(f"Could not delete file {document.file_path}: {file_error}")
        
        # Delete from database (cascading deletes will handle sections and chat)
        db.session.delete(document)
        db.session.commit()
        
        logger.info(f"Deleted document {document_id}")
        return jsonify({'success': True})
        
    except Exception as e:
        logger.error(f"Error deleting document {document_id}: {e}")
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@app.route("/api/document/<int:document_id>/dna")
def get_document_dna(document_id):
    """Get Document DNA fingerprint."""
    try:
        document = Document.query.get_or_404(document_id)
        
        if not document.processed or not document.extracted_text:
            return jsonify({"error": "Document not processed yet"}), 400
        
        # Check if DNA already exists and is recent
        if document.dna_fingerprint and document.dna_created_at:
            try:
                dna_data = json.loads(document.dna_fingerprint)
                return jsonify(dna_data)
            except json.JSONDecodeError:
                logger.warning(f"Invalid DNA data for document {document_id}, regenerating")
        
        # Generate new DNA fingerprint
        from document_dna_service import dna_service
        dna_data = dna_service.create_document_dna(document.extracted_text)
        
        # Store DNA data in database
        document.dna_fingerprint = json.dumps(dna_data)
        document.dna_health_score = dna_data["document_health_score"]
        document.dna_completion_percentage = dna_data["metrics"]["completion_percentage"]
        document.dna_created_at = datetime.now()
        document.dna_updated_at = datetime.now()
        
        db.session.commit()
        
        return jsonify(dna_data)
        
    except Exception as e:
        logger.error(f"Error generating Document DNA: {e}")
        return jsonify({"error": str(e)}), 500

@app.route("/api/document/<int:document_id>/dna/update", methods=["POST"])
def update_document_dna(document_id):
    """Update Document DNA with field corrections."""
    try:
        document = Document.query.get_or_404(document_id)
        
        if not document.dna_fingerprint:
            return jsonify({"error": "Document DNA not found"}), 404
        
        data = request.get_json()
        field_type = data.get("field_type")
        new_value = data.get("new_value", "")
        
        if not field_type:
            return jsonify({"error": "Field type is required"}), 400
        
        # Update DNA data
        from document_dna_service import dna_service
        dna_data = json.loads(document.dna_fingerprint)
        updated_dna = dna_service.update_field_correction(dna_data, field_type, new_value)
        
        # Save updated DNA to database
        document.dna_fingerprint = json.dumps(updated_dna)
        document.dna_health_score = updated_dna["document_health_score"]
        document.dna_completion_percentage = updated_dna["metrics"]["completion_percentage"]
        document.dna_updated_at = datetime.now()
        
        db.session.commit()
        
        return jsonify({
            "success": True,
            "updated_dna": updated_dna,
            "new_health_score": updated_dna["document_health_score"]
        })
        
    except Exception as e:
        logger.error(f"Error updating Document DNA: {e}")
        return jsonify({"error": str(e)}), 500

# Additional Loan Package API Endpoints

@app.route('/api/create-loan-package-enhanced/<int:document_id>', methods=['POST'])
@login_required
def create_loan_package_api(document_id):
    """Create a loan package from selected pages with lender and buyer information."""
    try:
        document = Document.query.get_or_404(document_id)
        
        # Ensure the user owns this document
        if document.user_id != current_user.id:
            return jsonify({'error': 'Unauthorized access'}), 403
        
        data = request.get_json()
        selected_pages = data.get('selected_pages', [])
        package_name = data.get('package_name', '')
        lender_name = data.get('lender_name', '')
        buyer_name = data.get('buyer_name', '')
        
        if not selected_pages:
            return jsonify({'error': 'No pages selected'}), 400
        
        if not lender_name or not buyer_name:
            return jsonify({'error': 'Lender and buyer names are required'}), 400
        
        # Use loan package service to create the package
        from loan_package_service import LoanPackageService
        service = LoanPackageService()
        
        result = service.create_loan_package(
            document=document,
            selected_pages=selected_pages,
            package_name=package_name,
            lender_name=lender_name,
            buyer_name=buyer_name
        )
        
        if 'error' in result:
            return jsonify(result), 400
        
        # Create database record for the completed package
        package_record = ExtractionPackage()
        package_record.user_id = current_user.id
        package_record.document_id = document_id
        package_record.package_name = result['filename']
        package_record.package_type = 'loan_package'
        package_record.sections_included = json.dumps({
            'selected_pages': selected_pages,
            'lender_name': lender_name,
            'buyer_name': buyer_name,
            'total_pages': len(selected_pages)
        })
        package_record.generated_file_path = result['file_path']
        package_record.created_date = datetime.now()
        
        db.session.add(package_record)
        db.session.commit()
        
        logger.info(f"Created loan package for document {document_id}: {result['filename']}")
        
        return jsonify({
            'success': True,
            'filename': result['filename'],
            'file_path': result['file_path'],
            'pages_included': selected_pages,
            'lender_name': lender_name,
            'buyer_name': buyer_name,
            'package_id': package_record.id,
            'created_date': package_record.created_date.isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error creating loan package: {e}")
        return jsonify({'error': str(e)}), 500


# ========================= BATCH ANALYSIS ROUTES =========================

@app.route('/batch-analysis/<batch_id>')
@login_required
def batch_analysis(batch_id):
    """View and analyze all documents in a batch collectively."""
    try:
        # Get all documents in this batch
        batch_documents = Document.query.filter_by(
            user_id=current_user.id, 
            batch_id=batch_id
        ).order_by(Document.upload_date.desc()).all()
        
        if not batch_documents:
            flash("Batch not found or no documents in this batch", "error")
            return redirect(url_for('dashboard'))
        
        # Calculate batch statistics
        total_pages = sum(doc.page_count or 1 for doc in batch_documents)
        processed_count = sum(1 for doc in batch_documents if doc.processed)
        processing_percentage = (processed_count / len(batch_documents)) * 100 if batch_documents else 0
        
        # Get all document types in batch
        document_types = list(set(doc.document_type for doc in batch_documents if doc.document_type))
        
        batch_info = {
            'batch_id': batch_id,
            'total_documents': len(batch_documents),
            'total_pages': total_pages,
            'processed_count': processed_count,
            'processing_percentage': processing_percentage,
            'document_types': document_types,
            'upload_date': batch_documents[0].upload_date if batch_documents else None
        }
        
        return render_template('batch_analysis.html', 
                             documents=batch_documents,
                             batch_info=batch_info)
                             
    except Exception as e:
        logger.error(f"Error viewing batch analysis {batch_id}: {e}")
        flash("Error loading batch analysis", "error")
        return redirect(url_for('dashboard'))

@app.route('/batch-chat/<batch_id>')
@login_required
def batch_chat(batch_id):
    """Chat interface for analyzing entire document batch."""
    try:
        # Get all documents in this batch
        batch_documents = Document.query.filter_by(
            user_id=current_user.id, 
            batch_id=batch_id
        ).order_by(Document.upload_date.desc()).all()
        
        if not batch_documents:
            flash("Batch not found", "error")
            return redirect(url_for('dashboard'))
        
        # Create or get batch chat session
        existing_session = ChatSession.query.filter_by(
            user_id=current_user.id,
            document_id=None,  # Batch sessions don't have a single document_id
            session_name=f"Batch {batch_id} Analysis"
        ).first()
        
        if not existing_session:
            session = ChatSession()
            session.user_id = current_user.id
            session.document_id = None  # This is a batch session
            session.session_name = f"Batch {batch_id} Analysis"
            session.created_at = datetime.now()
            db.session.add(session)
            db.session.commit()
            session_id = session.id
        else:
            session_id = existing_session.id
        
        batch_info = {
            'batch_id': batch_id,
            'total_documents': len(batch_documents),
            'document_names': [doc.original_filename for doc in batch_documents]
        }
        
        return render_template('batch_chat.html', 
                             session_id=session_id,
                             batch_documents=batch_documents,
                             batch_info=batch_info)
                             
    except Exception as e:
        logger.error(f"Error creating batch chat {batch_id}: {e}")
        flash("Error creating batch chat", "error")
        return redirect(url_for('dashboard'))

@app.route('/api/batch-question', methods=['POST'])
@csrf.exempt
@login_required 
@limiter.limit("30 per minute")
def api_batch_question():
    """Answer questions about an entire document batch."""
    try:
        data = request.get_json()
        batch_id = data.get('batch_id')
        question = data.get('question')
        session_id = data.get('session_id')
        
        if not batch_id or not question:
            return jsonify({'error': 'Batch ID and question are required'}), 400
        
        # Get all documents in batch
        batch_documents = Document.query.filter_by(
            user_id=current_user.id,
            batch_id=batch_id
        ).all()
        
        if not batch_documents:
            return jsonify({'error': 'Batch not found'}), 404
        
        # Combine all document content and financial analysis for comprehensive analysis
        combined_content = []
        financial_insights = []
        document_summaries = []
        
        for doc in batch_documents:
            if doc.extracted_text:
                combined_content.append(f"=== {doc.original_filename} ===\n{doc.extracted_text}\n")
                
                # Add financial analysis if available
                if doc.financial_analysis_result:
                    try:
                        fin_analysis = json.loads(doc.financial_analysis_result)
                        if 'error' not in fin_analysis:
                            financial_insights.append({
                                'document': doc.original_filename,
                                'lending_type': fin_analysis.get('lending_type_recommendation', 'unknown'),
                                'revenue_analysis': fin_analysis.get('revenue_analysis', {}),
                                'cash_advance_detection': fin_analysis.get('cash_advance_detection', {}),
                                'financial_health': fin_analysis.get('financial_health', {}),
                                'underwriting_recommendation': fin_analysis.get('underwriting_recommendation', ''),
                                'confidence_score': fin_analysis.get('confidence_score', 0),
                                'red_flags': fin_analysis.get('red_flags', []),
                                'detailed_findings': fin_analysis.get('detailed_findings', [])
                            })
                            
                            document_summaries.append(f"""
                            Document: {doc.original_filename}
                            - Document Type: {doc.document_type or 'unknown'}
                            - Lending Recommendation: {fin_analysis.get('lending_type_recommendation', 'unknown')}
                            - True Revenue: ${fin_analysis.get('revenue_analysis', {}).get('true_revenue', 0):,.2f}
                            - Revenue Percentage: {fin_analysis.get('revenue_analysis', {}).get('revenue_percentage', 0):.1f}%
                            - Risk Level: {fin_analysis.get('financial_health', {}).get('risk_level', 'unknown')}
                            - Underwriting: {fin_analysis.get('underwriting_recommendation', 'No recommendation')}
                            - Red Flags: {len(fin_analysis.get('red_flags', []))} detected
                            """.strip())
                    except:
                        pass
        
        if not combined_content:
            return jsonify({'error': 'No processed documents found in batch'}), 400
        
        # Enhanced AI analysis with financial intelligence
        from ai_service import answer_document_question
        
        batch_content = "\n".join(combined_content)
        
        # Create comprehensive financial context
        financial_context = ""
        if financial_insights:
            financial_context = f"""
            
            COMPREHENSIVE FINANCIAL ANALYSIS AVAILABLE:
            ===========================================
            
            EXECUTIVE SUMMARY:
            {chr(10).join(document_summaries)}
            
            DETAILED FINANCIAL INTELLIGENCE:
            """
            
            # Aggregate financial insights
            total_revenue = sum(insight['revenue_analysis'].get('true_revenue', 0) for insight in financial_insights)
            avg_revenue_pct = sum(insight['revenue_analysis'].get('revenue_percentage', 0) for insight in financial_insights) / len(financial_insights) if financial_insights else 0
            mca_stacking = sum(len(insight['cash_advance_detection'].get('detected_mcas', [])) for insight in financial_insights)
            total_red_flags = sum(len(insight['red_flags']) for insight in financial_insights)
            
            financial_context += f"""
            - Combined True Revenue: ${total_revenue:,.2f}
            - Average Revenue Percentage: {avg_revenue_pct:.1f}%
            - MCA Stacking Detected: {mca_stacking} existing cash advances
            - Total Red Flags: {total_red_flags} across all documents
            
            INDIVIDUAL DOCUMENT ANALYSIS:
            {json.dumps(financial_insights, indent=2)}
            """
        
        context_note = f"""You are a sophisticated financial underwriting expert analyzing a batch of {len(batch_documents)} documents. 
        
        MANDATORY FORMATTING - DO NOT IGNORE THIS:
        ==========================================
        YOU MUST FORMAT YOUR RESPONSE WITH EXACT MARKDOWN SYNTAX:
        
        ### 📊 Executive Summary
        [Brief overview]
        
        ### 💰 Revenue Analysis  
        • Total Revenue: **$X,XXX**
        • Revenue Patterns: [findings]
        • Consistency Rating: [rating]
        
        ### 🏦 Cash Advance Assessment
        • Existing MCAs: **X detected**
        • Stacking Risk: [level]
        
        ### ⚠️ Risk Factors
        • Total Red Flags: **X identified**
        • Risk Level: **[HIGH/MEDIUM/LOW]**
        
        ### 📋 Underwriting Recommendation
        • Lending Type: **[SBA/MCA/Traditional]**
        • Approval Likelihood: **[%]**
        
        FORMATTING RULES YOU MUST FOLLOW:
        1. Start ALL section headers with ###
        2. Use • for ALL bullet points
        3. Use **text** for ALL important numbers and amounts
        4. Use proper spacing between sections
        
        Document Package: {', '.join([doc.original_filename for doc in batch_documents])}
        
        REMEMBER: Use ### headers, • bullets, and **bold** formatting in your response!
        """
        
        enhanced_question = f"{context_note}\n\n{financial_context}\n\nUser Question: {question}\n\nIMPORTANT: Your response MUST use ### headers, • bullets, and **bold** formatting exactly as specified above!"
        
        answer = answer_document_question(batch_content, enhanced_question)
        
        # Save the conversation if session provided
        if session_id:
            try:
                # Save user message
                user_message = ChatMessage()
                user_message.session_id = session_id
                user_message.message_type = 'user'
                user_message.content = question
                user_message.timestamp = datetime.now()
                db.session.add(user_message)
                
                # Save AI response
                ai_message = ChatMessage()
                ai_message.session_id = session_id
                ai_message.message_type = 'assistant'
                ai_message.content = answer
                ai_message.timestamp = datetime.now()
                db.session.add(ai_message)
                
                db.session.commit()
            except Exception as save_error:
                logger.warning(f"Failed to save batch chat messages: {save_error}")
        
        return jsonify({
            'success': True,
            'answer': answer,
            'batch_info': {
                'documents_analyzed': len(batch_documents),
                'document_names': [doc.original_filename for doc in batch_documents]
            }
        })
        
    except Exception as e:
        logger.error(f"Error processing batch question: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/batch/<batch_id>/financial-report')
@login_required
def view_batch_financial_report(batch_id):
    """Display comprehensive financial analysis report in dashboard"""
    try:
        current_app.logger.info(f"Loading financial report for batch {batch_id}")
        
        # Get all documents in the batch
        batch_documents = Document.query.filter_by(
            user_id=current_user.id, 
            batch_id=batch_id
        ).all()
        
        if not batch_documents:
            flash('Batch not found or no documents', 'error')
            return redirect(url_for('dashboard'))
        
        # Compile financial analysis data
        report_data = compile_financial_report_data(batch_documents, batch_id)
        
        return render_template('financial_report.html', 
                             report=report_data, 
                             batch_id=batch_id,
                             documents=batch_documents)
        
    except Exception as e:
        current_app.logger.error(f"Error loading batch report: {e}")
        flash('Error loading financial report', 'error')
        return redirect(url_for('dashboard'))

def compile_financial_report_data(documents, batch_id):
    """Compile financial analysis data for web display"""
    
    total_docs = len(documents)
    docs_with_analysis = 0
    total_revenue = 0
    total_mcas = 0
    high_risk_docs = 0
    
    lending_recommendations = {'sba': 0, 'mca': 0, 'unknown': 0}
    document_analyses = []
    
    for doc in documents:
        doc_analysis = {
            'filename': doc.original_filename,
            'upload_date': doc.upload_date.strftime('%m/%d/%Y') if doc.upload_date else 'N/A',
            'page_count': doc.page_count or 'N/A',
            'status': 'Processed' if doc.processed else 'Processing',
            'document_type': doc.document_type or 'Auto-detected',
            'has_analysis': False,
            'analysis_data': {}
        }
        
        if doc.financial_analysis_result:
            docs_with_analysis += 1
            doc_analysis['has_analysis'] = True
            
            try:
                analysis = json.loads(doc.financial_analysis_result)
                doc_analysis['analysis_data'] = analysis
                
                # Revenue data
                revenue_data = analysis.get('revenue_analysis', {})
                total_revenue += revenue_data.get('true_revenue', 0)
                
                # MCA detection
                mca_data = analysis.get('cash_advance_detection', {})
                total_mcas += len(mca_data.get('detected_mcas', []))
                
                # Risk assessment
                health_data = analysis.get('financial_health', {})
                if health_data.get('risk_level') in ['high', 'critical']:
                    high_risk_docs += 1
                
                # Lending recommendations
                lending_type = analysis.get('lending_type_recommendation', 'unknown')
                lending_recommendations[lending_type] = lending_recommendations.get(lending_type, 0) + 1
                
            except Exception as e:
                current_app.logger.warning(f"Error parsing analysis for {doc.original_filename}: {e}")
        
        document_analyses.append(doc_analysis)
    
    # Generate key insights
    key_insights = []
    if docs_with_analysis > 0:
        avg_revenue = total_revenue / docs_with_analysis if docs_with_analysis else 0
        key_insights.append(f"Average true revenue per document: ${avg_revenue:,.2f}")
        
        if total_mcas > 0:
            key_insights.append(f"{total_mcas} existing MCA obligations detected across portfolio")
        else:
            key_insights.append("No existing cash advance stacking detected")
            
        if high_risk_docs > 0:
            key_insights.append(f"{high_risk_docs} documents flagged as high risk requiring careful review")
        else:
            key_insights.append("No critical risk flags identified in financial analysis")
            
        sba_count = lending_recommendations.get('sba', 0)
        mca_count = lending_recommendations.get('mca', 0)
        
        if sba_count > mca_count:
            key_insights.append(f"Portfolio shows strong SBA lending characteristics ({sba_count} documents)")
        elif mca_count > sba_count:
            key_insights.append(f"Portfolio suited for MCA products ({mca_count} documents)")
        else:
            key_insights.append("Mixed lending recommendations require individual document review")
    else:
        key_insights.append("Financial analysis pending - comprehensive insights will be available upon completion")
    
    return {
        'batch_id': batch_id,
        'summary': {
            'total_docs': total_docs,
            'docs_with_analysis': docs_with_analysis,
            'total_revenue': total_revenue,
            'total_mcas': total_mcas,
            'high_risk_docs': high_risk_docs,
            'sba_recommended': lending_recommendations.get('sba', 0),
            'mca_recommended': lending_recommendations.get('mca', 0)
        },
        'key_insights': key_insights,
        'document_analyses': document_analyses,
        'generated_date': datetime.now().strftime('%B %d, %Y at %I:%M %p')
    }

@app.route('/api/batch/<batch_id>/reprocess-ocr', methods=['POST'])
@csrf.exempt
@login_required
def reprocess_batch_ocr(batch_id):
    """Reprocess OCR for all documents in a batch with improved extraction"""
    try:
        current_app.logger.info(f"Reprocessing OCR for batch {batch_id}")
        
        documents = Document.query.filter_by(
            batch_id=batch_id,
            user_id=current_user.id
        ).all()
        
        if not documents:
            return jsonify({'error': 'No documents found for this batch'}), 404
        
        processed_count = 0
        from ocr_service import extract_text_from_pdf
        
        for document in documents:
            if document.file_path and os.path.exists(document.file_path):
                try:
                    current_app.logger.info(f"Reprocessing OCR for {document.original_filename}")
                    
                    # Re-extract text with improved OCR 
                    extracted_text = extract_text_from_pdf(document.file_path)
                    
                    if extracted_text and len(extracted_text.strip()) > 50:
                        document.extracted_text = extracted_text
                        # Clear existing financial analysis so it gets rerun
                        document.financial_analysis_result = None
                        processed_count += 1
                        current_app.logger.info(f"Updated OCR text for {document.original_filename} - {len(extracted_text)} chars")
                    
                except Exception as e:
                    current_app.logger.error(f"Error reprocessing OCR for {document.original_filename}: {e}")
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'processed_count': processed_count,
            'message': f'Reprocessed OCR for {processed_count} documents. Click "Run Financial Analysis" to analyze with new data.'
        })
        
    except Exception as e:
        current_app.logger.error(f"Error reprocessing OCR: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/batch/<batch_id>/trigger-financial-analysis', methods=['POST'])
@csrf.exempt
@login_required
def trigger_batch_financial_analysis(batch_id):
    """Trigger financial analysis for all documents in batch that are missing it"""
    try:
        current_app.logger.info(f"Triggering financial analysis for batch {batch_id}")
        
        # Get documents without financial analysis
        documents_needing_analysis = Document.query.filter_by(
            user_id=current_user.id,
            batch_id=batch_id
        ).filter(
            Document.financial_analysis_result.is_(None)
        ).all()
        
        if not documents_needing_analysis:
            return jsonify({'message': 'All documents already have financial analysis', 'count': 0})
        
        processed_count = 0
        for document in documents_needing_analysis:
            try:
                if document.extracted_text and len(document.extracted_text.strip()) > 100:
                    # Run financial analysis
                    current_app.logger.info(f"Running financial analysis for {document.original_filename}")
                    
                    analysis_result = financial_analyzer.analyze_financial_document(
                        document.extracted_text,
                        document.original_filename
                    )
                    
                    # Save result - use asdict for dataclasses
                    from dataclasses import asdict, is_dataclass
                    
                    def convert_to_serializable(obj):
                        """Convert dataclass and enums to serializable format"""
                        if is_dataclass(obj):
                            data = asdict(obj)
                            # Convert any enums in the dict
                            for key, value in data.items():
                                if hasattr(value, 'value'):
                                    data[key] = value.value
                                elif isinstance(value, list):
                                    data[key] = [item.value if hasattr(item, 'value') else item for item in value]
                                elif isinstance(value, dict):
                                    for k, v in value.items():
                                        if hasattr(v, 'value'):
                                            value[k] = v.value
                            return data
                        elif hasattr(obj, 'value'):  # Enum
                            return obj.value
                        return obj
                    
                    document.financial_analysis_result = json.dumps(convert_to_serializable(analysis_result), default=str)
                    processed_count += 1
                    
                    current_app.logger.info(f"Financial analysis completed for {document.original_filename}")
                else:
                    current_app.logger.warning(f"Insufficient text for analysis: {document.original_filename}")
                    
            except Exception as e:
                current_app.logger.error(f"Error analyzing {document.original_filename}: {e}")
                continue
        
        db.session.commit()
        
        return jsonify({
            'message': f'Financial analysis triggered for {processed_count} documents',
            'processed_count': processed_count,
            'total_documents': len(documents_needing_analysis)
        })
        
    except Exception as e:
        current_app.logger.error(f"Error triggering financial analysis: {e}")
        return jsonify({'error': 'Failed to trigger financial analysis'}), 500
