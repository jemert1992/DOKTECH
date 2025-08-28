import os
import logging
from PIL import Image
import pytesseract
from pdf2image import convert_from_path
import tempfile
import subprocess
import io
from google_vision_service import vision_service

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

def extract_text_from_pdf(pdf_path, use_google_vision=True):
    """Extract text from PDF using enhanced OCR with Google Vision API."""
    try:
        logger.info(f"Starting enhanced OCR processing for: {pdf_path}")
        
        # Convert PDF to images with optimized settings
        images = convert_from_path(pdf_path, dpi=200)  # Higher DPI for better Vision API results
        logger.info(f"Converted PDF to {len(images)} images")
        
        extracted_text = []
        document_analysis = {
            'total_confidence': 0,
            'document_type': 'unknown',
            'language': 'en',
            'structure': {},
            'quality_score': 0
        }
        
        for i, image in enumerate(images):
            logger.info(f"Processing page {i+1}/{len(images)}")
            
            try:
                # Preprocess image for better OCR
                processed_image = preprocess_image_for_ocr(image)
                
                page_text = ""
                page_confidence = 0
                
                # Try Google Vision API first if available
                if use_google_vision:
                    try:
                        # Convert PIL image to bytes for Google Vision
                        img_byte_arr = io.BytesIO()
                        processed_image.save(img_byte_arr, format='PNG')
                        img_bytes = img_byte_arr.getvalue()
                        
                        # Analyze with Google Vision
                        vision_result = vision_service.analyze_document_advanced(img_bytes)
                        
                        if vision_result and vision_result.get('text'):
                            page_text = vision_result['text']
                            page_confidence = vision_result.get('confidence', 0)
                            
                            # Update document analysis with Vision API results
                            if i == 0:  # Use first page for document classification
                                document_analysis['document_type'] = vision_result.get('document_type', 'unknown')
                                document_analysis['language'] = vision_result.get('language', 'en')
                                document_analysis['quality_score'] = vision_result.get('quality_score', 0)
                            
                            logger.info(f"Google Vision API extracted {len(page_text)} characters from page {i+1} with {page_confidence:.2f} confidence")
                        else:
                            raise Exception("Google Vision API returned empty result")
                            
                    except Exception as vision_error:
                        logger.warning(f"Google Vision API failed for page {i+1}: {vision_error}")
                        logger.info("Falling back to Tesseract OCR")
                        use_google_vision = False  # Disable for remaining pages if it fails
                
                # Fallback to Tesseract OCR if Google Vision fails or is disabled
                if not page_text:
                    # Use pytesseract with timeout and simplified config
                    timeout_per_page = 15 if len(images) > 30 else 20 if len(images) > 20 else 30
                    text = pytesseract.image_to_string(
                        processed_image, 
                        lang='eng',
                        timeout=timeout_per_page,
                        config='--psm 3 --oem 3'  # Page segmentation mode 3, OCR engine mode 3
                    )
                    
                    # Clean the extracted text
                    page_text = clean_extracted_text(text)
                    page_confidence = 0.5  # Default confidence for Tesseract
                    
                    logger.info(f"Tesseract OCR extracted {len(page_text)} characters from page {i+1}")
                
                if page_text.strip():
                    extracted_text.append(f"--- Page {i+1} ---\n{page_text}\n")
                    document_analysis['total_confidence'] += page_confidence
                else:
                    extracted_text.append(f"--- Page {i+1} ---\n[No readable text found on this page]\n")
                
            except Exception as page_error:
                logger.warning(f"Failed to process page {i+1}: {page_error}")
                extracted_text.append(f"--- Page {i+1} ---\n[Error processing page: {str(page_error)}]\n")
                
            # Log progress every 10 pages for large documents
            if len(images) > 20 and (i + 1) % 10 == 0:
                logger.info(f"Progress: {i+1}/{len(images)} pages processed ({((i+1)/len(images)*100):.1f}%)")
        
        full_text = "\n".join(extracted_text)
        
        # Calculate average confidence
        if len(images) > 0:
            document_analysis['total_confidence'] = document_analysis['total_confidence'] / len(images)
        
        logger.info(f"Enhanced OCR completed. Extracted {len(full_text)} characters with {document_analysis['total_confidence']:.2f} average confidence")
        logger.info(f"Document classified as: {document_analysis['document_type']}")
        
        return full_text, document_analysis
    except Exception as e:
        logger.error(f"OCR processing failed: {e}")
        # Try a simple fallback approach
        try:
            logger.info("Attempting fallback OCR method...")
            return extract_text_simple_fallback(pdf_path)
        except Exception as fallback_error:
            logger.error(f"Fallback OCR also failed: {fallback_error}")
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

