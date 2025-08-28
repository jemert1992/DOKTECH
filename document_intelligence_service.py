"""
Advanced Document Intelligence Service
Provides comprehensive document classification, layout analysis, and field extraction
"""

import os
import json
import logging
import re
from typing import Dict, List, Tuple, Optional, Any
from enum import Enum
import numpy as np
from PIL import Image
import io

logger = logging.getLogger(__name__)

class DocumentType(Enum):
    """Comprehensive document type classification"""
    DRIVERS_LICENSE = "drivers_license"
    STATE_ID = "state_id"
    PASSPORT = "passport"
    BANK_STATEMENT = "bank_statement"
    CHECK = "check"
    TAX_RETURN = "tax_return"
    PAYSTUB = "paystub"
    UTILITY_BILL = "utility_bill"
    LEASE_AGREEMENT = "lease_agreement"
    MORTGAGE_DOCUMENT = "mortgage_document"
    CREDIT_REPORT = "credit_report"
    INSURANCE_DOCUMENT = "insurance_document"
    BUSINESS_LICENSE = "business_license"
    PRE_QUALIFICATION_FORM = "pre_qualification_form"
    APPLICATION_FORM = "application_form"
    INVOICE = "invoice"
    RECEIPT = "receipt"
    CONTRACT = "contract"
    CERTIFICATION = "certification"
    UNKNOWN = "unknown"

