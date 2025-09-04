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
    LIGHTNING-FAST document processing using Google's Gemini 2.5 Flash model
    Processes entire documents instantly like Gemini on phone - NO MORE SLOW PAGE-BY-PAGE!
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
        INSTANT PDF PROCESSING - Process entire documents at once like Gemini on phone!
        No more slow page-by-page processing that blocks the website!
        """
        try:
            from pdf2image import convert_from_path
            import tempfile
            import gc
            
            logger.info(f"🚀 Starting INSTANT PDF processing for: {pdf_path}")
            
            # Get document info
            import PyPDF2
            with open(pdf_path, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                total_pages = len(reader.pages)
                logger.info(f"📄 Document has {total_pages} pages - processing INSTANTLY!")
            
            # Convert ENTIRE document to images at once (like phone apps do!)
            # Use optimized settings for speed
            dpi = 150 if total_pages > 50 else 200
            logger.info(f"⚡ Converting ALL pages at {dpi} DPI for instant processing...")
            
            # Convert ALL pages at once - much faster than batch processing
            images = convert_from_path(
                pdf_path, 
                dpi=dpi,
                thread_count=4,  # Use multiple threads for speed
                grayscale=True   # Faster processing, still excellent OCR
            )
            
            logger.info(f"✅ Converted {len(images)} pages in seconds!")
            
            # Process in smart chunks for large documents
            if total_pages <= 20:
                # Small documents: Send everything to Gemini at once
                return self._process_all_pages_instantly(images, total_pages)
            else:
                # Large documents: Process in 3-4 smart chunks instead of 102 individual pages
                return self._process_large_document_fast(images, total_pages)
            
        except Exception as e:
            logger.error(f"❌ Instant PDF processing failed: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "extracted_text": "",
                "character_count": 0,
                "processing_method": "instant_processing_failed"
            }
    
    def _process_all_pages_instantly(self, images: List, total_pages: int) -> Dict[str, Any]:
        """Process small documents instantly by sending all pages to Gemini at once"""
        try:
            import tempfile
            
            logger.info(f"🚀 Processing ALL {total_pages} pages instantly!")
            
            # Combine all pages and send to Gemini in ONE request
            all_page_parts = []
            temp_files = []
            
            # Create all images
            for i, image in enumerate(images):
                temp_file = tempfile.NamedTemporaryFile(suffix='.jpg', delete=False)
                image.save(temp_file.name, 'JPEG', quality=85)
                temp_files.append(temp_file.name)
                
                # Add each page as a separate part
                with open(temp_file.name, "rb") as f:
                    image_bytes = f.read()
                    all_page_parts.append(
                        types.Part.from_bytes(
                            data=image_bytes,
                            mime_type="image/jpeg"
                        )
                    )
            
            # Single prompt for ALL pages
            prompt = f"""
            You are an OCR expert processing a {total_pages}-page document. Extract ALL text from ALL pages exactly as it appears.

            CRITICAL REQUIREMENTS:
            1. Process ALL {total_pages} pages in order
            2. For each page, start with "=== PAGE [number] ===" 
            3. Extract complete text preserving original formatting
            4. Maintain original paragraph breaks and spacing
            5. Do NOT reorganize or structure the content
            6. Keep text in reading order as it appears

            Extract complete text from all pages in this document.
            """
            
            # Send ALL pages to Gemini in ONE request - INSTANT!
            all_page_parts.append(prompt)
            
            response = self.client.models.generate_content(
                model=self.model,
                contents=all_page_parts,
                config=types.GenerateContentConfig(
                    temperature=0.0,
                    max_output_tokens=100000  # Large output for complete document
                )
            )
            
            # Cleanup temp files
            for temp_file in temp_files:
                os.unlink(temp_file)
            
            extracted_text = response.text if response.text else ""
            
            logger.info(f"✅ Processed {total_pages} pages INSTANTLY! Extracted {len(extracted_text)} characters")
            
            return {
                "success": True,
                "extracted_text": extracted_text,
                "character_count": len(extracted_text),
                "pages_processed": total_pages,
                "processing_method": "gemini_instant_all_pages"
            }
            
        except Exception as e:
            logger.error(f"❌ Instant processing failed: {str(e)}")
            return self._fallback_fast_chunks(images, total_pages)
    
    def _process_large_document_fast(self, images: List, total_pages: int) -> Dict[str, Any]:
        """Process large documents in 3-4 smart chunks instead of 100+ individual pages"""
        try:
            import tempfile
            
            # Process in 3-4 large chunks instead of tiny batches
            chunk_size = max(20, total_pages // 3)  # 3-4 chunks max
            logger.info(f"⚡ Processing {total_pages} pages in {chunk_size}-page chunks for speed!")
            
            all_extracted_text = []
            total_chars = 0
            
            for chunk_start in range(0, total_pages, chunk_size):
                chunk_end = min(chunk_start + chunk_size, total_pages)
                chunk_images = images[chunk_start:chunk_end]
                actual_chunk_size = len(chunk_images)
                
                logger.info(f"🔥 Processing pages {chunk_start + 1}-{chunk_end} ({actual_chunk_size} pages) in ONE request...")
                
                # Process entire chunk at once
                chunk_parts = []
                temp_files = []
                
                for i, image in enumerate(chunk_images):
                    temp_file = tempfile.NamedTemporaryFile(suffix='.jpg', delete=False)
                    image.save(temp_file.name, 'JPEG', quality=80)
                    temp_files.append(temp_file.name)
                    
                    with open(temp_file.name, "rb") as f:
                        image_bytes = f.read()
                        chunk_parts.append(
                            types.Part.from_bytes(
                                data=image_bytes,
                                mime_type="image/jpeg"
                            )
                        )
                
                # Process entire chunk in ONE Gemini request
                prompt = f"""
                Extract ALL text from these {actual_chunk_size} consecutive pages (pages {chunk_start + 1}-{chunk_end}).
                
                For each page, start with "=== PAGE [number] ===" then extract all text exactly as it appears.
                Preserve original formatting and maintain reading order.
                """
                
                chunk_parts.append(prompt)
                
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=chunk_parts,
                    config=types.GenerateContentConfig(
                        temperature=0.0,
                        max_output_tokens=50000
                    )
                )
                
                # Cleanup temp files immediately
                for temp_file in temp_files:
                    os.unlink(temp_file)
                
                if response.text:
                    chunk_text = response.text
                    all_extracted_text.append(chunk_text)
                    total_chars += len(chunk_text)
                    logger.info(f"✅ Processed pages {chunk_start + 1}-{chunk_end} INSTANTLY!")
                else:
                    logger.warning(f"⚠️ No text returned for pages {chunk_start + 1}-{chunk_end}")
            
            combined_text = "\n\n".join(all_extracted_text)
            
            logger.info(f"🎉 COMPLETED! Processed {total_pages} pages in large chunks! {len(combined_text)} characters extracted")
            
            return {
                "success": True,
                "extracted_text": combined_text,
                "character_count": len(combined_text),
                "pages_processed": total_pages,
                "processing_method": "gemini_fast_chunks"
            }
            
        except Exception as e:
            logger.error(f"❌ Fast chunk processing failed: {str(e)}")
            return self._fallback_fast_chunks(images, total_pages)
    
    def _fallback_fast_chunks(self, images: List, total_pages: int) -> Dict[str, Any]:
        """Fallback: Process first 25 pages quickly if other methods fail"""
        try:
            import tempfile
            
            logger.info("🔄 Using fallback: processing first 25 pages quickly")
            
            # Process first 25 pages only
            limited_images = images[:25]
            all_extracted_text = []
            total_chars = 0
            
            # Process in 5-page chunks for fallback
            for i in range(0, len(limited_images), 5):
                chunk = limited_images[i:i+5]
                logger.info(f"Processing fallback pages {i+1}-{min(i+5, len(limited_images))}")
                
                chunk_parts = []
                temp_files = []
                
                for j, image in enumerate(chunk):
                    temp_file = tempfile.NamedTemporaryFile(suffix='.jpg', delete=False)
                    image.save(temp_file.name, 'JPEG', quality=75)
                    temp_files.append(temp_file.name)
                    
                    with open(temp_file.name, "rb") as f:
                        image_bytes = f.read()
                        chunk_parts.append(
                            types.Part.from_bytes(
                                data=image_bytes,
                                mime_type="image/jpeg"
                            )
                        )
                
                prompt = f"Extract all text from these {len(chunk)} pages, starting each page with '=== PAGE {i+1} ===':"
                chunk_parts.append(prompt)
                
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=chunk_parts,
                    config=types.GenerateContentConfig(
                        temperature=0.0,
                        max_output_tokens=20000
                    )
                )
                
                # Cleanup
                for temp_file in temp_files:
                    os.unlink(temp_file)
                
                if response.text:
                    all_extracted_text.append(response.text)
                    total_chars += len(response.text)
            
            combined_text = "\n\n".join(all_extracted_text)
            if total_pages > 25:
                combined_text += f"\n\n[Note: Only first 25 pages of {total_pages} processed in fallback mode]"
            
            return {
                "success": True,
                "extracted_text": combined_text,
                "character_count": len(combined_text),
                "pages_processed": min(25, total_pages),
                "processing_method": "gemini_fallback_25_pages"
            }
            
        except Exception as e:
            logger.error(f"❌ Even fallback failed: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "extracted_text": "",
                "character_count": 0,
                "processing_method": "all_processing_failed"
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