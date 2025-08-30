import os
import logging
import time
from PIL import Image, ImageFile
import pytesseract

# Allow processing of large images safely  
ImageFile.LOAD_TRUNCATED_IMAGES = True
Image.MAX_IMAGE_PIXELS = 300000000  # Increase limit for large bank statements
from pdf2image import convert_from_path
import tempfile
import subprocess
import io
from google_vision_service import vision_service
from document_intelligence_service import document_intelligence, DocumentType
from gemini_service import gemini_processor

# Import all Google Cloud services for enterprise-grade processing
from document_ai_service import document_ai_service
from cloud_vision_service import cloud_vision_service
from cloud_storage_service import cloud_storage_service
from bigquery_service import bigquery_service
from pubsub_service import pubsub_service
from cloud_monitoring_service import cloud_monitoring_service
from cloud_translation_service import cloud_translation_service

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

def extract_text_from_pdf(pdf_path, user_id=None, document_id=None):
    """Lightning-fast OCR processing optimized like Gemini mobile app - prioritizing speed and accuracy."""
    processing_start = time.time()
    
    try:
        logger.info(f"⚡ Starting lightning-fast OCR processing for: {pdf_path}")
        
        # Publish document upload event for asynchronous processing (non-blocking)
        if user_id and document_id:
            try:
                pubsub_service.publish_document_upload(
                    document_id=document_id,
                    user_id=user_id,
                    file_path=pdf_path,
                    metadata={"processing_method": "lightning_fast_pipeline"}
                )
            except:
                pass  # Don't let analytics slow us down
        
        # Step 1: Gemini AI processing (ultra-fast like mobile app!)
        logger.info("⚡ Trying Gemini lightning-fast processing...")
        gemini_result = gemini_processor.extract_financial_data_from_pdf(pdf_path)
        
        if gemini_result["success"] and gemini_result["character_count"] > 50:
            processing_time = time.time() - processing_start
            logger.info(f"✅ Gemini processing successful: {gemini_result['character_count']} characters in {processing_time:.2f}s")
            
            # Store analytics (non-blocking)
            if user_id and document_id:
                try:
                    _store_processing_analytics(user_id, document_id, gemini_result, processing_time, "gemini")
                except:
                    pass  # Don't let analytics slow us down
            
            return gemini_result["extracted_text"]
        
        # Step 2: Cloud Vision API (fast fallback)
        logger.info("🔍 Trying Cloud Vision fast processing...")
        
        # Convert PDF to image for Cloud Vision processing
        images = convert_from_path(pdf_path, dpi=300, fmt='jpeg')
        if images:
            # Process first page with Cloud Vision
            temp_image_path = tempfile.mktemp(suffix='.jpg')
            images[0].save(temp_image_path, 'JPEG', quality=95)
            
            vision_result = cloud_vision_service.extract_text_advanced(temp_image_path)
            
            if vision_result["success"] and vision_result["character_count"] > 100:
                processing_time = time.time() - processing_start
                logger.info(f"✅ Cloud Vision processing successful: {vision_result['character_count']} characters extracted")
                
                # Store analytics
                if user_id and document_id:
                    _store_processing_analytics(user_id, document_id, vision_result, processing_time, "cloud_vision")
                
                # Clean up temp file
                try:
                    os.unlink(temp_image_path)
                except:
                    pass
                
                return vision_result["extracted_text"]
            
            # Clean up temp file
            try:
                os.unlink(temp_image_path)
            except:
                pass
        
        # Step 3: Tesseract fallback (maximum compatibility)
        logger.info("🔧 Trying Tesseract fallback processing...")
        tesseract_text = _extract_with_tesseract_fast(pdf_path)
        
        if tesseract_text and len(tesseract_text.strip()) > 50:
            processing_time = time.time() - processing_start
            logger.info(f"✅ Tesseract processing successful: {len(tesseract_text)} characters in {processing_time:.2f}s")
            
            # Store analytics (non-blocking)
            if user_id and document_id:
                _store_processing_analytics(user_id, document_id, gemini_result, processing_time, "gemini")
            
            return gemini_result["extracted_text"]
        
        # Step 4: Fallback to Tesseract OCR
        logger.info("🔄 Falling back to Tesseract OCR processing")
        
        # Convert PDF with optimal settings for bank statements
        images = convert_from_path(pdf_path, dpi=200, fmt='jpeg')
        logger.info(f"Converted PDF to {len(images)} images")
        
        extracted_text = []
        
        for i, image in enumerate(images):
            logger.info(f"Processing page {i+1}/{len(images)}")
            
            try:
                # Simple, reliable image processing
                processed_image = image.convert('RGB')
                
                # Use proven OCR settings that actually work
                page_text = pytesseract.image_to_string(
                    processed_image, 
                    lang='eng',
                    timeout=25
                )
                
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
        
        # Store Tesseract analytics
        processing_time = time.time() - processing_start
        logger.info(f"Tesseract processing completed: {len(full_text)} characters extracted from {len(images)} pages")
        
        if user_id and document_id:
            tesseract_result = {
                "character_count": len(full_text),
                "confidence_score": 0.7,  # Default for Tesseract
                "processing_time": processing_time,
                "pages_processed": len(images)
            }
            _store_processing_analytics(user_id, document_id, tesseract_result, processing_time, "tesseract")
        
        return full_text
    except Exception as e:
        logger.error(f"OCR processing failed: {e}")
        
        # Log error for monitoring
        if user_id and document_id:
            cloud_monitoring_service.log_security_event(
                "ocr_processing_error",
                user_id,
                {"error": str(e), "file_path": pdf_path}
            )
        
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

