import os
import logging
from datetime import datetime
from pdf2image import convert_from_path
from PIL import Image
import base64
from io import BytesIO
from PyPDF2 import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from app import db
from models import Document, ExtractionPackage

logger = logging.getLogger(__name__)

class LoanPackageService:
    """Service for managing loan package creation and organization."""
    
    def __init__(self):
        self.uploads_dir = 'uploads'
        self.packages_dir = 'completed_packages'
        os.makedirs(self.packages_dir, exist_ok=True)
    
    def analyze_document_requirements(self, document):
        """
        Analyze document to determine if entire package or specific sections needed.
        Returns recommendation and detected requirements.
        """
        try:
            from requirement_extraction_service import extract_comprehensive_requirements
            
            # Extract requirements from first 5 pages
            first_pages_text = self._get_first_pages_text(document.extracted_text, 5)
            requirements = extract_comprehensive_requirements(first_pages_text)
            
            # Determine if entire document or specific sections
            recommendation = self._determine_package_type(requirements, document)
            
            return {
                'package_type': recommendation['type'],  # 'entire_document' or 'specific_sections'
                'confidence': recommendation['confidence'],
                'reasoning': recommendation['reasoning'],
                'detected_requirements': requirements.get('requirements', []),
                'suggested_pages': recommendation.get('pages', []),
                'lender_name': self._extract_lender_name(document.extracted_text),
                'buyer_name': self._extract_buyer_name(document.extracted_text)
            }
            
        except Exception as e:
            logger.error(f"Document analysis failed: {e}")
            return {
                'package_type': 'unknown',
                'confidence': 0.0,
                'reasoning': f'Analysis failed: {str(e)}',
                'detected_requirements': [],
                'suggested_pages': [],
                'lender_name': 'Unknown Lender',
                'buyer_name': 'Unknown Buyer'
            }
    
    def _get_first_pages_text(self, full_text, num_pages):
        """Extract text from first N pages."""
        pages = full_text.split('--- Page ')
        return ' '.join(pages[:num_pages + 1])
    
    def _determine_package_type(self, requirements, document):
        """Determine if entire document or specific sections are needed."""
        req_list = requirements.get('requirements', [])
        
        # Keywords that suggest entire document is needed
        entire_doc_keywords = [
            'entire package', 'complete file', 'all pages', 'full document',
            'complete loan package', 'all documentation', 'entire file'
        ]
        
        # Keywords that suggest specific sections
        specific_section_keywords = [
            'page', 'section', 'specific', 'only', 'extract', 'particular'
        ]
        
        entire_doc_score = 0
        specific_section_score = 0
        suggested_pages = []
        
        for req in req_list:
            text = req.get('requirement_text', '').lower()
            
            # Check for entire document indicators
            if any(keyword in text for keyword in entire_doc_keywords):
                entire_doc_score += 2
            
            # Check for specific section indicators
            if any(keyword in text for keyword in specific_section_keywords):
                specific_section_score += 1
                
            # Look for page references
            import re
            page_matches = re.findall(r'page\s*(\d+)', text)
            suggested_pages.extend([int(p) for p in page_matches])
        
        # Determine recommendation
        if entire_doc_score > specific_section_score:
            return {
                'type': 'entire_document',
                'confidence': 0.8 if entire_doc_score > 2 else 0.6,
                'reasoning': 'Requirements suggest entire document package is needed',
                'pages': list(range(1, document.page_count + 1)) if document.page_count else []
            }
        elif specific_section_score > 0 or suggested_pages:
            return {
                'type': 'specific_sections',
                'confidence': 0.7 if suggested_pages else 0.5,
                'reasoning': 'Requirements suggest specific sections/pages are needed',
                'pages': list(set(suggested_pages)) if suggested_pages else [1, 2, 3]  # Default to first 3 pages
            }
        else:
            # Default to specific sections for safety
            return {
                'type': 'specific_sections',
                'confidence': 0.4,
                'reasoning': 'Unable to determine clearly, defaulting to specific sections',
                'pages': [1, 2, 3]
            }
    
    def _extract_lender_name(self, text):
        """Extract lender company name from document text."""
        import re
        
        # Common lender name patterns
        lender_patterns = [
            r'(?:lender|loan from|financed by|mortgage company)[:\s]+([A-Z][A-Za-z\s&]+(?:Bank|Credit|Lending|Mortgage|Financial|Capital))',
            r'([A-Z][A-Za-z\s&]+(?:Bank|Credit|Lending|Mortgage|Financial|Capital))[:\s]+(?:lender|loan)',
            r'HOW TO CLOSE A LOAN FOR\s+([A-Z][A-Za-z\s&]+)',
            r'REQUIREMENTS FOR\s+([A-Z][A-Za-z\s&]+)',
        ]
        
        for pattern in lender_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                # Clean up the match
                lender = matches[0].strip()
                if len(lender) > 5 and len(lender) < 50:  # Reasonable length
                    return lender
        
        return "Unknown Lender"
    
    def _extract_buyer_name(self, text):
        """Extract buyer/borrower name from document text."""
        import re
        
        # Common buyer name patterns
        buyer_patterns = [
            r'(?:borrower|buyer|purchaser)[:\s]+([A-Z][a-z]+\s+[A-Z][a-z]+)',
            r'(?:loan for|property of|buyer)[:\s]+([A-Z][a-z]+\s+[A-Z][a-z]+)',
            r'Loan Number[:\s]+\d+[^\n]*(?:borrower|buyer)[:\s]+([A-Z][a-z]+\s+[A-Z][a-z]+)',
        ]
        
        for pattern in buyer_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                buyer = matches[0].strip()
                if len(buyer) > 5 and len(buyer) < 30:  # Reasonable length
                    return buyer
        
        return "Unknown Buyer"
    
    def get_page_previews(self, document, page_numbers):
        """
        Generate preview images of specific pages from the original scanned document.
        Returns base64 encoded images for frontend display.
        """
        try:
            previews = []
            
            # Convert PDF pages to images
            pdf_path = document.file_path
            if not os.path.exists(pdf_path):
                raise FileNotFoundError(f"PDF file not found: {pdf_path}")
            
            # Convert specific pages to images
            for page_num in page_numbers:
                try:
                    # Convert single page (page_num - 1 because pages are 0-indexed)
                    images = convert_from_path(
                        pdf_path, 
                        first_page=page_num, 
                        last_page=page_num,
                        dpi=150  # Good quality for preview
                    )
                    
                    if images:
                        # Convert to base64 for frontend
                        img = images[0]
                        buffer = BytesIO()
                        img.save(buffer, format='PNG')
                        img_str = base64.b64encode(buffer.getvalue()).decode()
                        
                        previews.append({
                            'page_number': page_num,
                            'image_data': f'data:image/png;base64,{img_str}',
                            'width': img.width,
                            'height': img.height
                        })
                        
                except Exception as page_error:
                    logger.warning(f"Failed to convert page {page_num}: {page_error}")
                    previews.append({
                        'page_number': page_num,
                        'image_data': None,
                        'error': str(page_error)
                    })
            
            return previews
            
        except Exception as e:
            logger.error(f"Page preview generation failed: {e}")
            return []
    
    def create_loan_package(self, document, selected_pages, package_name, lender_name, buyer_name):
        """
        Create a new loan package PDF from selected pages.
        """
        try:
            # Create new PDF with selected pages
            reader = PdfReader(document.file_path)
            writer = PdfWriter()
            
            # Add selected pages (convert to 0-indexed)
            for page_num in sorted(selected_pages):
                if 1 <= page_num <= len(reader.pages):
                    writer.add_page(reader.pages[page_num - 1])
            
            # Generate filename
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe_lender = "".join(c for c in lender_name if c.isalnum() or c in (' ', '-', '_')).strip()
            safe_buyer = "".join(c for c in buyer_name if c.isalnum() or c in (' ', '-', '_')).strip()
            
            filename = f"{safe_lender}_{safe_buyer}_{timestamp}.pdf"
            output_path = os.path.join(self.packages_dir, filename)
            
            # Save the new PDF
            with open(output_path, 'wb') as output_file:
                writer.write(output_file)
            
            # Create database record
            package = ExtractionPackage(
                user_id=document.user_id,
                document_id=document.id,
                package_name=package_name,
                package_type='loan_package',
                sections_included=str(selected_pages),  # Store as string for now
                generated_file_path=output_path
            )
            
            db.session.add(package)
            db.session.commit()
            
            return {
                'success': True,
                'package_id': package.id,
                'filename': filename,
                'file_path': output_path,
                'pages_included': selected_pages,
                'lender_name': lender_name,
                'buyer_name': buyer_name
            }
            
        except Exception as e:
            logger.error(f"Loan package creation failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_completed_packages(self, user_id):
        """Get all completed loan packages for a user, organized by lender and buyer."""
        try:
            packages = ExtractionPackage.query.filter_by(
                user_id=user_id,
                package_type='loan_package'
            ).order_by(ExtractionPackage.created_date.desc()).all()
            
            # Organize by lender and buyer
            organized = {}
            for package in packages:
                # Extract lender and buyer from filename or package name
                parts = package.package_name.split('_')
                lender = parts[0] if len(parts) > 0 else 'Unknown Lender'
                buyer = parts[1] if len(parts) > 1 else 'Unknown Buyer'
                
                key = f"{lender} - {buyer}"
                if key not in organized:
                    organized[key] = []
                
                organized[key].append({
                    'id': package.id,
                    'package_name': package.package_name,
                    'created_date': package.created_date.isoformat(),
                    'file_path': package.generated_file_path,
                    'pages_included': package.sections_included,
                    'lender_name': lender,
                    'buyer_name': buyer
                })
            
            return organized
            
        except Exception as e:
            logger.error(f"Failed to get completed packages: {e}")
            return {}