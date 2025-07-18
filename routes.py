import os
import time
import logging
from flask import render_template, request, jsonify, redirect, url_for, flash, session
from werkzeug.utils import secure_filename
from app import app, db
from models import Document, DocumentSection, ChatSession, ChatMessage
from ocr_service import extract_text_from_pdf, get_ocr_confidence
from ai_service import analyze_document_structure, extract_section_by_query, answer_document_question, categorize_document

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {'pdf'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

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
            file.save(file_path)
            
            # Create document record
            document = Document(
                filename=filename,
                original_filename=file.filename,
                file_path=file_path,
                processed=False
            )
            db.session.add(document)
            db.session.commit()
            
            # Process document in background (for demo, we'll do it synchronously)
            try:
                # Extract text using OCR with timeout
                logger.info(f"Starting OCR processing for document {document.id}")
                import signal
                
                def timeout_handler(signum, frame):
                    raise TimeoutError("OCR processing timed out")
                
                # Set timeout for OCR processing (10 minutes for large documents)
                signal.signal(signal.SIGALRM, timeout_handler)
                signal.alarm(600)  # 10 minutes timeout
                
                try:
                    extracted_text = extract_text_from_pdf(file_path)
                finally:
                    signal.alarm(0)  # Cancel timeout
                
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
                
                flash('Document uploaded and processed successfully!', 'success')
                return redirect(url_for('document_detail', document_id=document.id))
                
            except TimeoutError:
                logger.error(f"OCR processing timed out for document {document.id}")
                document.processed = False
                document.extracted_text = "Processing timed out. Please try with a smaller PDF or contact support."
                db.session.commit()
                flash('Document uploaded but OCR processing timed out. Try a smaller PDF file.', 'warning')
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