def _store_processing_analytics(user_id: str, document_id: str, processing_result: dict, processing_time: float, method: str):
    """Store comprehensive processing analytics in BigQuery and monitoring systems"""
    try:
        # Prepare analytics data
        analytics_data = {
            "character_count": processing_result.get("character_count", 0),
            "confidence_score": processing_result.get("confidence_score", 0.0),
            "processing_time": processing_time,
            "ocr_method": method,
            "page_count": processing_result.get("pages_processed", 1),
            "file_size": processing_result.get("file_size", 0),
            "document_type": "financial_document",
            "entities": processing_result.get("entities", []),
            "financial_metrics": processing_result.get("financial_metrics", {}),
            "risk_scores": processing_result.get("risk_scores", {})
        }
        
        # Store in BigQuery for advanced analytics
        bigquery_result = bigquery_service.store_document_analytics(
            document_id=document_id,
            user_id=user_id,
            analytics_data=analytics_data
        )
        
        # Log processing event in Cloud Monitoring
        cloud_monitoring_service.log_document_processing(
            document_id=document_id,
            user_id=user_id,
            processing_data=analytics_data,
            severity="INFO"
        )
        
        # Publish processing complete event
        pubsub_service.publish_analysis_complete(
            document_id=document_id,
            user_id=user_id,
            analysis_results=analytics_data
        )
        
        logger.info(f"✅ Analytics stored for document {document_id} using {method}")
        
    except Exception as e:
        logger.error(f"❌ Failed to store analytics: {e}")

def upload_to_cloud_storage(file_path: str, user_id: str, document_id: str, metadata: dict = None) -> dict:
    """Upload processed document to enterprise cloud storage"""
    try:
        result = cloud_storage_service.upload_document(
            local_file_path=file_path,
            document_id=document_id,
            user_id=user_id,
            metadata=metadata or {}
        )
        
        if result["success"]:
            logger.info(f"✅ Document uploaded to cloud storage: {result['storage_path']}")
        
        return result
        
    except Exception as e:
        logger.error(f"❌ Cloud storage upload failed: {e}")
        return {"success": False, "error": str(e)}

def detect_document_language(text: str) -> dict:
    """Detect document language for multi-language support"""
    try:
        result = cloud_translation_service.detect_document_language(text)
        
        if result["success"]:
            logger.info(f"✅ Document language detected: {result['language_name']} ({result['confidence']:.2f})")
        
        return result
        
    except Exception as e:
        logger.error(f"❌ Language detection failed: {e}")
        return {"success": False, "error": str(e), "language_code": "en"}

def translate_financial_document(text: str, target_language: str = "en") -> dict:
    """Translate financial documents while preserving financial data"""
    try:
        result = cloud_translation_service.translate_financial_document(
            text=text,
            target_language=target_language
        )
        
        if result["success"] and result.get("translation_needed", False):
            logger.info(f"✅ Document translated to {target_language}")
        
        return result
        
    except Exception as e:
        logger.error(f"❌ Document translation failed: {e}")
        return {"success": False, "error": str(e), "translated_text": text}

def _extract_with_tesseract_fast(pdf_path):
    """Fast Tesseract processing optimized for speed"""
    try:
        # Convert with minimal settings for speed
        images = convert_from_path(pdf_path, dpi=200, first_page=1, last_page=5)  # Limit pages for speed
        
        extracted_text = []
        for i, image in enumerate(images[:3]):  # Process max 3 pages for speed
            try:
                # Fast OCR with basic config
                page_text = pytesseract.image_to_string(image, lang='eng', config='--psm 1')
                if page_text.strip():
                    extracted_text.append(f"--- Page {i+1} ---\n{page_text}")
            except Exception as page_error:
                logger.warning(f"Page {i+1} OCR failed: {page_error}")
                continue
        
        return "\n".join(extracted_text)
    except Exception as e:
        logger.error(f"Fast Tesseract processing failed: {e}")
        return ""
