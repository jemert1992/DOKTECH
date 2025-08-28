import os
import logging
from PIL import Image
import pytesseract
from pdf2image import convert_from_path
import tempfile
import subprocess
import io
from google_vision_service import vision_service
from document_intelligence_service import document_intelligence, DocumentType

logger = logging.getLogger(__name__)

# Set tesseract path explicitly
TESSERACT_PATH = None
try:
    # Find tesseract executable
    tesseract_path = subprocess.check_output(['which', 'tesseract']).decode().strip()
    pytesseract.pytesseract.tesseract_cmd = tesseract_path
    TESSERACT_PATH = tesseract_path
    logger.info(f"Tesseract found at: {tesseract_path}")
except Exception as e:
    logger.warning(f"Could not find tesseract path: {e}")
    # Try common paths
    for path in ['/usr/bin/tesseract', '/usr/local/bin/tesseract', '/opt/homebrew/bin/tesseract']:
        if os.path.exists(path):
            pytesseract.pytesseract.tesseract_cmd = path
            TESSERACT_PATH = path
            logger.info(f"Using tesseract at: {path}")
            break

def extract_text_from_pdf(pdf_path, use_google_vision=True, fast_mode=False):
    """Extract text from PDF - simplified to get actual readable content."""
    try:
        logger.info(f"Starting OCR processing for: {pdf_path}")
        
        # Skip all the classification nonsense - just extract text properly
        logger.info("Converting PDF to high-resolution images for OCR...")
        
        # Use high DPI for bank statements to capture small text
        images = convert_from_path(pdf_path, dpi=300, fmt='jpeg')
        logger.info(f"Converted PDF to {len(images)} images at 300 DPI")
        
        extracted_text = []
        
        for i, image in enumerate(images):
            logger.info(f"Processing page {i+1}/{len(images)}")
            
            try:
                # Convert image to RGB for processing
                processed_image = image.convert('RGB')
                
                page_text = ""
                
                # Try Google Vision API first (much better for financial documents)
                if use_google_vision:
                    try:
                        # Convert PIL image to bytes for Google Vision
                        img_byte_arr = io.BytesIO()
                        processed_image.save(img_byte_arr, format='PNG', optimize=True)
                        img_bytes = img_byte_arr.getvalue()
                        
                        # Use Google Vision for OCR
                        vision_result = vision_service.analyze_document_advanced(img_bytes)
                        
                        if vision_result and vision_result.get('text'):
                            page_text = vision_result['text']
                            logger.info(f"Google Vision extracted {len(page_text)} characters from page {i+1}")
                        else:
                            logger.warning(f"Google Vision returned empty result for page {i+1}")
                            use_google_vision = False  # Fallback to Tesseract for remaining pages
                            
                    except Exception as vision_error:
                        logger.warning(f"Google Vision failed for page {i+1}: {vision_error}")
                        use_google_vision = False  # Fallback to Tesseract
                
                # Fallback to Tesseract if Google Vision failed
                if not page_text:
                    text = pytesseract.image_to_string(
                        processed_image, 
                        lang='eng',
                        timeout=60,  # Generous timeout
                        config='--psm 6 --oem 3 -c tessedit_char_whitelist=0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz .,()-/$#:;'
                    )
                    page_text = text
                
                if page_text and page_text.strip():
                    # Minimal cleaning - preserve financial data structure
                    lines = page_text.split('\n')
                    clean_lines = []
                    for line in lines:
                        line = line.strip()
                        if line and len(line) > 2:  # Keep any line with more than 2 characters
                            clean_lines.append(line)
                    
                    cleaned_page_text = '\n'.join(clean_lines)
                    extracted_text.append(f"--- Page {i+1} ---\n{cleaned_page_text}\n")
                    logger.info(f"Final extracted text: {len(cleaned_page_text)} characters from page {i+1}")
                else:
                    extracted_text.append(f"--- Page {i+1} ---\n[No text detected]\n")
                
            except Exception as page_error:
                logger.error(f"Failed to process page {i+1}: {page_error}")
                extracted_text.append(f"--- Page {i+1} ---\n[Error: {str(page_error)}]\n")
        
        full_text = "\n".join(extracted_text)
        
        logger.info(f"OCR processing completed: {len(full_text)} characters extracted from {len(images)} pages")
        
        return full_text
    except Exception as e:
        logger.error(f"OCR processing failed: {e}")
        raise Exception(f"Failed to extract text from PDF: {str(e)}")

