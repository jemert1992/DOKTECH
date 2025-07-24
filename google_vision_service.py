"""
Google Cloud Vision API Integration for Enhanced Document Analysis
Provides superior OCR, handwriting recognition, and document structure detection
"""

import os
import json
import base64
import logging
from typing import Dict, List, Tuple, Optional, Any
import requests
from PIL import Image
import io

logger = logging.getLogger(__name__)

class GoogleVisionService:
    """Enhanced document analysis using Google Cloud Vision API"""
    
    def __init__(self):
        self.api_key = os.environ.get('GOOGLE_CLOUD_API_KEY')
        if not self.api_key:
            raise ValueError("GOOGLE_CLOUD_API_KEY environment variable is required")
        
        self.base_url = "https://vision.googleapis.com/v1"
        self.session = requests.Session()
        
    def analyze_document_advanced(self, image_bytes: bytes) -> Dict[str, Any]:
        """
        Comprehensive document analysis using Google Vision API
        Returns structured data with text, layout, and confidence scores
        """
        try:
            # Encode image to base64
            image_b64 = base64.b64encode(image_bytes).decode('utf-8')
            
            # Prepare the request payload for comprehensive analysis
            payload = {
                "requests": [
                    {
                        "image": {
                            "content": image_b64
                        },
                        "features": [
                            {"type": "DOCUMENT_TEXT_DETECTION", "maxResults": 1},
                            {"type": "TEXT_DETECTION", "maxResults": 50},
                            {"type": "LABEL_DETECTION", "maxResults": 10},
                            {"type": "OBJECT_LOCALIZATION", "maxResults": 10}
                        ],
                        "imageContext": {
                            "languageHints": ["en", "es", "fr", "de", "it", "pt"]
                        }
                    }
                ]
            }
            
            # Make API request
            url = f"{self.base_url}/images:annotate?key={self.api_key}"
            response = self.session.post(url, json=payload, timeout=30)
            response.raise_for_status()
            
            result = response.json()
            
            if "error" in result:
                logger.error(f"Google Vision API error: {result['error']}")
                return self._fallback_response()
            
            return self._process_vision_response(result)
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Google Vision API request failed: {e}")
            return self._fallback_response()
        except Exception as e:
            logger.error(f"Google Vision analysis failed: {e}")
            return self._fallback_response()
    
    def extract_text_with_structure(self, image_bytes: bytes) -> Dict[str, Any]:
        """
        Extract text with detailed structure information
        Including paragraphs, words, symbols with confidence scores
        """
        try:
            image_b64 = base64.b64encode(image_bytes).decode('utf-8')
            
            payload = {
                "requests": [
                    {
                        "image": {"content": image_b64},
                        "features": [
                            {"type": "DOCUMENT_TEXT_DETECTION", "maxResults": 1}
                        ]
                    }
                ]
            }
            
            url = f"{self.base_url}/images:annotate?key={self.api_key}"
            response = self.session.post(url, json=payload, timeout=30)
            response.raise_for_status()
            
            result = response.json()
            
            if "responses" in result and result["responses"]:
                return self._extract_structured_text(result["responses"][0])
            
            return {"text": "", "confidence": 0, "structure": {}}
            
        except Exception as e:
            logger.error(f"Structured text extraction failed: {e}")
            return {"text": "", "confidence": 0, "structure": {}}
    
    def detect_handwriting(self, image_bytes: bytes) -> Dict[str, Any]:
        """
        Specialized handwriting detection and recognition
        """
        try:
            image_b64 = base64.b64encode(image_bytes).decode('utf-8')
            
            payload = {
                "requests": [
                    {
                        "image": {"content": image_b64},
                        "features": [
                            {"type": "DOCUMENT_TEXT_DETECTION", "maxResults": 1}
                        ],
                        "imageContext": {
                            "languageHints": ["en"],
                            "textDetectionParams": {
                                "enableTextDetectionConfidenceScore": True
                            }
                        }
                    }
                ]
            }
            
            url = f"{self.base_url}/images:annotate?key={self.api_key}"
            response = self.session.post(url, json=payload, timeout=30)
            response.raise_for_status()
            
            result = response.json()
            
            if "responses" in result and result["responses"]:
                return self._process_handwriting_response(result["responses"][0])
            
            return {"handwritten_text": "", "confidence": 0, "detected": False}
            
        except Exception as e:
            logger.error(f"Handwriting detection failed: {e}")
            return {"handwritten_text": "", "confidence": 0, "detected": False}
    
    def analyze_document_layout(self, image_bytes: bytes) -> Dict[str, Any]:
        """
        Analyze document layout and structure
        Detect tables, headers, paragraphs, etc.
        """
        try:
            image_b64 = base64.b64encode(image_bytes).decode('utf-8')
            
            payload = {
                "requests": [
                    {
                        "image": {"content": image_b64},
                        "features": [
                            {"type": "DOCUMENT_TEXT_DETECTION", "maxResults": 1},
                            {"type": "OBJECT_LOCALIZATION", "maxResults": 20}
                        ]
                    }
                ]
            }
            
            url = f"{self.base_url}/images:annotate?key={self.api_key}"
            response = self.session.post(url, json=payload, timeout=30)
            response.raise_for_status()
            
            result = response.json()
            
            if "responses" in result and result["responses"]:
                return self._analyze_layout_structure(result["responses"][0])
            
            return {"layout": {}, "structure": [], "confidence": 0}
            
        except Exception as e:
            logger.error(f"Document layout analysis failed: {e}")
            return {"layout": {}, "structure": [], "confidence": 0}
    
    def _process_vision_response(self, result: Dict) -> Dict[str, Any]:
        """Process comprehensive Vision API response"""
        response_data = {
            "text": "",
            "confidence": 0,
            "word_count": 0,
            "language": "en",
            "document_type": "unknown",
            "structure": {},
            "labels": [],
            "objects": [],
            "quality_score": 0
        }
        
        if "responses" not in result or not result["responses"]:
            return response_data
        
        vision_response = result["responses"][0]
        
        # Extract full text
        if "fullTextAnnotation" in vision_response:
            full_text = vision_response["fullTextAnnotation"]
            response_data["text"] = full_text.get("text", "")
            response_data["word_count"] = len(response_data["text"].split())
            
            # Calculate average confidence
            if "pages" in full_text:
                confidences = []
                for page in full_text["pages"]:
                    if "blocks" in page:
                        for block in page["blocks"]:
                            if "confidence" in block:
                                confidences.append(block["confidence"])
                
                if confidences:
                    response_data["confidence"] = sum(confidences) / len(confidences)
        
        # Extract labels for document classification
        if "labelAnnotations" in vision_response:
            response_data["labels"] = [
                {
                    "description": label["description"],
                    "score": label["score"],
                    "confidence": label.get("confidence", 0)
                }
                for label in vision_response["labelAnnotations"][:5]
            ]
            
            # Determine document type from labels
            response_data["document_type"] = self._classify_document_type(response_data["labels"])
        
        # Extract objects
        if "localizedObjectAnnotations" in vision_response:
            response_data["objects"] = [
                {
                    "name": obj["name"],
                    "score": obj["score"]
                }
                for obj in vision_response["localizedObjectAnnotations"][:5]
            ]
        
        # Calculate overall quality score
        response_data["quality_score"] = self._calculate_quality_score(vision_response)
        
        return response_data
    
    def _extract_structured_text(self, response: Dict) -> Dict[str, Any]:
        """Extract text with detailed structure information"""
        structured_data = {
            "text": "",
            "confidence": 0,
            "structure": {
                "paragraphs": [],
                "words": [],
                "symbols": []
            }
        }
        
        if "fullTextAnnotation" not in response:
            return structured_data
        
        full_text = response["fullTextAnnotation"]
        structured_data["text"] = full_text.get("text", "")
        
        if "pages" in full_text:
            for page in full_text["pages"]:
                if "blocks" in page:
                    for block in page["blocks"]:
                        if "paragraphs" in block:
                            for paragraph in block["paragraphs"]:
                                para_text = ""
                                para_confidence = []
                                
                                if "words" in paragraph:
                                    for word in paragraph["words"]:
                                        word_text = ""
                                        if "symbols" in word:
                                            for symbol in word["symbols"]:
                                                word_text += symbol.get("text", "")
                                                if "confidence" in symbol:
                                                    para_confidence.append(symbol["confidence"])
                                        
                                        para_text += word_text + " "
                                        
                                        structured_data["structure"]["words"].append({
                                            "text": word_text,
                                            "confidence": word.get("confidence", 0)
                                        })
                                
                                structured_data["structure"]["paragraphs"].append({
                                    "text": para_text.strip(),
                                    "confidence": sum(para_confidence) / len(para_confidence) if para_confidence else 0
                                })
        
        # Calculate overall confidence
        word_confidences = [w["confidence"] for w in structured_data["structure"]["words"] if w["confidence"] > 0]
        if word_confidences:
            structured_data["confidence"] = sum(word_confidences) / len(word_confidences)
        
        return structured_data
    
    def _process_handwriting_response(self, response: Dict) -> Dict[str, Any]:
        """Process handwriting detection response"""
        handwriting_data = {
            "handwritten_text": "",
            "confidence": 0,
            "detected": False,
            "regions": []
        }
        
        if "fullTextAnnotation" not in response:
            return handwriting_data
        
        full_text = response["fullTextAnnotation"]
        handwriting_data["handwritten_text"] = full_text.get("text", "")
        
        # Analyze confidence scores to determine if handwriting is present
        # Lower confidence scores often indicate handwritten text
        confidences = []
        if "pages" in full_text:
            for page in full_text["pages"]:
                if "blocks" in page:
                    for block in page["blocks"]:
                        if "confidence" in block:
                            confidences.append(block["confidence"])
        
        if confidences:
            avg_confidence = sum(confidences) / len(confidences)
            handwriting_data["confidence"] = avg_confidence
            
            # Heuristic: Lower confidence might indicate handwriting
            # This is a simplified approach - actual handwriting detection would need more sophisticated analysis
            handwriting_data["detected"] = avg_confidence < 0.8 and len(handwriting_data["handwritten_text"]) > 0
        
        return handwriting_data
    
    def _analyze_layout_structure(self, response: Dict) -> Dict[str, Any]:
        """Analyze document layout and structure"""
        layout_data = {
            "layout": {
                "has_tables": False,
                "has_headers": False,
                "column_count": 1,
                "paragraph_count": 0
            },
            "structure": [],
            "confidence": 0
        }
        
        if "fullTextAnnotation" in response:
            full_text = response["fullTextAnnotation"]
            
            if "pages" in full_text:
                for page in full_text["pages"]:
                    if "blocks" in page:
                        layout_data["layout"]["paragraph_count"] = len(page["blocks"])
                        
                        # Analyze block structure for layout detection
                        for block in page["blocks"]:
                            if "paragraphs" in block:
                                for paragraph in block["paragraphs"]:
                                    para_text = ""
                                    if "words" in paragraph:
                                        for word in paragraph["words"]:
                                            if "symbols" in word:
                                                for symbol in word["symbols"]:
                                                    para_text += symbol.get("text", "")
                                    
                                    # Simple heuristic for headers (all caps, short text)
                                    if para_text.isupper() and len(para_text.split()) <= 5:
                                        layout_data["layout"]["has_headers"] = True
                                    
                                    layout_data["structure"].append({
                                        "type": "paragraph",
                                        "text": para_text,
                                        "confidence": paragraph.get("confidence", 0)
                                    })
        
        # Calculate overall confidence
        confidences = [s["confidence"] for s in layout_data["structure"] if s["confidence"] > 0]
        if confidences:
            layout_data["confidence"] = sum(confidences) / len(confidences)
        
        return layout_data
    
    def _classify_document_type(self, labels: List[Dict]) -> str:
        """Classify document type based on detected labels"""
        if not labels:
            return "unknown"
        
        # Document type classification based on labels
        legal_terms = ["contract", "legal", "document", "agreement", "law", "court"]
        medical_terms = ["medical", "health", "patient", "diagnosis", "prescription", "hospital"]
        financial_terms = ["financial", "bank", "money", "invoice", "receipt", "statement"]
        
        label_texts = [label["description"].lower() for label in labels]
        
        if any(term in " ".join(label_texts) for term in legal_terms):
            return "legal"
        elif any(term in " ".join(label_texts) for term in medical_terms):
            return "medical"
        elif any(term in " ".join(label_texts) for term in financial_terms):
            return "financial"
        else:
            return "general"
    
    def _calculate_quality_score(self, response: Dict) -> float:
        """Calculate overall document quality score"""
        quality_factors = []
        
        # Text detection confidence
        if "fullTextAnnotation" in response:
            full_text = response["fullTextAnnotation"]
            if "pages" in full_text:
                confidences = []
                for page in full_text["pages"]:
                    if "blocks" in page:
                        for block in page["blocks"]:
                            if "confidence" in block:
                                confidences.append(block["confidence"])
                
                if confidences:
                    quality_factors.append(sum(confidences) / len(confidences))
        
        # Label detection scores
        if "labelAnnotations" in response:
            label_scores = [label["score"] for label in response["labelAnnotations"][:3]]
            if label_scores:
                quality_factors.append(sum(label_scores) / len(label_scores))
        
        # Return average quality score
        return sum(quality_factors) / len(quality_factors) if quality_factors else 0.5
    
    def _fallback_response(self) -> Dict[str, Any]:
        """Return fallback response when API fails"""
        return {
            "text": "",
            "confidence": 0,
            "word_count": 0,
            "language": "en",
            "document_type": "unknown",
            "structure": {},
            "labels": [],
            "objects": [],
            "quality_score": 0,
            "error": "Google Vision API unavailable - using fallback"
        }

# Global instance
vision_service = GoogleVisionService()