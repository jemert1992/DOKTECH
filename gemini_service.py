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
            You are a financial document analysis expert. Extract ALL financial information from this document with extreme precision.

            CRITICAL REQUIREMENTS:
            1. Extract EVERY transaction, deposit, withdrawal, and balance
            2. Preserve exact amounts, dates, and descriptions
            3. Identify document type (bank statement, financial report, etc.)
            4. Extract account information and business details
            5. Return readable text that captures ALL financial data

            For bank statements specifically:
            - Extract opening/closing balances
            - List ALL transactions with dates, amounts, descriptions
            - Identify recurring deposits (potential revenue)
            - Note any fees, transfers, or non-revenue items
            - Extract account holder information

            Return the complete extracted text that a human would read, preserving all financial details.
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
                    temperature=0.1,  # Low temperature for precision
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
        """
        try:
            from pdf2image import convert_from_path
            import tempfile
            
            # Convert PDF to images
            images = convert_from_path(pdf_path, dpi=300, first_page=1, last_page=5)
            
            all_extracted_text = []
            total_chars = 0
            
            for i, image in enumerate(images):
                # Save image temporarily
                with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as temp_file:
                    image.save(temp_file.name, 'JPEG', quality=95)
                    
                    # Process with Gemini
                    result = self.extract_financial_data_from_image(temp_file.name)
                    
                    if result["success"]:
                        page_text = f"=== PAGE {i+1} ===\n{result['extracted_text']}\n\n"
                        all_extracted_text.append(page_text)
                        total_chars += result["character_count"]
                    
                    # Cleanup
                    os.unlink(temp_file.name)
            
            combined_text = "".join(all_extracted_text)
            
            return {
                "success": True,
                "extracted_text": combined_text,
                "character_count": total_chars,
                "pages_processed": len(images),
                "processing_method": "gemini_pdf_vision"
            }
            
        except Exception as e:
            logger.error(f"Gemini PDF processing failed: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "extracted_text": "",
                "character_count": 0,
                "processing_method": "gemini_pdf_failed"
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