def extract_text_simple_fallback(pdf_path):
    """Simple fallback OCR method with minimal configuration."""
    try:
        # Convert only first page with lower DPI
        images = convert_from_path(pdf_path, dpi=150, first_page=1, last_page=1)
        
        if not images:
            return "No text could be extracted from the PDF."
        
        image = images[0]
        
        # Simple OCR without preprocessing
        text = pytesseract.image_to_string(image, timeout=15)
        
        # Clean the text
        cleaned_text = clean_extracted_text(text)
        
        if cleaned_text.strip():
            return f"--- Page 1 (Fallback Mode) ---\n{cleaned_text}\n\n[Note: Only first page processed due to processing limitations]"
        else:
            return f"--- Page 1 (Fallback Mode) ---\n[No readable text found on this page]\n\n[Note: Only first page processed due to processing limitations]"
        
    except Exception as e:
        logger.error(f"Simple fallback OCR failed: {e}")
        return f"Failed to extract text from PDF. Error: {str(e)}"

def preprocess_image_for_ocr(image, document_type=None, ocr_config=None):
    """Advanced OCR preprocessing with document-specific optimizations."""
    try:
        from PIL import ImageEnhance, ImageFilter, ImageOps
        import numpy as np
        
        # Get OCR configuration if provided
        config = ocr_config or {}
        
        # Convert to grayscale
        if image.mode != 'L':
            image = image.convert('L')
        
        # Document-specific preprocessing
        if document_type == DocumentType.DRIVERS_LICENSE or document_type == DocumentType.STATE_ID:
            # ID cards need higher contrast and noise reduction
            enhancer = ImageEnhance.Contrast(image)
            image = enhancer.enhance(1.6)
            
            # Strong noise reduction for ID cards
            image = image.filter(ImageFilter.MedianFilter(size=3))
            
            # Sharpen text on ID cards
            enhancer = ImageEnhance.Sharpness(image)
            image = enhancer.enhance(1.4)
            
        elif document_type == DocumentType.CHECK:
            # Checks need special handling for MICR line
            enhancer = ImageEnhance.Contrast(image)
            image = enhancer.enhance(1.8)
            
            # Remove noise but preserve fine lines
            image = image.filter(ImageFilter.UnsharpMask(radius=1, percent=200, threshold=3))
            
        elif document_type == DocumentType.BANK_STATEMENT:
            # Bank statements have tables and numbers
            enhancer = ImageEnhance.Contrast(image)
            image = enhancer.enhance(1.3)
            
            # Preserve table structures
            enhancer = ImageEnhance.Sharpness(image)
            image = enhancer.enhance(1.1)
            
        else:
            # Default processing for other documents
            enhancer = ImageEnhance.Contrast(image)
            image = enhancer.enhance(1.4)
            
            enhancer = ImageEnhance.Sharpness(image)
            image = enhancer.enhance(1.2)
            
            image = image.filter(ImageFilter.MedianFilter(size=3))
        
        # Apply additional config-based enhancements
        if config.get('contrast_boost'):
            enhancer = ImageEnhance.Contrast(image)
            image = enhancer.enhance(1.5)
            
        if config.get('noise_reduction'):
            image = image.filter(ImageFilter.GaussianBlur(radius=0.5))
        
        logger.debug(f"Advanced preprocessing completed for {document_type}")
        return image
        
    except Exception as e:
        logger.warning(f"Advanced preprocessing failed: {e}")
        # Fallback to basic processing
        try:
            from PIL import ImageEnhance
            if image.mode != 'L':
                image = image.convert('L')
            enhancer = ImageEnhance.Contrast(image)
            image = enhancer.enhance(1.2)
            return image
        except:
            return image