class DocumentIntelligenceService:
    """Enhanced document analysis with specialized recognition for financial and identity documents"""
    
    def __init__(self):
        self.document_patterns = self._load_document_patterns()
        self.field_extractors = self._initialize_field_extractors()
        
    def _load_document_patterns(self) -> Dict[str, Dict[str, Any]]:
        """Load document recognition patterns and keywords"""
        return {
            DocumentType.DRIVERS_LICENSE.value: {
                'keywords': [
                    'driver license', 'drivers license', 'driver\'s license',
                    'class', 'endorsements', 'restrictions', 'motorcycle',
                    'commercial', 'cdl', 'vehicle', 'issued', 'expires',
                    'department of motor vehicles', 'dmv', 'state id',
                    'license number', 'ln:', 'lic#', 'dl#'
                ],
                'layout_features': [
                    'photo_present', 'barcode_present', 'magnetic_strip',
                    'small_card_format', 'government_seal'
                ],
                'required_fields': ['name', 'license_number', 'expiration_date', 'date_of_birth'],
                'ocr_config': {
                    'dpi': 300,
                    'contrast_boost': True,
                    'noise_reduction': True
                }
            },
            DocumentType.BANK_STATEMENT.value: {
                'keywords': [
                    'bank statement', 'account statement', 'checking account',
                    'savings account', 'balance', 'deposit', 'withdrawal',
                    'transaction', 'beginning balance', 'ending balance',
                    'monthly statement', 'account number', 'routing number',
                    'federal credit union', 'bank', 'credit union'
                ],
                'layout_features': [
                    'tabular_data', 'date_columns', 'amount_columns',
                    'running_balance', 'bank_header'
                ],
                'required_fields': ['account_number', 'statement_period', 'ending_balance'],
                'ocr_config': {
                    'dpi': 200,
                    'table_detection': True,
                    'number_recognition': True
                }
            },
            DocumentType.CHECK.value: {
                'keywords': [
                    'pay to the order of', 'dollars', 'memo', 'for',
                    'routing number', 'account number', 'check number',
                    'void', 'voided', 'specimen', 'sample'
                ],
                'layout_features': [
                    'micr_line', 'signature_line', 'amount_box',
                    'date_field', 'payee_field'
                ],
                'required_fields': ['routing_number', 'account_number', 'check_number'],
                'ocr_config': {
                    'dpi': 300,
                    'micr_recognition': True,
                    'line_detection': True
                }
            },
            DocumentType.PRE_QUALIFICATION_FORM.value: {
                'keywords': [
                    'pre-qualification', 'prequalification', 'application form',
                    'business information', 'owner information', 'ein',
                    'tax id', 'annual sales', 'cash advance', 'loan',
                    'funding', 'merchant', 'business legal name', 'dba'
                ],
                'layout_features': [
                    'form_fields', 'checkboxes', 'signature_lines',
                    'table_layout', 'section_headers'
                ],
                'required_fields': ['business_name', 'ein', 'owner_name', 'amount_requested'],
                'ocr_config': {
                    'dpi': 200,
                    'form_detection': True,
                    'checkbox_recognition': True
                }
            },
            DocumentType.TAX_RETURN.value: {
                'keywords': [
                    'form 1040', '1040', 'tax return', 'irs', 'adjusted gross income',
                    'taxable income', 'federal income tax', 'schedule',
                    'w-2', 'w2', '1099', 'tax year', 'social security number'
                ],
                'layout_features': [
                    'irs_form_structure', 'line_numbers', 'tax_tables',
                    'form_header', 'signature_section'
                ],
                'required_fields': ['tax_year', 'taxpayer_name', 'ssn', 'agi'],
                'ocr_config': {
                    'dpi': 200,
                    'form_detection': True,
                    'number_recognition': True
                }
            },
            DocumentType.PAYSTUB.value: {
                'keywords': [
                    'pay stub', 'paystub', 'earnings statement', 'payroll',
                    'gross pay', 'net pay', 'deductions', 'year to date',
                    'ytd', 'federal tax', 'state tax', 'social security',
                    'medicare', 'pay period', 'hours worked'
                ],
                'layout_features': [
                    'pay_period_header', 'earnings_table', 'deductions_table',
                    'ytd_columns', 'employer_info'
                ],
                'required_fields': ['employer', 'employee_name', 'pay_period', 'gross_pay'],
                'ocr_config': {
                    'dpi': 200,
                    'table_detection': True,
                    'number_recognition': True
                }
            }
        }
    
    def _initialize_field_extractors(self) -> Dict[str, callable]:
        """Initialize field extraction functions for each document type"""
        return {
            DocumentType.DRIVERS_LICENSE.value: self._extract_drivers_license_fields,
            DocumentType.BANK_STATEMENT.value: self._extract_bank_statement_fields,
            DocumentType.CHECK.value: self._extract_check_fields,
            DocumentType.PRE_QUALIFICATION_FORM.value: self._extract_form_fields,
            DocumentType.TAX_RETURN.value: self._extract_tax_return_fields,
            DocumentType.PAYSTUB.value: self._extract_paystub_fields
        }
    
    def classify_document(self, text: str, image_analysis: Optional[Dict] = None) -> Tuple[DocumentType, float]:
        """
        Advanced document classification using multiple signals
        Returns document type and confidence score
        """
        text_lower = text.lower()
        scores = {}
        
        # Score each document type based on keyword matches
        for doc_type, patterns in self.document_patterns.items():
            score = 0
            keyword_matches = 0
            
            # Count keyword matches
            for keyword in patterns['keywords']:
                if keyword.lower() in text_lower:
                    keyword_matches += 1
                    # Weight more specific keywords higher
                    if len(keyword.split()) > 2:
                        score += 3
                    elif len(keyword.split()) > 1:
                        score += 2
                    else:
                        score += 1
            
            # Bonus for multiple keyword matches
            if keyword_matches > 3:
                score += keyword_matches * 2
            
            # Check for required fields presence
            required_fields_found = 0
            for field in patterns['required_fields']:
                if self._field_likely_present(text_lower, field):
                    required_fields_found += 1
            
            # Strong bonus for required fields
            field_ratio = required_fields_found / len(patterns['required_fields'])
            score += field_ratio * 20
            
            scores[doc_type] = score
        
        # Find best match
        if not scores or max(scores.values()) == 0:
            return DocumentType.UNKNOWN, 0.0
        
        best_type = max(scores, key=scores.get)
        best_score = scores[best_type]
        
        # Normalize confidence (0-1 scale)
        max_possible_score = 50  # Rough estimate of max possible score
        confidence = min(best_score / max_possible_score, 1.0)
        
        # Apply confidence thresholds
        if confidence < 0.3:
            return DocumentType.UNKNOWN, confidence
        
        return DocumentType(best_type), confidence
    
    def _field_likely_present(self, text: str, field_name: str) -> bool:
        """Check if a field is likely present in the text"""
        field_patterns = {
            'name': [r'name\s*:', r'first\s+name', r'last\s+name', r'full\s+name'],
            'license_number': [r'license\s*#', r'lic\s*#', r'dl\s*#', r'license\s*number'],
            'account_number': [r'account\s*#', r'account\s*number', r'acct\s*#'],
            'routing_number': [r'routing\s*#', r'routing\s*number', r'rt\s*#'],
            'ein': [r'ein\s*:', r'tax\s*id', r'employer\s*id'],
            'ssn': [r'ssn\s*:', r'social\s*security', r'ss\s*#'],
            'amount_requested': [r'amount\s*requested', r'loan\s*amount', r'funding\s*amount'],
            'expiration_date': [r'expires', r'exp\s*date', r'expiration'],
            'date_of_birth': [r'dob\s*:', r'date\s*of\s*birth', r'birth\s*date']
        }
        
        patterns = field_patterns.get(field_name, [field_name])
        for pattern in patterns:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        return False
    
    def extract_document_fields(self, document_type: DocumentType, text: str) -> Dict[str, Any]:
        """Extract structured fields from document based on its type"""
        if document_type.value in self.field_extractors:
            return self.field_extractors[document_type.value](text)
        return {}
    
    def _extract_drivers_license_fields(self, text: str) -> Dict[str, Any]:
        """Extract fields specific to driver's licenses"""
        fields = {}
        
        # License Number
        license_patterns = [
            r'(?:license\s*#|lic\s*#|dl\s*#|license\s*number)\s*:?\s*([A-Z0-9\-]+)',
            r'(?:^|\n)([A-Z]{1,2}\d{6,12})',  # Common format: letter(s) followed by digits
            r'(\d{8,12})'  # Numeric license numbers
        ]
        for pattern in license_patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
            if match:
                fields['license_number'] = match.group(1).strip()
                break
        
        # Name extraction
        name_patterns = [
            r'(?:name|ln)\s*:?\s*([A-Z][A-Z\s]+)',
            r'(?:^|\n)([A-Z]{2,}\s+[A-Z]{2,}(?:\s+[A-Z]{1,2})?)',  # LAST FIRST MI format
        ]
        for pattern in name_patterns:
            match = re.search(pattern, text, re.MULTILINE)
            if match:
                fields['name'] = match.group(1).strip()
                break
        
        # Date of Birth
        dob_patterns = [
            r'(?:dob|date\s*of\s*birth|birth\s*date)\s*:?\s*(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4})',
            r'(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{4})'
        ]
        for pattern in dob_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                fields['date_of_birth'] = match.group(1).strip()
                break
        
        # Expiration Date
        exp_patterns = [
            r'(?:exp|expires|expiration)\s*:?\s*(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4})',
        ]
        for pattern in exp_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                fields['expiration_date'] = match.group(1).strip()
                break
        
        # State
        state_pattern = r'(?:state|st)\s*:?\s*([A-Z]{2})'
        match = re.search(state_pattern, text, re.IGNORECASE)
        if match:
            fields['state'] = match.group(1).upper()
        
        return fields
    
    def _extract_bank_statement_fields(self, text: str) -> Dict[str, Any]:
        """Extract fields from bank statements"""
        fields = {}
        
        # Account Number
        account_patterns = [
            r'(?:account\s*#|account\s*number|acct\s*#)\s*:?\s*([0-9\-X*]+)',
            r'(?:^|\n).*(\d{4,20}).*(?:checking|savings)',
        ]
        for pattern in account_patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
            if match:
                fields['account_number'] = match.group(1).strip()
                break
        
        # Statement Period
        period_patterns = [
            r'(?:statement\s*period|period\s*ending|as\s*of)\s*:?\s*(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4})',
            r'(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{4})\s*(?:to|through|\-)\s*(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{4})'
        ]
        for pattern in period_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                if match.lastindex == 2:  # Range format
                    fields['statement_period'] = f"{match.group(1)} to {match.group(2)}"
                else:
                    fields['statement_period'] = match.group(1).strip()
                break
        
        # Ending Balance
        balance_patterns = [
            r'(?:ending\s*balance|final\s*balance|balance)\s*:?\s*\$?([\d,]+\.?\d*)',
            r'\$\s*([\d,]+\.\d{2})\s*(?:ending|final|balance)'
        ]
        for pattern in balance_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                fields['ending_balance'] = match.group(1).strip()
                break
        
        # Bank Name
        bank_patterns = [
            r'(?:^|\n)([A-Z][A-Z\s]+(?:bank|credit\s*union|financial))',
            r'([A-Z][A-Z\s]+)\s*(?:bank|credit\s*union)'
        ]
        for pattern in bank_patterns:
            match = re.search(pattern, text, re.MULTILINE)
            if match:
                fields['bank_name'] = match.group(1).strip()
                break
        
        return fields
    
    def _extract_check_fields(self, text: str) -> Dict[str, Any]:
        """Extract fields from checks"""
        fields = {}
        
        # Routing Number (9 digits)
        routing_pattern = r'(?:routing|rt)\s*#?\s*:?\s*(\d{9})'
        match = re.search(routing_pattern, text, re.IGNORECASE)
        if match:
            fields['routing_number'] = match.group(1)
        
        # Account Number
        account_patterns = [
            r'(?:account|acct)\s*#?\s*:?\s*(\d{8,17})',
            r'(?:^|\n).*(\d{10,17}).*account'
        ]
        for pattern in account_patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
            if match:
                fields['account_number'] = match.group(1).strip()
                break
        
        # Check Number
        check_patterns = [
            r'(?:check|ck)\s*#?\s*:?\s*(\d{3,6})',
            r'(?:^|\n)(\d{3,6})(?:\s|$)'  # Standalone number at start of line
        ]
        for pattern in check_patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
            if match:
                fields['check_number'] = match.group(1).strip()
                break
        
        # Void status
        if re.search(r'void|voided|specimen|sample', text, re.IGNORECASE):
            fields['is_voided'] = True
        else:
            fields['is_voided'] = False
        
        return fields
    
    def _extract_form_fields(self, text: str) -> Dict[str, Any]:
        """Extract fields from pre-qualification and application forms"""
        fields = {}
        
        # Business Name
        business_patterns = [
            r'(?:business\s*legal\s*name|company\s*name|business\s*name)\s*:?\s*([A-Z][A-Za-z\s&,.]+)',
            r'(?:^|\n)([A-Z][A-Za-z\s&,.]+ LLC|[A-Z][A-Za-z\s&,.]+ Inc|[A-Z][A-Za-z\s&,.]+ Corp)'
        ]
        for pattern in business_patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
            if match:
                fields['business_name'] = match.group(1).strip()
                break
        
        # EIN
        ein_patterns = [
            r'(?:ein|tax\s*id|employer\s*id)\s*:?\s*(\d{2}\-\d{7})',
            r'(\d{2}\-\d{7})'
        ]
        for pattern in ein_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                fields['ein'] = match.group(1).strip()
                break
        
        # Owner Name
        owner_patterns = [
            r'(?:owner|officer)\s*name\s*:?\s*([A-Z][A-Za-z\s]+)',
            r'(?:^|\n)([A-Z][a-z]+ [A-Z][a-z]+)(?:\s|$)'
        ]
        for pattern in owner_patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
            if match:
                fields['owner_name'] = match.group(1).strip()
                break
        
        # Amount Requested
        amount_patterns = [
            r'(?:amount\s*requested|loan\s*amount|funding)\s*:?\s*\$?([\d,]+)',
            r'\$\s*([\d,]+)\s*(?:requested|amount)'
        ]
        for pattern in amount_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                fields['amount_requested'] = match.group(1).strip()
                break
        
        # Annual Sales
        sales_patterns = [
            r'(?:annual\s*sales|gross\s*sales|yearly\s*sales)\s*:?\s*\$?([\d,]+)',
            r'(?:sales|revenue)\s*:?\s*\$\s*([\d,]+)'
        ]
        for pattern in sales_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                fields['annual_sales'] = match.group(1).strip()
                break
        
        return fields
    
    def _extract_tax_return_fields(self, text: str) -> Dict[str, Any]:
        """Extract fields from tax returns"""
        fields = {}
        
        # Tax Year
        year_pattern = r'(?:tax\s*year|year)\s*:?\s*(\d{4})'
        match = re.search(year_pattern, text, re.IGNORECASE)
        if match:
            fields['tax_year'] = match.group(1)
        
        # AGI (Adjusted Gross Income)
        agi_patterns = [
            r'(?:adjusted\s*gross\s*income|agi)\s*:?\s*\$?([\d,]+)',
            r'line\s*11.*\$\s*([\d,]+)'  # Common AGI line on 1040
        ]
        for pattern in agi_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                fields['agi'] = match.group(1).strip()
                break
        
        # Taxpayer Name
        name_pattern = r'(?:name|taxpayer)\s*:?\s*([A-Z][A-Za-z\s]+)'
        match = re.search(name_pattern, text, re.IGNORECASE)
        if match:
            fields['taxpayer_name'] = match.group(1).strip()
        
        # SSN
        ssn_pattern = r'(?:ssn|social\s*security)\s*:?\s*(\d{3}\-\d{2}\-\d{4})'
        match = re.search(ssn_pattern, text, re.IGNORECASE)
        if match:
            fields['ssn'] = match.group(1)
        
        return fields
    
    def _extract_paystub_fields(self, text: str) -> Dict[str, Any]:
        """Extract fields from paystubs"""
        fields = {}
        
        # Employer
        employer_patterns = [
            r'(?:employer|company)\s*:?\s*([A-Z][A-Za-z\s&,]+)',
            r'(?:^|\n)([A-Z][A-Za-z\s&,]+ Inc|[A-Z][A-Za-z\s&,]+ LLC|[A-Z][A-Za-z\s&,]+ Corp)'
        ]
        for pattern in employer_patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
            if match:
                fields['employer'] = match.group(1).strip()
                break
        
        # Employee Name
        employee_patterns = [
            r'(?:employee|name)\s*:?\s*([A-Z][A-Za-z\s,]+)',
            r'(?:^|\n)([A-Z][a-z]+ [A-Z][a-z]+)(?:\s|$)'
        ]
        for pattern in employee_patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
            if match:
                fields['employee_name'] = match.group(1).strip()
                break
        
        # Pay Period
        period_patterns = [
            r'(?:pay\s*period|period\s*ending)\s*:?\s*(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4})',
            r'(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{4})\s*(?:to|through|\-)\s*(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{4})'
        ]
        for pattern in period_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                if match.lastindex == 2:
                    fields['pay_period'] = f"{match.group(1)} to {match.group(2)}"
                else:
                    fields['pay_period'] = match.group(1).strip()
                break
        
        # Gross Pay
        gross_patterns = [
            r'(?:gross\s*pay|total\s*gross)\s*:?\s*\$?([\d,]+\.?\d*)',
            r'gross.*\$\s*([\d,]+\.\d{2})'
        ]
        for pattern in gross_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                fields['gross_pay'] = match.group(1).strip()
                break
        
        # Net Pay
        net_patterns = [
            r'(?:net\s*pay|take\s*home)\s*:?\s*\$?([\d,]+\.?\d*)',
            r'net.*\$\s*([\d,]+\.\d{2})'
        ]
        for pattern in net_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                fields['net_pay'] = match.group(1).strip()
                break
        
        return fields
    
    def get_ocr_configuration(self, document_type: DocumentType) -> Dict[str, Any]:
        """Get optimized OCR configuration for specific document type"""
        if document_type.value in self.document_patterns:
            return self.document_patterns[document_type.value]['ocr_config']
        
        # Default configuration
        return {
            'dpi': 200,
            'contrast_boost': False,
            'noise_reduction': False
        }
    
    def analyze_document_layout(self, image_bytes: bytes) -> Dict[str, Any]:
        """Analyze document layout and structure (placeholder for future enhancement)"""
        # This could be enhanced with computer vision libraries like OpenCV
        # to detect tables, forms, signature areas, etc.
        return {
            'has_tables': False,
            'has_forms': False,
            'has_signatures': False,
            'text_regions': [],
            'image_regions': []
        }

# Initialize global service instance
document_intelligence = DocumentIntelligenceService()