import os
import logging
import json
from typing import Dict, Any, Optional, List
from google import genai
from google.genai import types
import base64

logger = logging.getLogger(__name__)

class GeminiDocumentProcessor:
    """
    Ultra-fast document processing using Google's Gemini 2.5 Flash model
    Designed for instant financial document analysis and OCR
    """
    
    def __init__(self):
        self.client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
        self.model = "gemini-2.5-flash"  # Fastest model for document processing
        
    def extract_financial_data_from_image(self, image_path: str) -> Dict[str, Any]:
        """
        Lightning-fast extraction of financial data from document images
        Returns structured data optimized for financial analysis
        """
        try:
            with open(image_path, "rb") as f:
                image_bytes = f.read()
                
            prompt = """
            You are an OCR expert. Extract ALL text from this document exactly as it appears, preserving the original formatting, layout, and structure.

            CRITICAL REQUIREMENTS:
            1. Preserve the exact text layout and formatting
            2. Maintain original paragraph breaks and spacing  
            3. Keep the text in the same order as it appears in the document
            4. Do NOT reorganize, categorize, or structure the content
            5. Do NOT add headers, bullet points, or formatting that isn't in the original
            6. Extract text line by line as a human would read it
            7. Preserve any original formatting like indentation and spacing

            Return the complete text exactly as it appears in the document, maintaining the original document structure and flow.
            """
            
            response = self.client.models.generate_content(
                model=self.model,
                contents=[
                    types.Part.from_bytes(
                        data=image_bytes,
                        mime_type="image/jpeg"
                    ),
                    prompt
                ],
                config=types.GenerateContentConfig(
                    temperature=0.0,  # Zero temperature for exact reproduction
                    max_output_tokens=8000
                )
            )
            
            extracted_text = response.text if response.text else ""
            
            return {
                "success": True,
                "extracted_text": extracted_text,
                "character_count": len(extracted_text),
                "processing_method": "gemini_vision"
            }
            
        except Exception as e:
            logger.error(f"Gemini document processing failed: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "extracted_text": "",
                "character_count": 0,
                "processing_method": "gemini_vision_failed"
            }
    
    def extract_financial_data_from_pdf(self, pdf_path: str) -> Dict[str, Any]:
        """
        Process PDF documents by converting to images and using Gemini vision
        Smart batching for large documents to prevent memory issues
        """
        try:
            from pdf2image import convert_from_path
            import tempfile
            import gc
            
            # For large documents, use lower DPI and batch processing
            logger.info(f"Starting PDF processing for: {pdf_path}")
            
            # Convert PDF to images with memory-efficient settings
            try:
                # First, check document size
                import PyPDF2
                with open(pdf_path, 'rb') as f:
                    reader = PyPDF2.PdfReader(f)
                    total_pages = len(reader.pages)
                    logger.info(f"Document has {total_pages} pages")
                
                # Use lower DPI for large documents to save memory
                dpi = 200 if total_pages > 20 else 300
                logger.info(f"Using DPI: {dpi} for {total_pages} pages")
                
                # Process in batches to prevent memory issues
                batch_size = 5 if total_pages > 20 else total_pages
                all_extracted_text = []
                total_chars = 0
                
                for batch_start in range(0, total_pages, batch_size):
                    batch_end = min(batch_start + batch_size, total_pages)
                    logger.info(f"Processing batch: pages {batch_start + 1} to {batch_end}")
                    
                    # Convert batch of pages
                    images = convert_from_path(
                        pdf_path, 
                        dpi=dpi,
                        first_page=batch_start + 1,
                        last_page=batch_end
                    )
                    
                    # Process each page in the batch
                    for i, image in enumerate(images):
                        page_num = batch_start + i + 1
                        logger.info(f"Processing page {page_num}/{total_pages}")
                        
                        # Save image temporarily
                        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as temp_file:
                            image.save(temp_file.name, 'JPEG', quality=85)  # Lower quality for memory
                            
                            # Process with Gemini
                            result = self.extract_financial_data_from_image(temp_file.name)
                            
                            if result["success"]:
                                page_text = f"=== PAGE {page_num} ===\n{result['extracted_text']}\n\n"
                                all_extracted_text.append(page_text)
                                total_chars += result["character_count"]
                            else:
                                # Add placeholder for failed pages
                                page_text = f"=== PAGE {page_num} ===\n[Processing failed for this page]\n\n"
                                all_extracted_text.append(page_text)
                            
                            # Cleanup immediately
                            os.unlink(temp_file.name)
                    
                    # Force garbage collection after each batch
                    del images
                    gc.collect()
                    logger.info(f"Completed batch {batch_start + 1}-{batch_end}")
                
                combined_text = "".join(all_extracted_text)
                
                return {
                    "success": True,
                    "extracted_text": combined_text,
                    "character_count": total_chars,
                    "pages_processed": total_pages,
                    "processing_method": "gemini_pdf_batched"
                }
                
            except Exception as pdf_error:
                logger.error(f"PDF batch processing failed: {pdf_error}")
                # Fallback to simple processing for smaller docs
                return self._fallback_simple_processing(pdf_path)
            
        except Exception as e:
            logger.error(f"Gemini PDF processing failed: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "extracted_text": "",
                "character_count": 0,
                "processing_method": "gemini_pdf_failed"
            }
    
    def _fallback_simple_processing(self, pdf_path: str) -> Dict[str, Any]:
        """Fallback processing for when batch processing fails"""
        try:
            from pdf2image import convert_from_path
            import tempfile
            
            # Convert only first 10 pages as fallback
            images = convert_from_path(pdf_path, dpi=150, last_page=10)
            
            all_extracted_text = []
            total_chars = 0
            
            for i, image in enumerate(images):
                with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as temp_file:
                    image.save(temp_file.name, 'JPEG', quality=75)
                    
                    result = self.extract_financial_data_from_image(temp_file.name)
                    
                    if result["success"]:
                        page_text = f"=== PAGE {i+1} ===\n{result['extracted_text']}\n\n"
                        all_extracted_text.append(page_text)
                        total_chars += result["character_count"]
                    
                    os.unlink(temp_file.name)
            
            combined_text = "".join(all_extracted_text)
            combined_text += "\n\n[Note: Only first 10 pages processed due to memory constraints]"
            
            return {
                "success": True,
                "extracted_text": combined_text,
                "character_count": total_chars,
                "pages_processed": len(images),
                "processing_method": "gemini_pdf_fallback"
            }
            
        except Exception as e:
            logger.error(f"Fallback processing failed: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "extracted_text": "",
                "character_count": 0,
                "processing_method": "gemini_fallback_failed"
            }
    
    def analyze_financial_document_structure(self, text: str) -> Dict[str, Any]:
        """
        Use Gemini to analyze document structure and extract key financial insights
        """
        try:
            prompt = f"""
            Analyze this financial document and extract key insights:

            DOCUMENT TEXT:
            {text}

            Provide analysis in JSON format:
            {{
                "document_type": "bank_statement|financial_report|tax_document|other",
                "business_name": "extracted business name",
                "account_info": "account numbers and details",
                "date_range": "document date range",
                "total_deposits": "sum of all deposits",
                "total_withdrawals": "sum of all withdrawals",
                "key_transactions": ["list of significant transactions"],
                "revenue_indicators": ["transactions that appear to be business revenue"],
                "red_flags": ["any concerning financial patterns"]
            }}
            """
            
            response = self.client.models.generate_content(
                model=self.model,
                contents=[prompt],
                config=types.GenerateContentConfig(
                    temperature=0.1,
                    response_mime_type="application/json"
                )
            )
            
            if response.text:
                analysis = json.loads(response.text)
                return {
                    "success": True,
                    "analysis": analysis
                }
            
            return {"success": False, "error": "No analysis returned"}
            
        except Exception as e:
            logger.error(f"Gemini financial analysis failed: {str(e)}")
            return {"success": False, "error": str(e)}

# Global instance for use across the application
gemini_processor = GeminiDocumentProcessor()