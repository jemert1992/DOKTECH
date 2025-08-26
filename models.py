from datetime import datetime

from app import db
from flask_login import UserMixin


class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    first_name = db.Column(db.String(50), nullable=False)
    last_name = db.Column(db.String(50), nullable=False)
    company = db.Column(db.String(100), nullable=True)
    password_hash = db.Column(db.String(256), nullable=False)
    profile_image_url = db.Column(db.String(200), nullable=True)
    
    # Account status
    is_active = db.Column(db.Boolean, default=True)
    email_verified = db.Column(db.Boolean, default=False)
    
    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_login = db.Column(db.DateTime, nullable=True)
    
    # Relationships
    documents = db.relationship('Document', backref='owner', lazy=True, cascade='all, delete-orphan')
    chat_sessions = db.relationship('ChatSession', backref='owner', lazy=True, cascade='all, delete-orphan')
    extraction_packages = db.relationship('ExtractionPackage', backref='owner', lazy=True, cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<User {self.email}>'
    
    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"


class Document(db.Model):
    __tablename__ = 'documents'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    original_filename = db.Column(db.String(255), nullable=True)
    file_path = db.Column(db.String(500), nullable=False)
    upload_date = db.Column(db.DateTime, default=datetime.utcnow)
    processed = db.Column(db.Boolean, default=False)
    extracted_text = db.Column(db.Text, nullable=True)
    document_type = db.Column(db.String(100), nullable=True)  # title, lender, real_estate, loan
    description = db.Column(db.Text, nullable=True)
    page_count = db.Column(db.Integer, nullable=True)
    file_type = db.Column(db.String(20), nullable=True)  # pdf, image, unknown
    
    # Requirement analysis fields
    requirements_analysis = db.Column(db.Text, nullable=True)  # JSON storage for detected requirements
    package_recommendation = db.Column(db.String(50), nullable=True)  # whole_document, sections, manual
    confidence_score = db.Column(db.Float, nullable=True)  # AI confidence in requirement detection
    
    # Real estate specific fields
    loan_type = db.Column(db.String(50), nullable=True)  # purchase, refinance, cash_out
    property_address = db.Column(db.String(500), nullable=True)
    loan_amount = db.Column(db.String(50), nullable=True)
    
    # Document DNA fields
    dna_fingerprint = db.Column(db.Text)  # JSON storage for DNA data
    dna_health_score = db.Column(db.Integer, default=0)
    dna_completion_percentage = db.Column(db.Float, default=0.0)
    dna_created_at = db.Column(db.DateTime)
    dna_updated_at = db.Column(db.DateTime)
    
    # Async processing fields
    processing_status = db.Column(db.String(50), default='pending')  # pending, queued, processing, completed, failed
    processing_task_id = db.Column(db.String(255))  # Celery task ID
    processing_started_at = db.Column(db.DateTime)
    processing_completed_at = db.Column(db.DateTime)
    processing_time_seconds = db.Column(db.Float)
    processing_error = db.Column(db.Text)
    processing_method = db.Column(db.String(50))  # google_vision, tesseract, etc.
    ocr_confidence = db.Column(db.Float)  # OCR confidence score
    file_size = db.Column(db.Integer)  # File size in bytes
    
    # Relationships
    sections = db.relationship('DocumentSection', backref='document', cascade='all, delete-orphan', lazy=True)
    document_chat_sessions = db.relationship('ChatSession', backref='document', cascade='all, delete-orphan', lazy=True)
    lender_requirements = db.relationship('LenderRequirement', backref='document', cascade='all, delete-orphan', lazy=True)


class DocumentSection(db.Model):
    __tablename__ = 'document_sections'
    
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey('documents.id'), nullable=False)
    section_title = db.Column(db.String(200), nullable=False)  
    content = db.Column(db.Text, nullable=False)
    section_type = db.Column(db.String(100), nullable=True)  # purchase_requirements, refinance_requirements, etc.
    page_numbers = db.Column(db.String(100), nullable=True)  # Store page numbers as comma-separated string
    extracted = db.Column(db.Boolean, default=False)  # Whether this section has been extracted
    created_date = db.Column(db.DateTime, default=datetime.utcnow)


class ChatSession(db.Model):
    __tablename__ = 'chat_sessions'
    
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey('documents.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    session_name = db.Column(db.String(200), nullable=True)
    created_date = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    messages = db.relationship('ChatMessage', backref='session', cascade='all, delete-orphan', lazy=True)


class ChatMessage(db.Model):
    __tablename__ = 'chat_messages'
    
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey('chat_sessions.id'), nullable=False)
    message_type = db.Column(db.String(20), nullable=False)  # 'user' or 'assistant'
    content = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)


class LenderRequirement(db.Model):
    __tablename__ = 'lender_requirements'
    
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey('documents.id'), nullable=False)
    requirement_type = db.Column(db.String(100), nullable=False)  # 'purchase', 'refinance', 'cash_out', 'standalone'
    requirement_title = db.Column(db.String(200), nullable=False)
    requirement_text = db.Column(db.Text, nullable=False)
    page_numbers = db.Column(db.String(100), nullable=True)
    priority = db.Column(db.String(20), default='medium')  # high, medium, low
    confidence_score = db.Column(db.Float, nullable=True)  # AI confidence in requirement detection
    extracted = db.Column(db.Boolean, default=False)
    verified = db.Column(db.Boolean, default=False)  # User verified this requirement
    created_date = db.Column(db.DateTime, default=datetime.utcnow)


class ExtractionPackage(db.Model):
    __tablename__ = 'extraction_packages'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    document_id = db.Column(db.Integer, db.ForeignKey('documents.id'), nullable=False)
    package_name = db.Column(db.String(200), nullable=False)
    package_type = db.Column(db.String(50), nullable=False)  # purchase, refinance, etc.
    sections_included = db.Column(db.Text, nullable=True)  # JSON list of section IDs
    generated_file_path = db.Column(db.String(500), nullable=True)
    created_date = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    document = db.relationship('Document', backref='extraction_packages')
