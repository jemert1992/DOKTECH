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
    active = db.Column(db.Boolean, default=True)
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
    
    @property
    def is_active(self):
        """Flask-Login compatibility property"""
        return self.active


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
    
    # Processing fields
    processing_status = db.Column(db.String(50), default='pending')  # pending, queued, processing, completed, failed
    processing_task_id = db.Column(db.String(255), nullable=True)  # Celery task ID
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
    
    def __repr__(self):
        return f'<ExtractionPackage {self.package_name}>'


class OCRFeedback(db.Model):
    __tablename__ = 'ocr_feedback'
    
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey('documents.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    # Feedback details
    page_number = db.Column(db.Integer, nullable=True)
    text_region = db.Column(db.Text, nullable=True)  # Coordinates or description of region
    original_text = db.Column(db.Text, nullable=False)
    corrected_text = db.Column(db.Text, nullable=False)
    correction_reason = db.Column(db.String(100), nullable=True)  # misread, missing, formatting, etc.
    confidence_score = db.Column(db.Float, nullable=True)  # User confidence in correction
    
    # Metadata
    feedback_type = db.Column(db.String(50), default='text_correction')  # text_correction, missing_text, wrong_formatting
    severity = db.Column(db.String(20), default='medium')  # low, medium, high, critical
    status = db.Column(db.String(20), default='pending')  # pending, reviewed, incorporated, rejected
    reviewer_notes = db.Column(db.Text, nullable=True)
    
    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime, nullable=True)
    
    # Relationships
    document = db.relationship('Document', backref=db.backref('ocr_feedback', lazy=True))
    user = db.relationship('User', backref=db.backref('ocr_feedback', lazy=True))
    
    def __repr__(self):
        return f'<OCRFeedback {self.id} - {self.feedback_type}>'


class ExtractionFeedback(db.Model):
    __tablename__ = 'extraction_feedback'
    
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey('documents.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    # Field-specific feedback
    field_name = db.Column(db.String(200), nullable=False)  # loan_amount, property_address, etc.
    field_type = db.Column(db.String(50), nullable=True)  # text, number, date, address, etc.
    original_value = db.Column(db.Text, nullable=True)
    corrected_value = db.Column(db.Text, nullable=False)
    extraction_method = db.Column(db.String(50), nullable=True)  # ai_analysis, manual_entry, etc.
    
    # Feedback details
    correction_reason = db.Column(db.String(100), nullable=True)  # misclassified, incomplete, wrong_field, etc.
    confidence_score = db.Column(db.Float, nullable=True)  # User confidence in correction
    context_notes = db.Column(db.Text, nullable=True)  # Additional context from user
    
    # Quality metrics
    accuracy_impact = db.Column(db.String(20), default='medium')  # low, medium, high
    business_impact = db.Column(db.String(20), default='medium')  # low, medium, high, critical
    
    # Processing status
    status = db.Column(db.String(20), default='pending')  # pending, reviewed, incorporated, rejected
    reviewer_notes = db.Column(db.Text, nullable=True)
    
    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime, nullable=True)
    incorporated_at = db.Column(db.DateTime, nullable=True)
    
    # Relationships
    document = db.relationship('Document', backref=db.backref('extraction_feedback', lazy=True))
    user = db.relationship('User', backref=db.backref('extraction_feedback', lazy=True))
    
    def __repr__(self):
        return f'<ExtractionFeedback {self.field_name}: {self.original_value} -> {self.corrected_value}>'


class FeedbackAnalytics(db.Model):
    __tablename__ = 'feedback_analytics'
    
    id = db.Column(db.Integer, primary_key=True)
    
    # Time period
    date = db.Column(db.Date, nullable=False, index=True)
    period_type = db.Column(db.String(20), default='daily')  # daily, weekly, monthly
    
    # OCR feedback metrics
    total_ocr_feedback = db.Column(db.Integer, default=0)
    ocr_error_rate = db.Column(db.Float, default=0.0)  # % of documents with OCR feedback
    avg_ocr_corrections_per_doc = db.Column(db.Float, default=0.0)
    
    # Extraction feedback metrics
    total_extraction_feedback = db.Column(db.Integer, default=0)
    extraction_error_rate = db.Column(db.Float, default=0.0)  # % of documents with extraction feedback
    avg_extraction_corrections_per_doc = db.Column(db.Float, default=0.0)
    
    # Quality metrics
    critical_issues = db.Column(db.Integer, default=0)
    high_impact_corrections = db.Column(db.Integer, default=0)
    user_satisfaction_score = db.Column(db.Float, nullable=True)  # Derived metric
    
    # Document type breakdown
    document_type_stats = db.Column(db.JSON, nullable=True)  # Stats by document type
    error_hotspots = db.Column(db.JSON, nullable=True)  # Common error patterns
    
    # Processing metrics
    feedback_response_time_hours = db.Column(db.Float, nullable=True)  # Time to address feedback
    incorporation_rate = db.Column(db.Float, default=0.0)  # % of feedback incorporated
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<FeedbackAnalytics {self.date} - {self.period_type}>'


# Security and Audit Models
class AuditLog(db.Model):
    __tablename__ = "audit_logs"
    
    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    user_email = db.Column(db.String(255), nullable=True)
    user_role = db.Column(db.String(50), nullable=True)
    action_type = db.Column(db.String(100), nullable=False, index=True)
    description = db.Column(db.Text, nullable=False)
    resource_type = db.Column(db.String(100), nullable=True, index=True)
    resource_id = db.Column(db.String(255), nullable=True, index=True)
    ip_address = db.Column(db.String(45), nullable=True, index=True)
    user_agent = db.Column(db.String(500), nullable=True)
    endpoint = db.Column(db.String(255), nullable=True)
    method = db.Column(db.String(10), nullable=True)
    before_state = db.Column(db.Text, nullable=True)
    after_state = db.Column(db.Text, nullable=True)
    severity = db.Column(db.String(20), nullable=False, default="info", index=True)
    additional_data = db.Column(db.Text, nullable=True)
    session_id = db.Column(db.String(255), nullable=True)
    request_id = db.Column(db.String(255), nullable=True)
    integrity_hash = db.Column(db.String(64), nullable=True)
    
    user = db.relationship("User", backref="audit_logs")

class RateLimit(db.Model):
    __tablename__ = "rate_limits"
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    action = db.Column(db.String(100), nullable=False, index=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    ip_address = db.Column(db.String(45), nullable=True)
    
    user = db.relationship("User", backref="rate_limits")

class SecurityEvent(db.Model):
    __tablename__ = "security_events"
    
    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    event_type = db.Column(db.String(100), nullable=False, index=True)
    severity = db.Column(db.String(20), nullable=False, default="info", index=True)
    description = db.Column(db.Text, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    ip_address = db.Column(db.String(45), nullable=True, index=True)
    user_agent = db.Column(db.String(500), nullable=True)
    remediation_status = db.Column(db.String(50), default="open")
    remediation_notes = db.Column(db.Text, nullable=True)
    
    user = db.relationship("User", backref="security_events")

class UserSession(db.Model):
    __tablename__ = "user_sessions"
    
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.String(255), nullable=False, unique=True, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    last_activity = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    ip_address = db.Column(db.String(45), nullable=True)
    user_agent = db.Column(db.String(500), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    
    user = db.relationship("User", backref="sessions")

