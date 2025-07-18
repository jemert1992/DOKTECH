import os
import logging
from PIL import Image
import pytesseract
from pdf2image import convert_from_path
import tempfile
import subprocess

logger = logging.getLogger(__name__)

# Set tesseract path explicitly
try:
    # Find tesseract executable
    tesseract_path = subprocess.check_output(['which', 'tesseract']).decode().strip()
    pytesseract.pytesseract.tesseract_cmd = tesseract_path
    logger.info(f"Tesseract found at: {tesseract_path}")
except Exception as e:
    logger.warning(f"Could not find tesseract path: {e}")
    # Try common paths
    for path in ['/usr/bin/tesseract', '/usr/local/bin/tesseract', '/opt/homebrew/bin/tesseract']:
        if os.path.exists(path):
            pytesseract.pytesseract.tesseract_cmd = path
            logger.info(f"Using tesseract at: {path}")
            break

def extract_text_from_pdf(pdf_path):
    """Extract text from PDF using OCR."""
    try:
        logger.info(f"Starting OCR processing for: {pdf_path}")
        
        # Convert PDF to images with lower DPI to reduce processing time
        images = convert_from_path(pdf_path, dpi=200, first_page=1, last_page=10)  # Limit to first 10 pages
        logger.info(f"Converted PDF to {len(images)} images")
        
        extracted_text = []
        
        for i, image in enumerate(images):
            logger.info(f"Processing page {i+1}/{len(images)}")
            
            try:
                # Preprocess image for better OCR
                processed_image = preprocess_image_for_ocr(image)
                
                # Use pytesseract with timeout and optimized config for document text
                text = pytesseract.image_to_string(
                    processed_image, 
                    lang='eng',
                    timeout=30,  # 30 second timeout per page
                    config='--psm 3 --oem 3 -c tessedit_char_whitelist=0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz.,!?;:()[]{}"-\' \n\t'
                )
                
                # Clean the extracted text
                cleaned_text = clean_extracted_text(text)
                
                if cleaned_text.strip():
                    extracted_text.append(f"--- Page {i+1} ---\n{cleaned_text}\n")
                else:
                    extracted_text.append(f"--- Page {i+1} ---\n[No readable text found on this page]\n")
                
            except Exception as page_error:
                logger.warning(f"Failed to process page {i+1}: {page_error}")
                extracted_text.append(f"--- Page {i+1} ---\n[Error processing page: {str(page_error)}]\n")
        
        full_text = "\n".join(extracted_text)
        logger.info(f"OCR completed. Extracted {len(full_text)} characters")
        
        return full_text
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
    """Preprocess image to improve OCR accuracy."""
    try:
        # Convert to grayscale
        if image.mode != 'L':
            image = image.convert('L')
        
        # Enhance contrast and sharpness if needed
        from PIL import ImageEnhance, ImageFilter
        import numpy as np
        
        # Apply slight gaussian blur to reduce noise
        image = image.filter(ImageFilter.GaussianBlur(radius=0.5))
        
        # Enhance contrast
        enhancer = ImageEnhance.Contrast(image)
        image = enhancer.enhance(1.3)
        
        # Enhance sharpness
        enhancer = ImageEnhance.Sharpness(image)
        image = enhancer.enhance(1.1)
        
        return image
    except Exception as e:
        logger.warning(f"Image preprocessing failed: {e}")
        return image

def clean_extracted_text(text):
    """Clean and filter extracted text to remove noise."""
    import re
    
    if not text or not text.strip():
        return text
    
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