def preprocess_image_for_ocr(image):
    """Enhanced preprocessing for driver's licenses and ID documents."""
    try:
        from PIL import ImageEnhance, ImageFilter, ImageOps
        import numpy as np
        from scipy import ndimage
        
        # Convert to grayscale first
        if image.mode != 'L':
            image = image.convert('L')
        
        # Convert PIL image to numpy array for advanced processing
        img_array = np.array(image)
        
        # Auto-rotate/deskew for crooked documents (common with phone photos of IDs)
        try:
            # Simple deskewing based on text line detection
            angles = np.arange(-15, 16, 0.5)
            scores = []
            
            for angle in angles:
                rotated = ndimage.rotate(img_array, angle, reshape=False, cval=255)
                
                # Calculate variance of row sums (higher variance = better alignment)
                row_sums = np.sum(rotated < 128, axis=1)  # Count dark pixels per row
                scores.append(np.var(row_sums))
            
            # Find angle with maximum variance (best text alignment)
            best_angle = angles[np.argmax(scores)]
            
            if abs(best_angle) > 1:  # Only rotate if angle is significant
                img_array = ndimage.rotate(img_array, best_angle, reshape=False, cval=255)
                logger.info(f"Auto-corrected document rotation by {best_angle:.1f} degrees")
        except Exception as deskew_error:
            logger.debug(f"Deskewing failed, continuing: {deskew_error}")
        
        # Convert back to PIL Image
        image = Image.fromarray(img_array)
        
        # Enhance for ID documents specifically
        # 1. Stronger contrast enhancement for security features
        enhancer = ImageEnhance.Contrast(image)
        image = enhancer.enhance(1.8)  # Higher contrast for IDs
        
        # 2. Brightness adjustment to handle poor lighting
        enhancer = ImageEnhance.Brightness(image)
        image = enhancer.enhance(1.2)
        
        # 3. Morphological operations to clean up text
        # Convert to binary for morphological operations
        threshold_value = 128
        binary_array = (np.array(image) > threshold_value).astype(np.uint8) * 255
        
        # Apply morphological closing to connect broken characters
        from scipy.ndimage import binary_closing, binary_opening
        structure = np.ones((2, 2))
        processed_array = binary_closing(binary_array, structure=structure)
        processed_array = binary_opening(processed_array, structure=structure)
        
        image = Image.fromarray((processed_array * 255).astype(np.uint8))
        
        # 4. Final sharpening for text clarity
        enhancer = ImageEnhance.Sharpness(image)
        image = enhancer.enhance(1.5)
        
        # 5. Noise reduction with edge preservation
        image = image.filter(ImageFilter.MedianFilter(size=3))
        
        logger.debug("Enhanced preprocessing completed for ID document")
        return image
        
    except Exception as e:
        logger.warning(f"Enhanced preprocessing failed, using basic: {e}")
        # Fallback to basic preprocessing
        try:
            if image.mode != 'L':
                image = image.convert('L')
            
            enhancer = ImageEnhance.Contrast(image)
            image = enhancer.enhance(1.5)
            
            enhancer = ImageEnhance.Sharpness(image)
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
    
    # If it's structured content, interpret it
    if content_type != 'text':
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
