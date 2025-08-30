import os
import logging
from typing import Dict, List, Any, Optional
from google.cloud import vision
from google.api_core.client_options import ClientOptions
import base64

logger = logging.getLogger(__name__)

class CloudVisionService:
    """
    Enhanced Cloud Vision API integration for advanced OCR and document analysis
    Provides handwriting detection, table extraction, and multi-language support
    """
    
    def __init__(self):
        self.api_key = os.environ.get("GOOGLE_CLOUD_API_KEY")
        
        # Configure client with API key authentication
        client_options = ClientOptions(api_key=self.api_key)
        
        try:
            self.client = vision.ImageAnnotatorClient(client_options=client_options)
            logger.info("✅ Cloud Vision client initialized successfully")
        except Exception as e:
            logger.error(f"❌ Failed to initialize Cloud Vision client: {e}")
            self.client = None
    
    def extract_text_advanced(self, image_path: str) -> Dict[str, Any]:
        """
        Advanced text extraction with detailed analysis
        Better than basic OCR for financial documents
        """
        try:
            if not self.client:
                return self._fallback_response("Cloud Vision client not available")
            
            with open(image_path, "rb") as f:
                content = f.read()
            
            image = vision.Image(content=content)
            
            # Document text detection (better for documents than basic text detection)
            response = self.client.document_text_detection(image=image)
            
            if response.error.message:
                raise Exception(f"Vision API error: {response.error.message}")
            
            # Extract comprehensive text information
            extracted_data = self._process_document_text_response(response)
            
            logger.info(f"✅ Cloud Vision advanced text extraction successful: {extracted_data['character_count']} characters")
            
            return {
                "success": True,
                "extracted_text": extracted_data["full_text"],
                "character_count": extracted_data["character_count"],
                "blocks": extracted_data["blocks"],
                "paragraphs": extracted_data["paragraphs"],
                "words": extracted_data["words"],
                "confidence_score": extracted_data["avg_confidence"],
                "processing_method": "cloud_vision_document_text"
            }
            
        except Exception as e:
            logger.error(f"❌ Cloud Vision text extraction failed: {e}")
            return self._fallback_response(f"Vision API failed: {e}")
    
    def detect_handwriting(self, image_path: str) -> Dict[str, Any]:
        """
        Specialized handwriting detection for financial documents
        Handles handwritten notes, signatures, and filled forms
        """
        try:
            if not self.client:
                return self._fallback_response("Cloud Vision client not available")
            
            with open(image_path, "rb") as f:
                content = f.read()
            
            image = vision.Image(content=content)
            
            # Handwriting detection
            response = self.client.document_text_detection(image=image)
            
            if response.error.message:
                raise Exception(f"Vision API error: {response.error.message}")
            
            # Analyze for handwriting vs printed text
            handwriting_analysis = self._analyze_handwriting(response)
            
            logger.info(f"✅ Handwriting detection completed: {handwriting_analysis['handwritten_percentage']:.1f}% handwritten")
            
            return {
                "success": True,
                "handwritten_text": handwriting_analysis["handwritten_text"],
                "printed_text": handwriting_analysis["printed_text"],
                "handwritten_percentage": handwriting_analysis["handwritten_percentage"],
                "total_text": handwriting_analysis["total_text"],
                "processing_method": "cloud_vision_handwriting"
            }
            
        except Exception as e:
            logger.error(f"❌ Handwriting detection failed: {e}")
            return self._fallback_response(f"Handwriting detection failed: {e}")
    
    def extract_tables(self, image_path: str) -> Dict[str, Any]:
        """
        Extract table structures from financial documents
        Preserves table layout and relationships
        """
        try:
            if not self.client:
                return self._fallback_response("Cloud Vision client not available")
            
            with open(image_path, "rb") as f:
                content = f.read()
            
            image = vision.Image(content=content)
            
            # Document text detection for table structure
            response = self.client.document_text_detection(image=image)
            
            if response.error.message:
                raise Exception(f"Vision API error: {response.error.message}")
            
            # Extract table structures
            tables = self._extract_table_structures(response)
            
            logger.info(f"✅ Table extraction completed: {len(tables)} tables found")
            
            return {
                "success": True,
                "tables": tables,
                "table_count": len(tables),
                "processing_method": "cloud_vision_table_extraction"
            }
            
        except Exception as e:
            logger.error(f"❌ Table extraction failed: {e}")
            return self._fallback_response(f"Table extraction failed: {e}")
    
    def detect_document_features(self, image_path: str) -> Dict[str, Any]:
        """
        Comprehensive document analysis including logos, signatures, and layout
        Useful for document verification and fraud detection
        """
        try:
            if not self.client:
                return self._fallback_response("Cloud Vision client not available")
            
            with open(image_path, "rb") as f:
                content = f.read()
            
            image = vision.Image(content=content)
            
            # Multiple feature detection
            features = [
                vision.Feature(type_=vision.Feature.Type.LOGO_DETECTION),
                vision.Feature(type_=vision.Feature.Type.TEXT_DETECTION),
                vision.Feature(type_=vision.Feature.Type.OBJECT_LOCALIZATION),
                vision.Feature(type_=vision.Feature.Type.SAFE_SEARCH_DETECTION)
            ]
            
            request = vision.AnnotateImageRequest(image=image, features=features)
            response = self.client.annotate_image(request=request)
            
            if response.error.message:
                raise Exception(f"Vision API error: {response.error.message}")
            
            # Process all detected features
            features_data = {
                "logos": self._process_logo_detection(response.logo_annotations),
                "objects": self._process_object_detection(response.localized_object_annotations),
                "text_regions": self._process_text_detection(response.text_annotations),
                "safe_search": self._process_safe_search(response.safe_search_annotation)
            }
            
            logger.info(f"✅ Document feature detection completed")
            
            return {
                "success": True,
                "features": features_data,
                "processing_method": "cloud_vision_feature_detection"
            }
            
        except Exception as e:
            logger.error(f"❌ Document feature detection failed: {e}")
            return self._fallback_response(f"Feature detection failed: {e}")
    
    def _process_document_text_response(self, response) -> Dict[str, Any]:
        """Process comprehensive document text detection response"""
        full_text = response.full_text_annotation.text if response.full_text_annotation else ""
        
        blocks = []
        paragraphs = []
        words = []
        total_confidence = 0
        confidence_count = 0
        
        if response.full_text_annotation:
            for page in response.full_text_annotation.pages:
                for block in page.blocks:
                    block_text = ""
                    block_confidence = block.confidence if hasattr(block, 'confidence') else 0
                    
                    for paragraph in block.paragraphs:
                        paragraph_text = ""
                        paragraph_words = []
                        
                        for word in paragraph.words:
                            word_text = "".join([symbol.text for symbol in word.symbols])
                            word_confidence = word.confidence if hasattr(word, 'confidence') else 0
                            
                            words.append({
                                "text": word_text,
                                "confidence": word_confidence,
                                "bounding_box": self._get_bounding_box(word.bounding_box)
                            })
                            
                            paragraph_words.append(word_text)
                            paragraph_text += word_text + " "
                            
                            if word_confidence > 0:
                                total_confidence += word_confidence
                                confidence_count += 1
                        
                        paragraphs.append({
                            "text": paragraph_text.strip(),
                            "words": paragraph_words,
                            "bounding_box": self._get_bounding_box(paragraph.bounding_box)
                        })
                        
                        block_text += paragraph_text
                    
                    blocks.append({
                        "text": block_text.strip(),
                        "confidence": block_confidence,
                        "bounding_box": self._get_bounding_box(block.bounding_box)
                    })
        
        avg_confidence = total_confidence / confidence_count if confidence_count > 0 else 0
        
        return {
            "full_text": full_text,
            "character_count": len(full_text),
            "blocks": blocks,
            "paragraphs": paragraphs,
            "words": words,
            "avg_confidence": avg_confidence
        }
    
    def _analyze_handwriting(self, response) -> Dict[str, Any]:
        """Analyze text to distinguish handwritten vs printed content"""
        handwritten_text = []
        printed_text = []
        total_text = ""
        
        if response.full_text_annotation:
            total_text = response.full_text_annotation.text
            
            # Analyze confidence scores and text characteristics
            for page in response.full_text_annotation.pages:
                for block in page.blocks:
                    for paragraph in block.paragraphs:
                        for word in paragraph.words:
                            word_text = "".join([symbol.text for symbol in word.symbols])
                            word_confidence = word.confidence if hasattr(word, 'confidence') else 0.5
                            
                            # Heuristic: lower confidence often indicates handwriting
                            if word_confidence < 0.7:
                                handwritten_text.append(word_text)
                            else:
                                printed_text.append(word_text)
        
        handwritten_str = " ".join(handwritten_text)
        printed_str = " ".join(printed_text)
        
        total_words = len(handwritten_text) + len(printed_text)
        handwritten_percentage = (len(handwritten_text) / total_words * 100) if total_words > 0 else 0
        
        return {
            "handwritten_text": handwritten_str,
            "printed_text": printed_str,
            "total_text": total_text,
            "handwritten_percentage": handwritten_percentage
        }
    
    def _extract_table_structures(self, response) -> List[Dict[str, Any]]:
        """Extract table-like structures from document text"""
        tables = []
        
        # This is a simplified table detection based on text layout
        # In practice, you'd use more sophisticated algorithms
        if response.full_text_annotation:
            lines = response.full_text_annotation.text.split('\n')
            
            # Look for table-like patterns
            current_table = []
            for line in lines:
                # Simple heuristic: lines with multiple numbers/amounts might be table rows
                if self._looks_like_table_row(line):
                    current_table.append(line.split())
                else:
                    if len(current_table) > 2:  # At least 3 rows to be considered a table
                        tables.append({
                            "rows": current_table,
                            "row_count": len(current_table),
                            "estimated_columns": max(len(row) for row in current_table) if current_table else 0
                        })
                    current_table = []
            
            # Don't forget the last table
            if len(current_table) > 2:
                tables.append({
                    "rows": current_table,
                    "row_count": len(current_table),
                    "estimated_columns": max(len(row) for row in current_table) if current_table else 0
                })
        
        return tables
    
    def _looks_like_table_row(self, line: str) -> bool:
        """Heuristic to identify potential table rows"""
        # Look for patterns like dates, amounts, multiple spaces
        import re
        
        # Check for multiple whitespace-separated items
        items = line.split()
        if len(items) < 3:
            return False
        
        # Check for financial patterns (dates, amounts)
        has_date = bool(re.search(r'\d{1,2}[/-]\d{1,2}[/-]\d{2,4}', line))
        has_amount = bool(re.search(r'\$?\d+[,.]?\d*', line))
        
        return has_date or has_amount or len(items) >= 4
    
    def _process_logo_detection(self, logo_annotations) -> List[Dict[str, Any]]:
        """Process logo detection results"""
        logos = []
        for logo in logo_annotations:
            logos.append({
                "description": logo.description,
                "score": logo.score,
                "bounding_box": self._get_bounding_box(logo.bounding_poly)
            })
        return logos
    
    def _process_object_detection(self, object_annotations) -> List[Dict[str, Any]]:
        """Process object detection results"""
        objects = []
        for obj in object_annotations:
            objects.append({
                "name": obj.name,
                "score": obj.score,
                "bounding_box": self._get_bounding_box(obj.bounding_poly)
            })
        return objects
    
    def _process_text_detection(self, text_annotations) -> List[Dict[str, Any]]:
        """Process basic text detection results"""
        texts = []
        for text in text_annotations[1:]:  # Skip the first one (full text)
            texts.append({
                "text": text.description,
                "bounding_box": self._get_bounding_box(text.bounding_poly)
            })
        return texts
    
    def _process_safe_search(self, safe_search) -> Dict[str, str]:
        """Process safe search results"""
        if not safe_search:
            return {}
        
        likelihood_names = ['UNKNOWN', 'VERY_UNLIKELY', 'UNLIKELY', 'POSSIBLE', 'LIKELY', 'VERY_LIKELY']
        
        return {
            "adult": likelihood_names[safe_search.adult],
            "medical": likelihood_names[safe_search.medical],
            "spoofed": likelihood_names[safe_search.spoof],
            "violence": likelihood_names[safe_search.violence],
            "racy": likelihood_names[safe_search.racy]
        }
    
    def _get_bounding_box(self, bounding_poly) -> Dict[str, int]:
        """Extract bounding box coordinates"""
        if not bounding_poly or not hasattr(bounding_poly, 'vertices'):
            return {"x": 0, "y": 0, "width": 0, "height": 0}
        
        vertices = bounding_poly.vertices
        if not vertices:
            return {"x": 0, "y": 0, "width": 0, "height": 0}
        
        x_coords = [vertex.x for vertex in vertices]
        y_coords = [vertex.y for vertex in vertices]
        
        return {
            "x": min(x_coords),
            "y": min(y_coords),
            "width": max(x_coords) - min(x_coords),
            "height": max(y_coords) - min(y_coords)
        }
    
    def _fallback_response(self, error_msg: str) -> Dict[str, Any]:
        """Return fallback response when Cloud Vision fails"""
        return {
            "success": False,
            "error": error_msg,
            "extracted_text": "",
            "character_count": 0,
            "processing_method": "cloud_vision_failed"
        }

# Global instance for use across the application
cloud_vision_service = CloudVisionService()