def detect_content_type(text):
    """Detect what type of content this text represents."""
    import re
    
    # Count different types of elements
    checkbox_count = len(re.findall(r'[☐☑✓✗\[\]○●]', text))
    table_indicators = len(re.findall(r'\$[\d,]+\.?\d*', text))  # Dollar amounts
    form_fields = len(re.findall(r'_{3,}', text))  # Blank lines for forms
    
    # Check for lending-specific patterns
    lending_checklist = re.search(r'(required|verified|signed|lender|mortgage|closing|disclosure)', text.lower())
    fee_schedule = re.search(r'(fee|amount|paid by|borrower|seller|poc)', text.lower())
    
    # Check for specific patterns
    if checkbox_count > 3 or lending_checklist:
        return 'checklist'
    elif table_indicators > 2 or fee_schedule:
        return 'table'
    elif form_fields > 2:
        return 'form'
    elif re.search(r'(chart|graph|figure|table)', text.lower()):
        return 'chart'
    else:
        return 'text'

def interpret_structured_content(text, content_type):
    """Interpret structured content and provide meaningful descriptions."""
    import re
    
    if content_type == 'checklist':
        # Extract checklist items and detect lending context
        items = []
        lines = text.split('\n')
        
        # Look for lending-specific context
        lending_context = None
        if re.search(r'mortgage|loan|closing|disclosure', text.lower()):
            if re.search(r'purchase', text.lower()):
                lending_context = "Purchase"
            elif re.search(r'refinance', text.lower()):
                lending_context = "Refinance"
            elif re.search(r'standalone', text.lower()):
                lending_context = "Standalone"
        
        for line in lines:
            line = line.strip()
            # Look for common checkbox patterns and lending items
            if any(char in line for char in ['☐', '☑', '✓', '✗', '[]', '○', '●']) or \
               re.search(r'(signed|required|verified|proof|lender)', line.lower()):
                # Clean up the line and extract the item
                cleaned_item = re.sub(r'[☐☑✓✗\[\]○●\s]+', '', line).strip()
                if cleaned_item and len(cleaned_item) > 3:
                    items.append(cleaned_item)
        
        if items:
            context_desc = f" for {lending_context}" if lending_context else ""
            return f"[LENDING CHECKLIST{context_desc}] Document requirements checklist with {len(items)} items:\n" + '\n'.join(f"• {item}" for item in items[:8]) + ('...' if len(items) > 8 else '')
    
    elif content_type == 'table':
        # Extract table information with lending context
        lines = text.split('\n')
        amounts = re.findall(r'\$[\d,]+\.?\d*', text)
        
        # Detect if it's a fee schedule or closing costs
        if re.search(r'(fee|cost|amount|paid by|borrower|seller|poc)', text.lower()):
            fee_types = []
            for line in lines:
                if '$' in line and any(word in line.lower() for word in ['fee', 'cost', 'amount', 'insurance', 'tax']):
                    # Extract fee type
                    fee_match = re.search(r'([A-Za-z\s/]+).*?\$', line)
                    if fee_match:
                        fee_types.append(fee_match.group(1).strip())
            
            total_match = re.search(r'subtotal|total.*?\$([0-9,]+\.?\d*)', text.lower())
            total_amount = total_match.group(1) if total_match else "unknown"
            
            if fee_types:
                return f"[CLOSING COSTS TABLE] Fee schedule with {len(amounts)} line items totaling ${total_amount}. Includes: {', '.join(fee_types[:3])}{'...' if len(fee_types) > 3 else ''}"
        
        if amounts:
            return f"[FINANCIAL TABLE] Contains {len(amounts)} monetary values: {', '.join(amounts[:3])}{'...' if len(amounts) > 3 else ''}"
    
    elif content_type == 'form':
        # Extract form fields
        lines = text.split('\n')
        fields = []
        for line in lines:
            if ':' in line and '_' in line:
                field_name = line.split(':')[0].strip()
                if field_name and len(field_name) > 2:
                    fields.append(field_name)
        
        if fields:
            return f"[FORM] Document form with fields: {', '.join(fields[:3])}{'...' if len(fields) > 3 else ''}"
    
    return text  # Return original text if no special handling needed

