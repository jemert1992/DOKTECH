from datetime import datetime

from app import db
from flask_dance.consumer.storage.sqla import OAuthConsumerMixin
from flask_login import UserMixin
from sqlalchemy import UniqueConstraint


# (IMPORTANT) This table is mandatory for Replit Auth, don't drop it.
class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.String, primary_key=True)
    email = db.Column(db.String, unique=True, nullable=True)
    first_name = db.Column(db.String, nullable=True)
    last_name = db.Column(db.String, nullable=True)
    profile_image_url = db.Column(db.String, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime,
                           default=datetime.now,
                           onupdate=datetime.now)

# (IMPORTANT) This table is mandatory for Replit Auth, don't drop it.
class OAuth(OAuthConsumerMixin, db.Model):
    user_id = db.Column(db.String, db.ForeignKey(User.id))
    browser_session_key = db.Column(db.String, nullable=False)
    user = db.relationship(User)

    __table_args__ = (UniqueConstraint(
        'user_id',
        'browser_session_key',
        'provider',
        name='uq_user_browser_session_key_provider',
    ),)


class Document(db.Model):
    __tablename__ = 'documents'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String, db.ForeignKey('users.id'), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    original_filename = db.Column(db.String(255), nullable=True)
    file_path = db.Column(db.String(500), nullable=False)
    upload_date = db.Column(db.DateTime, default=datetime.utcnow)
    processed = db.Column(db.Boolean, default=False)
    extracted_text = db.Column(db.Text, nullable=True)
    document_type = db.Column(db.String(100), nullable=True)  # title, lender, real_estate, loan
    description = db.Column(db.Text, nullable=True)
    page_count = db.Column(db.Integer, nullable=True)
    
    # Real estate specific fields
    loan_type = db.Column(db.String(50), nullable=True)  # purchase, refinance, cash_out
    property_address = db.Column(db.String(500), nullable=True)
    loan_amount = db.Column(db.String(50), nullable=True)
    
    # Relationships
    user = db.relationship('User', backref='documents')
    sections = db.relationship('DocumentSection', backref='document', cascade='all, delete-orphan', lazy=True)
    chat_sessions = db.relationship('ChatSession', backref='document', cascade='all, delete-orphan', lazy=True)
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
    user_id = db.Column(db.String, db.ForeignKey('users.id'), nullable=False)
    session_name = db.Column(db.String(200), nullable=True)
    created_date = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    user = db.relationship('User', backref='chat_sessions')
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
    extracted = db.Column(db.Boolean, default=False)
    verified = db.Column(db.Boolean, default=False)  # User verified this requirement
    created_date = db.Column(db.DateTime, default=datetime.utcnow)


class ExtractionPackage(db.Model):
    __tablename__ = 'extraction_packages'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String, db.ForeignKey('users.id'), nullable=False)
    document_id = db.Column(db.Integer, db.ForeignKey('documents.id'), nullable=False)
    package_name = db.Column(db.String(200), nullable=False)
    package_type = db.Column(db.String(50), nullable=False)  # purchase, refinance, etc.
    sections_included = db.Column(db.Text, nullable=True)  # JSON list of section IDs
    generated_file_path = db.Column(db.String(500), nullable=True)
    created_date = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    user = db.relationship('User', backref='extraction_packages')
    document = db.relationship('Document', backref='extraction_packages')
