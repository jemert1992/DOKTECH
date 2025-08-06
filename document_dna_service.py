"""
Document DNA Service - Creates visual fingerprints for documents
Provides instant visual summary of key extracted fields, status indicators, and flags
"""

import json
import re
from datetime import datetime
from typing import Dict, List, Any, Optional
import logging

logger = logging.getLogger(__name__)

class DocumentDNA:
    """Service for creating and managing Document DNA fingerprints."""
    
    def __init__(self):
        self.field_patterns = {
            'loan_amount': [
                r'\$[\d,]+\.?\d*',
                r'loan amount:?\s*\$?[\d,]+',
                r'principal:?\s*\$?[\d,]+'
            ],
            'interest_rate': [
                r'\d+\.?\d*\s*%\s*(?:interest|rate)',
                r'(?:rate|apr):?\s*\d+\.?\d*%?'
            ],
            'property_address': [
                r'\d+\s+[A-Za-z\s]+(?:street|st|avenue|ave|road|rd|drive|dr|lane|ln|way|circle|cir|court|ct|place|pl)',
                r'property(?:\s+address)?:?\s*(.+?)(?:\n|\.|,)'
            ],
            'borrower_name': [
                r'borrower:?\s*([A-Z][a-z]+\s+[A-Z][a-z]+)',
                r'applicant:?\s*([A-Z][a-z]+\s+[A-Z][a-z]+)'
            ],
            'closing_date': [
                r'closing\s+date:?\s*(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})',
                r'settlement\s+date:?\s*(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})',
                r'(?:closing|settlement).*?(\w+\s+\d{1,2},?\s+\d{4})'
            ],
            'loan_term': [
                r'(\d+)\s*year\s*(?:loan|term|mortgage)',
                r'term:?\s*(\d+)\s*(?:years?|months?)'
            ],
            'lender_name': [
                r'lender:?\s*([A-Z][A-Za-z\s&.]+?)(?:\n|,|\.|$)',
                r'(?:from|by)\s+([A-Z][A-Za-z\s&.]+?)\s*(?:bank|lending|mortgage|financial)'
            ],
            'appraisal_value': [
                r'apprais(?:al|ed)\s+value:?\s*\$?[\d,]+',
                r'(?:market|fair)\s+value:?\s*\$?[\d,]+'
            ],
            'down_payment': [
                r'down\s+payment:?\s*\$?[\d,]+',
                r'initial\s+payment:?\s*\$?[\d,]+'
            ]
        }
        
        self.required_fields = {
            'loan_amount', 'property_address', 'borrower_name', 'closing_date', 'lender_name'
        }
        
        self.field_labels = {
            'loan_amount': 'Loan Amount',
            'interest_rate': 'Interest Rate',
            'property_address': 'Property Address',
            'borrower_name': 'Borrower Name',
            'closing_date': 'Closing Date',
            'loan_term': 'Loan Term',
            'lender_name': 'Lender',
            'appraisal_value': 'Appraisal Value',
            'down_payment': 'Down Payment'
        }
        
        self.field_icons = {
            'loan_amount': 'fa-dollar-sign',
            'interest_rate': 'fa-percentage',
            'property_address': 'fa-home',
            'borrower_name': 'fa-user',
            'closing_date': 'fa-calendar-alt',
            'loan_term': 'fa-clock',
            'lender_name': 'fa-university',
            'appraisal_value': 'fa-chart-line',
            'down_payment': 'fa-arrow-down'
        }
    
    def extract_field_value(self, text: str, field_type: str) -> Optional[Dict[str, Any]]:
        """Extract a specific field value from document text."""
        if field_type not in self.field_patterns:
            return None
        
        patterns = self.field_patterns[field_type]
        best_match = None
        best_confidence = 0
        
        for pattern in patterns:
            matches = re.finditer(pattern, text, re.IGNORECASE | re.MULTILINE)
            for match in matches:
                # Calculate confidence based on pattern specificity and context
                confidence = self._calculate_confidence(match, pattern, text)
                if confidence > best_confidence:
                    best_confidence = confidence
                    value = match.group(1) if match.groups() else match.group(0)
                    best_match = {
                        'value': self._clean_value(value, field_type),
                        'confidence': confidence,
                        'position': match.start(),
                        'context': text[max(0, match.start()-50):match.end()+50]
                    }
        
        return best_match
    
    def _calculate_confidence(self, match, pattern: str, text: str) -> float:
        """Calculate confidence score for a field match."""
        confidence = 60  # Base confidence
        
        # Higher confidence for more specific patterns
        if ':' in pattern or 'amount' in pattern.lower():
            confidence += 20
        
        # Check context quality
        context_start = max(0, match.start() - 100)
        context_end = min(len(text), match.end() + 100)
        context = text[context_start:context_end].lower()
        
        # Boost confidence for good context keywords
        good_keywords = ['loan', 'mortgage', 'lending', 'borrower', 'property', 'closing']
        for keyword in good_keywords:
            if keyword in context:
                confidence += 5
                
        # Reduce confidence for bad context
        bad_keywords = ['example', 'sample', 'template', 'draft']
        for keyword in bad_keywords:
            if keyword in context:
                confidence -= 15
                
        return min(100, max(0, confidence))
    
    def _clean_value(self, value: str, field_type: str) -> str:
        """Clean and format extracted values."""
        value = value.strip()
        
        if field_type in ['loan_amount', 'appraisal_value', 'down_payment']:
            # Clean currency values
            value = re.sub(r'[^\d,.]', '', value)
            if value and not value.startswith('$'):
                value = '$' + value
                
        elif field_type == 'interest_rate':
            # Clean percentage values
            value = re.sub(r'[^\d.]', '', value)
            if value and not value.endswith('%'):
                value = value + '%'
                
        elif field_type == 'property_address':
            # Clean address format
            value = ' '.join(value.split())
            
        elif field_type in ['borrower_name', 'lender_name']:
            # Clean name format
            value = ' '.join(word.capitalize() for word in value.split())
            
        return value
    
    def create_document_dna(self, document_text: str, existing_fields: List[Dict] = None) -> Dict[str, Any]:
        """Create a comprehensive Document DNA fingerprint."""
        logger.info("Creating Document DNA fingerprint")
        
        dna_fields = []
        extracted_count = 0
        high_confidence_count = 0
        low_confidence_count = 0
        
        # Extract all field types
        for field_type, label in self.field_labels.items():
            field_data = self.extract_field_value(document_text, field_type)
            
            if field_data:
                extracted_count += 1
                if field_data['confidence'] >= 85:
                    high_confidence_count += 1
                elif field_data['confidence'] < 70:
                    low_confidence_count += 1
                    
                dna_field = {
                    'field_type': field_type,
                    'label': label,
                    'value': field_data['value'],
                    'confidence': field_data['confidence'],
                    'required': field_type in self.required_fields,
                    'status': 'extracted',
                    'icon': self.field_icons.get(field_type, 'fa-info-circle'),
                    'low_confidence': field_data['confidence'] < 70,
                    'position': field_data['position'],
                    'context': field_data['context']
                }
            else:
                dna_field = {
                    'field_type': field_type,
                    'label': label,
                    'value': '',
                    'confidence': 0,
                    'required': field_type in self.required_fields,
                    'status': 'missing',
                    'icon': self.field_icons.get(field_type, 'fa-info-circle'),
                    'low_confidence': True,
                    'position': -1,
                    'context': ''
                }
            
            dna_fields.append(dna_field)
        
        # Calculate completion metrics
        required_fields_found = sum(1 for f in dna_fields if f['required'] and f['status'] == 'extracted')
        total_required = len(self.required_fields)
        completion_percentage = (required_fields_found / total_required) * 100 if total_required > 0 else 0
        
        # Generate flags and alerts
        flags = self._generate_flags(dna_fields, document_text)
        
        # Create wisdom bubbles
        wisdom_bubbles = self._generate_wisdom_bubbles(dna_fields, flags)
        
        # Generate document fingerprint
        fingerprint_hash = self._generate_fingerprint_hash(dna_fields)
        
        dna_summary = {
            'fingerprint_id': fingerprint_hash,
            'created_at': datetime.now().isoformat(),
            'fields': dna_fields,
            'metrics': {
                'total_fields': len(dna_fields),
                'extracted_fields': extracted_count,
                'required_fields_found': required_fields_found,
                'total_required_fields': total_required,
                'completion_percentage': completion_percentage,
                'high_confidence_count': high_confidence_count,
                'low_confidence_count': low_confidence_count
            },
            'status': {
                'all_required_complete': completion_percentage == 100,
                'ready_for_review': completion_percentage >= 80 and low_confidence_count == 0,
                'needs_attention': low_confidence_count > 0 or completion_percentage < 60
            },
            'flags': flags,
            'wisdom_bubbles': wisdom_bubbles,
            'document_health_score': self._calculate_health_score(dna_fields, flags)
        }
        
        logger.info(f"Document DNA created - Health Score: {dna_summary['document_health_score']}, "
                   f"Completion: {completion_percentage:.1f}%, Flags: {len(flags)}")
        
        return dna_summary
    
    def _generate_flags(self, fields: List[Dict], document_text: str) -> List[Dict]:
        """Generate warning flags and alerts."""
        flags = []
        
        # Missing required fields
        missing_required = [f for f in fields if f['required'] and f['status'] == 'missing']
        if missing_required:
            flags.append({
                'type': 'error',
                'icon': 'fa-exclamation-triangle',
                'title': 'Missing Required Fields',
                'message': f"{len(missing_required)} required fields not found",
                'fields': [f['label'] for f in missing_required],
                'priority': 'high'
            })
        
        # Low confidence extractions
        low_confidence = [f for f in fields if f['status'] == 'extracted' and f['low_confidence']]
        if low_confidence:
            flags.append({
                'type': 'warning',
                'icon': 'fa-exclamation-circle',
                'title': 'Low Confidence Extractions',
                'message': f"{len(low_confidence)} fields need review",
                'fields': [f['label'] for f in low_confidence],
                'priority': 'medium'
            })
        
        # Check for potential data inconsistencies
        loan_amount = next((f for f in fields if f['field_type'] == 'loan_amount' and f['value']), None)
        appraisal_value = next((f for f in fields if f['field_type'] == 'appraisal_value' and f['value']), None)
        
        if loan_amount and appraisal_value:
            try:
                loan_val = float(re.sub(r'[^\d.]', '', loan_amount['value']))
                appraisal_val = float(re.sub(r'[^\d.]', '', appraisal_value['value']))
                
                if loan_val > appraisal_val:
                    flags.append({
                        'type': 'warning',
                        'icon': 'fa-chart-line',
                        'title': 'Loan-to-Value Alert',
                        'message': 'Loan amount exceeds appraisal value',
                        'priority': 'medium'
                    })
            except ValueError:
                pass
        
        # Check for signature requirements
        signature_keywords = ['signature', 'signed', 'notarized', 'witnessed']
        has_signatures = any(keyword in document_text.lower() for keyword in signature_keywords)
        if not has_signatures:
            flags.append({
                'type': 'info',
                'icon': 'fa-pen',
                'title': 'Signature Status',
                'message': 'No signature references found',
                'priority': 'low'
            })
        
        return flags
    
    def _generate_wisdom_bubbles(self, fields: List[Dict], flags: List[Dict]) -> List[Dict]:
        """Generate AI wisdom bubbles with helpful context."""
        bubbles = []
        
        # Loan amount context
        loan_field = next((f for f in fields if f['field_type'] == 'loan_amount' and f['value']), None)
        if loan_field:
            try:
                amount = float(re.sub(r'[^\d.]', '', loan_field['value']))
                if amount > 1000000:
                    bubbles.append({
                        'type': 'info',
                        'icon': 'fa-lightbulb',
                        'title': 'Jumbo Loan',
                        'message': 'This appears to be a jumbo loan (>$1M). Additional documentation may be required.',
                        'field': 'loan_amount'
                    })
            except ValueError:
                pass
        
        # Interest rate context
        rate_field = next((f for f in fields if f['field_type'] == 'interest_rate' and f['value']), None)
        if rate_field:
            try:
                rate = float(re.sub(r'[^\d.]', '', rate_field['value']))
                if rate > 8:
                    bubbles.append({
                        'type': 'warning',
                        'icon': 'fa-chart-line',
                        'title': 'High Interest Rate',
                        'message': f'{rate}% is above typical market rates. Verify this is accurate.',
                        'field': 'interest_rate'
                    })
            except ValueError:
                pass
        
        # Add general completion wisdom
        extracted_fields = [f for f in fields if f['status'] == 'extracted']
        if len(extracted_fields) >= 7:
            bubbles.append({
                'type': 'success',
                'icon': 'fa-check-circle',
                'title': 'Well-Documented',
                'message': 'This document contains comprehensive loan information.',
                'field': 'general'
            })
        
        return bubbles
    
    def _generate_fingerprint_hash(self, fields: List[Dict]) -> str:
        """Generate a unique fingerprint hash for the document DNA."""
        field_string = ''.join([
            f"{f['field_type']}:{f['value']}:{f['confidence']}" for f in fields if f['value']
        ])
        
        # Simple hash based on content
        hash_value = hash(field_string) & 0x7FFFFFFF  # Keep positive
        return f"DNA_{hash_value:08X}"
    
    def _calculate_health_score(self, fields: List[Dict], flags: List[Dict]) -> int:
        """Calculate overall document health score (0-100)."""
        score = 100
        
        # Deduct for missing required fields
        missing_required = sum(1 for f in fields if f['required'] and f['status'] == 'missing')
        score -= missing_required * 15
        
        # Deduct for low confidence fields
        low_confidence = sum(1 for f in fields if f['status'] == 'extracted' and f['low_confidence'])
        score -= low_confidence * 8
        
        # Deduct for high priority flags
        high_priority_flags = sum(1 for f in flags if f.get('priority') == 'high')
        score -= high_priority_flags * 10
        
        # Deduct for medium priority flags
        medium_priority_flags = sum(1 for f in flags if f.get('priority') == 'medium')
        score -= medium_priority_flags * 5
        
        return max(0, min(100, score))
    
    def update_field_correction(self, dna_data: Dict, field_type: str, new_value: str, confidence: int = 100) -> Dict:
        """Update DNA with user field correction."""
        if 'fields' not in dna_data:
            return dna_data
        
        for field in dna_data['fields']:
            if field['field_type'] == field_type:
                field['value'] = new_value
                field['confidence'] = confidence
                field['status'] = 'corrected' if new_value else 'missing'
                field['low_confidence'] = False
                break
        
        # Recalculate metrics and health score
        dna_data['metrics'] = self._recalculate_metrics(dna_data['fields'])
        dna_data['document_health_score'] = self._calculate_health_score(dna_data['fields'], dna_data['flags'])
        dna_data['updated_at'] = datetime.now().isoformat()
        
        return dna_data
    
    def _recalculate_metrics(self, fields: List[Dict]) -> Dict:
        """Recalculate DNA metrics after field updates."""
        extracted_count = sum(1 for f in fields if f['status'] in ['extracted', 'corrected'] and f['value'])
        required_fields_found = sum(1 for f in fields if f['required'] and f['status'] in ['extracted', 'corrected'] and f['value'])
        total_required = len(self.required_fields)
        completion_percentage = (required_fields_found / total_required) * 100 if total_required > 0 else 0
        
        high_confidence_count = sum(1 for f in fields if f['confidence'] >= 85 and f['value'])
        low_confidence_count = sum(1 for f in fields if f['confidence'] < 70 and f['value'])
        
        return {
            'total_fields': len(fields),
            'extracted_fields': extracted_count,
            'required_fields_found': required_fields_found,
            'total_required_fields': total_required,
            'completion_percentage': completion_percentage,
            'high_confidence_count': high_confidence_count,
            'low_confidence_count': low_confidence_count
        }

# Global DNA service instance
dna_service = DocumentDNA()