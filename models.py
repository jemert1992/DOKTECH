from app import db
from datetime import datetime
from sqlalchemy import Text, DateTime, Integer, String, Boolean

class Document(db.Model):
    id = db.Column(Integer, primary_key=True)
    filename = db.Column(String(255), nullable=False)
    original_filename = db.Column(String(255), nullable=False)
    file_path = db.Column(String(500), nullable=False)
    extracted_text = db.Column(Text)
    processed = db.Column(Boolean, default=False)
    upload_date = db.Column(DateTime, default=datetime.utcnow)
    page_count = db.Column(Integer)
    document_type = db.Column(String(100))  # legal, medical, financial, etc.
    description = db.Column(Text)
    
    # Relationships
    sections = db.relationship('DocumentSection', backref='document', lazy=True, cascade='all, delete-orphan')
    chat_sessions = db.relationship('ChatSession', backref='document', lazy=True, cascade='all, delete-orphan')

class DocumentSection(db.Model):
    id = db.Column(Integer, primary_key=True)
    document_id = db.Column(Integer, db.ForeignKey('document.id'), nullable=False)
    section_name = db.Column(String(255), nullable=False)  # Changed from title
    content = db.Column(Text, nullable=False)
    section_type = db.Column(String(100))  # e.g., 'executive_summary', 'financial_data'
    page_number = db.Column(Integer)  # Which page this section appears on
    created_date = db.Column(DateTime, default=datetime.utcnow)
    saved = db.Column(Boolean, default=False)

class ChatSession(db.Model):
    id = db.Column(Integer, primary_key=True)
    document_id = db.Column(Integer, db.ForeignKey('document.id'), nullable=False)
    created_date = db.Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    messages = db.relationship('ChatMessage', backref='chat_session', lazy=True, cascade='all, delete-orphan')

class ChatMessage(db.Model):
    id = db.Column(Integer, primary_key=True)
    chat_session_id = db.Column(Integer, db.ForeignKey('chat_session.id'), nullable=False)
    content = db.Column(Text, nullable=False)
    is_user = db.Column(Boolean, nullable=False)  # True if user message, False if AI response
    timestamp = db.Column(DateTime, default=datetime.utcnow)
