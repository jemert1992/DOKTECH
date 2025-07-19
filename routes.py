import os
import time
import logging
from flask import render_template, request, jsonify, redirect, url_for, flash, session
from werkzeug.utils import secure_filename
from app import app, db
from models import Document, DocumentSection, ChatSession, ChatMessage
from ocr_service import extract_text_from_pdf, get_ocr_confidence
from ai_service import analyze_document_structure, extract_section_by_query, answer_document_question, categorize_document
from pdf_service import create_requirements_pdf, extract_pages_from_pdf, save_pdf_file

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {'pdf'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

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
    """Main page with document upload and list of processed documents."""
    documents = Document.query.order_by(Document.upload_date.desc()).all()
    return render_template('index.html', documents=documents)

@app.route('/upload', methods=['POST'])
def upload_file():
    """Handle PDF file upload and OCR processing."""
    try:
        if 'file' not in request.files:
            flash('No file selected', 'error')
            return redirect(url_for('index'))
        
        file = request.files['file']
        if file.filename == '':
            flash('No file selected', 'error')
            return redirect(url_for('index'))
        
        if file and allowed_file(file.filename):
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
                return redirect(url_for('index'))
            
            file.save(file_path)
            
            # Validate PDF file
            is_valid, validation_message = validate_pdf_file(file_path)
            if not is_valid:
                cleanup_temp_files(file_path)
                flash(f'Invalid PDF file: {validation_message}', 'error')
                return redirect(url_for('index'))
            
            # Create document record
            document = Document(
                filename=filename,
                original_filename=file.filename,
                file_path=file_path,
                processed=False
            )
            db.session.add(document)
            db.session.commit()
            
            # Start processing immediately but with better error handling
            flash('Document uploaded! Processing started - this may take a few minutes for large documents.', 'info')
            
            # Process document with robust error handling
            try:
                logger.info(f"Starting OCR processing for document {document.id}")
                extracted_text = extract_text_from_pdf(file_path)
                
                # Update document with extracted text
                document.extracted_text = extracted_text
                document.processed = True
                db.session.commit()
                
                # Try to analyze document structure (optional, non-blocking)
                try:
                    logger.info(f"Analyzing document structure for document {document.id}")
                    structure_analysis = analyze_document_structure(extracted_text)
                    
                    # Create sections based on analysis
                    for section_data in structure_analysis.get('sections', []):
                        section = DocumentSection(
                            document_id=document.id,
                            title=section_data.get('title', 'Untitled Section'),
                            content=section_data.get('content', ''),
                            section_type=section_data.get('type', 'general')
                        )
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

@app.route('/document/<int:document_id>')
def document_detail(document_id):
    """View document details and extracted text."""
    document = Document.query.get_or_404(document_id)
    sections = DocumentSection.query.filter_by(document_id=document_id).all()
    
    return render_template('document.html', document=document, sections=sections)

@app.route('/chat/<int:document_id>')
def chat_interface(document_id):
    """Chat interface for document interaction."""
    document = Document.query.get_or_404(document_id)
    
    # Get or create chat session
    chat_session = ChatSession.query.filter_by(document_id=document_id).first()
    if not chat_session:
        chat_session = ChatSession(document_id=document_id)
        db.session.add(chat_session)
        db.session.commit()
    
    # Get chat messages
    messages = ChatMessage.query.filter_by(chat_session_id=chat_session.id).order_by(ChatMessage.timestamp).all()
    
    return render_template('chat.html', document=document, chat_session=chat_session, messages=messages)

@app.route('/api/chat/<int:document_id>', methods=['POST'])
def chat_message(document_id):
    """Handle chat messages and AI responses."""
    try:
        document = Document.query.get_or_404(document_id)
        
        if not document.processed:
            return jsonify({'error': 'Document is still being processed'}), 400
        
        data = request.get_json()
        user_message = data.get('message', '').strip()
        
        if not user_message:
            return jsonify({'error': 'Message cannot be empty'}), 400
        
        # Get or create chat session
        chat_session = ChatSession.query.filter_by(document_id=document_id).first()
        if not chat_session:
            chat_session = ChatSession(document_id=document_id)
            db.session.add(chat_session)
            db.session.commit()
        
        # Save user message
        user_msg = ChatMessage(
            chat_session_id=chat_session.id,
            content=user_message,
            is_user=True
        )
        db.session.add(user_msg)
        db.session.commit()
        
        # Get conversation history
        conversation_history = ChatMessage.query.filter_by(
            chat_session_id=chat_session.id
        ).order_by(ChatMessage.timestamp.desc()).limit(20).all()
        
        # Generate AI response
        ai_response = answer_document_question(
            document.extracted_text,
            user_message,
            conversation_history
        )
        
        # Save AI response
        ai_msg = ChatMessage(
            chat_session_id=chat_session.id,
            content=ai_response,
            is_user=False
        )
        db.session.add(ai_msg)
        db.session.commit()
        
        return jsonify({
            'user_message': user_message,
            'ai_response': ai_response,
            'timestamp': ai_msg.timestamp.isoformat()
        })
        
    except Exception as e:
        logger.error(f"Chat error: {e}")
        return jsonify({'error': f'Chat error: {str(e)}'}), 500

@app.route('/api/extract-section/<int:document_id>', methods=['POST'])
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
        section = DocumentSection(
            document_id=document_id,
            title=title,
            content=content,
            section_type=section_type,
            saved=True
        )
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

# Import time module for timestamp
import time

@app.route('/api/find-lender-requirements/<int:document_id>', methods=['POST'])
def find_lender_requirements(document_id):
    """Find lender requirements in the document."""
    try:
        document = Document.query.get_or_404(document_id)
        
        if not document.processed:
            return jsonify({'error': 'Document is still being processed'}), 400
        
        # Use AI to find lender requirements
        ai_response = answer_document_question(
            document.extracted_text,
            "can you find me what the lender requirements are within this document",
            []
        )
        
        # Parse the AI response to extract structured data
        requirements = parse_lender_requirements(document.extracted_text, ai_response)
        
        return jsonify({
            'summary': 'Found lender requirements in the document',
            'requirements': requirements,
            'ai_response': ai_response
        })
        
    except Exception as e:
        logger.error(f"Find lender requirements error: {e}")
        return jsonify({'error': f'Find lender requirements error: {str(e)}'}), 500

@app.route('/api/extract-requirement-pages/<int:document_id>', methods=['POST'])
def extract_requirement_pages(document_id):
    """Extract pages containing lender requirements."""
    try:
        document = Document.query.get_or_404(document_id)
        
        if not document.processed:
            return jsonify({'error': 'Document is still being processed'}), 400
        
        data = request.get_json()
        requirements = data.get('requirements', [])
        
        if not requirements:
            return jsonify({'error': 'No requirements provided'}), 400
        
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
                        section = DocumentSection(
                            document_id=document_id,
                            title=f"Lender Requirements - Page {page_num}",
                            content=page_content,
                            section_type='lender_requirements',
                            saved=True
                        )
                        db.session.add(section)
                        document_sections.append(section)
                        extracted_pages.append(page_num)
                except Exception as page_error:
                    logger.warning(f"Failed to extract page {page_num}: {page_error}")
                    continue
        
        db.session.commit()
        
        # Generate PDF from extracted pages
        pdf_filename = None
        if document_sections:
            try:
                # Create PDF from extracted content
                pdf_bytes = create_requirements_pdf(document_sections, document.original_filename)
                
                # Save PDF file
                pdf_filename = f"requirements_{document.original_filename}_{int(time.time())}.pdf"
                pdf_path = save_pdf_file(pdf_bytes, pdf_filename)
                
                logger.info(f"Generated requirements PDF: {pdf_filename}")
                
            except Exception as pdf_error:
                logger.error(f"Failed to generate PDF: {pdf_error}")
                # Continue without PDF generation
        
        return jsonify({
            'message': 'Pages extracted successfully',
            'pages_extracted': len(set(extracted_pages)),
            'page_numbers': sorted(set(extracted_pages)),
            'pdf_filename': pdf_filename
        })
        
    except Exception as e:
        logger.error(f"Extract requirement pages error: {e}")
        return jsonify({'error': f'Extract requirement pages error: {str(e)}'}), 500

def parse_lender_requirements(document_text, ai_response):
    """Parse AI response to extract structured lender requirements."""
    import re
    
    # Extract page numbers mentioned in the AI response
    page_numbers = re.findall(r'Page (\d+)', ai_response)
    
    # Split document into pages
    pages = document_text.split('--- Page ')
    
    requirements = []
    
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