def clean_extracted_text(text):
    """Clean and filter extracted text to remove noise."""
    import re
    
    if not text or not text.strip():
        return text
    
    # First detect what type of content this is
    content_type = detect_content_type(text)
    
    # Skip interpretation for financial documents - we need raw data for analysis
    if content_type != 'text':
        # For financial documents, preserve raw transaction data
        if re.search(r'\$\d+[\.,]\d{2}|\d{2}[\/\-]\d{2}[\/\-]\d{2,4}|deposit|withdrawal|payment|balance', text.lower()):
            logger.info("Detected financial content - preserving raw data for analysis")
            # Don't interpret, just clean minimally
            pass
        else:
            interpreted = interpret_structured_content(text, content_type)
            if interpreted != text:
                return interpreted
    
    lines = text.split('\n')
    cleaned_lines = []
    
    for line in lines:
        line = line.strip()
        
        # Skip empty lines
        if not line:
            continue
            
        # Skip lines that are mostly symbols/noise (less than 30% alphabetic)
        if len(line) > 3:
            alpha_count = sum(1 for c in line if c.isalpha())
            if alpha_count / len(line) < 0.3:
                continue
        
        # Skip lines that are mostly single characters separated by spaces
        if len(line.split()) > 5 and all(len(word) <= 2 for word in line.split()):
            continue
            
        # Skip lines that look like barcodes or QR codes (mostly numbers and special chars)
        if re.match(r'^[0-9\s\-\|\=\+\*\#\@\$\%\^\&\(\)\[\]\{\}]+$', line):
            continue
            
        # Skip lines with excessive special characters
        special_chars = sum(1 for c in line if not c.isalnum() and not c.isspace())
        if len(line) > 10 and special_chars / len(line) > 0.6:
            continue
            
        cleaned_lines.append(line)
    
    return '\n'.join(cleaned_lines)

def extract_text_from_image(image_path):
    """Extract text from a single image file."""
    try:
        with Image.open(image_path) as image:
            # Preprocess image
            processed_image = preprocess_image_for_ocr(image)
            
            # Extract text
            text = pytesseract.image_to_string(processed_image, lang='eng')
            
            return text
    except Exception as e:
        logger.error(f"Failed to extract text from image: {e}")
        raise Exception(f"Failed to extract text from image: {str(e)}")

def get_ocr_confidence(image_path):
    """Get OCR confidence scores for the extracted text."""
    try:
        with Image.open(image_path) as image:
            processed_image = preprocess_image_for_ocr(image)
            
            # Get detailed OCR data including confidence
            data = pytesseract.image_to_data(processed_image, output_type=pytesseract.Output.DICT)
            
            # Calculate average confidence
            confidences = [int(conf) for conf in data['conf'] if int(conf) > 0]
            avg_confidence = sum(confidences) / len(confidences) if confidences else 0
            
            return {
                'average_confidence': avg_confidence,
                'word_count': len([word for word in data['text'] if word.strip()]),
                'low_confidence_words': len([conf for conf in confidences if conf < 60])
            }
    except Exception as e:
        logger.error(f"Failed to get OCR confidence: {e}")
        return {
            'average_confidence': 0,
            'word_count': 0,
            'low_confidence_words': 0
        }
