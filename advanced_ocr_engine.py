"""
Advanced Multi-Engine OCR System
Provides intelligent OCR routing with multiple providers and specialized engines
"""

import os
import json
import logging
import asyncio
from typing import Dict, List, Tuple, Optional, Any
from enum import Enum
import base64
import requests
from io import BytesIO
from PIL import Image
import numpy as np

from document_intelligence_service import DocumentType, document_intelligence
from google_vision_service import vision_service

logger = logging.getLogger(__name__)

class OCREngine(Enum):
    """Available OCR engines"""
    GOOGLE_VISION = "google_vision"
    TESSERACT = "tesseract"
    AZURE_COMPUTER_VISION = "azure_cv"
    AWS_TEXTRACT = "aws_textract"
    PADDLE_OCR = "paddle_ocr"
    EASY_OCR = "easy_ocr"

class OCRQuality(Enum):
    """OCR quality levels"""
    FAST = "fast"           # Speed-optimized
    BALANCED = "balanced"   # Balance of speed and accuracy
    ACCURATE = "accurate"   # Accuracy-optimized
    SPECIALIZED = "specialized"  # Document-type optimized

class AdvancedOCREngine:
    """Multi-provider OCR engine with intelligent routing"""
    
    def __init__(self):
        self.engines = self._initialize_engines()
        self.routing_rules = self._load_routing_rules()
        self.fallback_chain = [
            OCREngine.GOOGLE_VISION,
            OCREngine.TESSERACT,
            OCREngine.EASY_OCR
        ]
        
    def _initialize_engines(self) -> Dict[OCREngine, bool]:
        """Initialize available OCR engines"""
        engines = {}
        
        # Google Vision (already integrated)
        try:
            engines[OCREngine.GOOGLE_VISION] = bool(os.environ.get('GOOGLE_CLOUD_API_KEY'))
        except:
            engines[OCREngine.GOOGLE_VISION] = False
            
        # Tesseract (always available)
        engines[OCREngine.TESSERACT] = True
        
        # Azure Computer Vision
        engines[OCREngine.AZURE_COMPUTER_VISION] = bool(os.environ.get('AZURE_CV_ENDPOINT') and os.environ.get('AZURE_CV_KEY'))
        
        # AWS Textract
        engines[OCREngine.AWS_TEXTRACT] = bool(os.environ.get('AWS_ACCESS_KEY_ID') and os.environ.get('AWS_SECRET_ACCESS_KEY'))
        
        # EasyOCR (can be installed if needed)
        try:
            import easyocr
            engines[OCREngine.EASY_OCR] = True
        except ImportError:
            engines[OCREngine.EASY_OCR] = False
            
        # PaddleOCR (can be installed if needed)
        try:
            import paddleocr
            engines[OCREngine.PADDLE_OCR] = True
        except ImportError:
            engines[OCREngine.PADDLE_OCR] = False
            
        logger.info(f\"Available OCR engines: {[engine.value for engine, available in engines.items() if available]}\")\n        return engines
        
    def _load_routing_rules(self) -> Dict[str, Dict]:
        \"\"\"Load OCR routing rules based on document type and requirements\"\"\"
        return {
            # Identity Documents - Need high accuracy
            DocumentType.DRIVERS_LICENSE.value: {
                'primary': OCREngine.GOOGLE_VISION,
                'secondary': OCREngine.AZURE_COMPUTER_VISION,
                'fallback': OCREngine.EASY_OCR,
                'quality': OCRQuality.ACCURATE,
                'preprocessing': 'id_card_optimized'
            },
            DocumentType.STATE_ID.value: {
                'primary': OCREngine.GOOGLE_VISION,
                'secondary': OCREngine.AZURE_COMPUTER_VISION,
                'fallback': OCREngine.EASY_OCR,
                'quality': OCRQuality.ACCURATE,
                'preprocessing': 'id_card_optimized'
            },
            DocumentType.PASSPORT.value: {
                'primary': OCREngine.GOOGLE_VISION,
                'secondary': OCREngine.AZURE_COMPUTER_VISION,
                'fallback': OCREngine.TESSERACT,
                'quality': OCRQuality.ACCURATE,
                'preprocessing': 'passport_optimized'
            },
            
            # Financial Documents - Need table/number recognition
            DocumentType.BANK_STATEMENT.value: {
                'primary': OCREngine.AZURE_COMPUTER_VISION,  # Excellent for tables
                'secondary': OCREngine.GOOGLE_VISION,
                'fallback': OCREngine.TESSERACT,
                'quality': OCRQuality.SPECIALIZED,
                'preprocessing': 'table_optimized'
            },
            DocumentType.CHECK.value: {
                'primary': OCREngine.GOOGLE_VISION,
                'secondary': OCREngine.TESSERACT,
                'fallback': OCREngine.EASY_OCR,
                'quality': OCRQuality.SPECIALIZED,
                'preprocessing': 'check_optimized'
            },
            DocumentType.TAX_RETURN.value: {
                'primary': OCREngine.AWS_TEXTRACT,  # Excellent for forms
                'secondary': OCREngine.GOOGLE_VISION,
                'fallback': OCREngine.AZURE_COMPUTER_VISION,
                'quality': OCRQuality.ACCURATE,
                'preprocessing': 'form_optimized'
            },
            
            # Forms and Applications
            DocumentType.PRE_QUALIFICATION_FORM.value: {
                'primary': OCREngine.AWS_TEXTRACT,
                'secondary': OCREngine.GOOGLE_VISION,
                'fallback': OCREngine.TESSERACT,
                'quality': OCRQuality.SPECIALIZED,
                'preprocessing': 'form_optimized'
            },
            DocumentType.APPLICATION_FORM.value: {
                'primary': OCREngine.AWS_TEXTRACT,
                'secondary': OCREngine.GOOGLE_VISION,
                'fallback': OCREngine.TESSERACT,
                'quality': OCRQuality.SPECIALIZED,
                'preprocessing': 'form_optimized'
            },
            
            # General Documents - Balance speed and accuracy
            'default': {
                'primary': OCREngine.GOOGLE_VISION,
                'secondary': OCREngine.TESSERACT,
                'fallback': OCREngine.EASY_OCR,
                'quality': OCRQuality.BALANCED,
                'preprocessing': 'standard'
            }
        }
    
    def select_optimal_engine(self, document_type: DocumentType, image_quality: float = 0.8) -> List[OCREngine]:
        \"\"\"Select the optimal OCR engine chain for a document type\"\"\"
        doc_key = document_type.value if document_type != DocumentType.UNKNOWN else 'default'
        rules = self.routing_rules.get(doc_key, self.routing_rules['default'])
        
        engine_chain = []
        
        # Add primary engine if available
        primary = rules['primary']
        if self.engines.get(primary, False):
            engine_chain.append(primary)
        
        # Add secondary engine if available and different from primary
        secondary = rules['secondary']
        if self.engines.get(secondary, False) and secondary != primary:
            engine_chain.append(secondary)
        
        # Add fallback if available and different from others
        fallback = rules['fallback']
        if self.engines.get(fallback, False) and fallback not in engine_chain:
            engine_chain.append(fallback)
        
        # If no engines available from rules, use fallback chain
        if not engine_chain:
            engine_chain = [engine for engine in self.fallback_chain if self.engines.get(engine, False)]
        
        logger.info(f\"Selected OCR engine chain for {doc_key}: {[e.value for e in engine_chain]}\")\n        return engine_chain
    
    async def extract_text_multi_engine(self, image_bytes: bytes, document_type: DocumentType) -> Dict[str, Any]:
        \"\"\"Extract text using multiple OCR engines with quality assessment\"\"\"
        engine_chain = self.select_optimal_engine(document_type)
        results = []
        
        for engine in engine_chain:
            try:
                result = await self._extract_with_engine(engine, image_bytes, document_type)
                if result and result.get('text', '').strip():
                    results.append(result)
                    
                    # If we got high-confidence result, we can stop here
                    if result.get('confidence', 0) > 0.9:
                        logger.info(f\"High confidence result from {engine.value}, stopping chain\")\n                        break
                        \n            except Exception as e:\n                logger.warning(f\"Engine {engine.value} failed: {e}\")\n                continue\n        \n        # Select best result or combine results\n        return self._select_best_result(results)\n    \n    async def _extract_with_engine(self, engine: OCREngine, image_bytes: bytes, document_type: DocumentType) -> Dict[str, Any]:\n        \"\"\"Extract text with a specific OCR engine\"\"\"\n        try:\n            if engine == OCREngine.GOOGLE_VISION:\n                return await self._extract_google_vision(image_bytes)\n            elif engine == OCREngine.AZURE_COMPUTER_VISION:\n                return await self._extract_azure_cv(image_bytes)\n            elif engine == OCREngine.AWS_TEXTRACT:\n                return await self._extract_aws_textract(image_bytes, document_type)\n            elif engine == OCREngine.EASY_OCR:\n                return await self._extract_easyocr(image_bytes)\n            elif engine == OCREngine.PADDLE_OCR:\n                return await self._extract_paddleocr(image_bytes)\n            elif engine == OCREngine.TESSERACT:\n                return await self._extract_tesseract(image_bytes, document_type)\n            else:\n                return None\n        except Exception as e:\n            logger.error(f\"Engine {engine.value} extraction failed: {e}\")\n            return None\n    \n    async def _extract_google_vision(self, image_bytes: bytes) -> Dict[str, Any]:\n        \"\"\"Extract using Google Vision API\"\"\"\n        try:\n            result = vision_service.analyze_document_advanced(image_bytes)\n            return {\n                'engine': OCREngine.GOOGLE_VISION.value,\n                'text': result.get('text', ''),\n                'confidence': result.get('confidence', 0),\n                'layout': result.get('layout', {}),\n                'language': result.get('language', 'en')\n            }\n        except Exception as e:\n            logger.error(f\"Google Vision failed: {e}\")\n            return None\n    \n    async def _extract_azure_cv(self, image_bytes: bytes) -> Dict[str, Any]:\n        \"\"\"Extract using Azure Computer Vision API\"\"\"\n        endpoint = os.environ.get('AZURE_CV_ENDPOINT')\n        api_key = os.environ.get('AZURE_CV_KEY')\n        \n        if not endpoint or not api_key:\n            return None\n        \n        try:\n            url = f\"{endpoint}/vision/v3.2/read/analyze\"\n            headers = {\n                'Ocp-Apim-Subscription-Key': api_key,\n                'Content-Type': 'application/octet-stream'\n            }\n            \n            # Submit for analysis\n            response = requests.post(url, headers=headers, data=image_bytes, timeout=30)\n            response.raise_for_status()\n            \n            # Get operation location\n            operation_url = response.headers.get('Operation-Location')\n            if not operation_url:\n                return None\n            \n            # Poll for results\n            import time\n            for _ in range(30):  # Wait up to 30 seconds\n                result_response = requests.get(operation_url, headers={'Ocp-Apim-Subscription-Key': api_key})\n                result_data = result_response.json()\n                \n                if result_data.get('status') == 'succeeded':\n                    text_lines = []\n                    confidence_scores = []\n                    \n                    for page in result_data.get('analyzeResult', {}).get('readResults', []):\n                        for line in page.get('lines', []):\n                            text_lines.append(line.get('text', ''))\n                            # Azure doesn't provide line-level confidence, use page-level\n                            confidence_scores.append(0.85)  # Reasonable default\n                    \n                    full_text = '\\n'.join(text_lines)\n                    avg_confidence = sum(confidence_scores) / len(confidence_scores) if confidence_scores else 0\n                    \n                    return {\n                        'engine': OCREngine.AZURE_COMPUTER_VISION.value,\n                        'text': full_text,\n                        'confidence': avg_confidence,\n                        'layout': {'has_tables': True},  # Azure is good at tables\n                        'language': 'en'\n                    }\n                elif result_data.get('status') == 'failed':\n                    break\n                \n                await asyncio.sleep(1)\n            \n            return None\n            \n        except Exception as e:\n            logger.error(f\"Azure Computer Vision failed: {e}\")\n            return None\n    \n    async def _extract_aws_textract(self, image_bytes: bytes, document_type: DocumentType) -> Dict[str, Any]:\n        \"\"\"Extract using AWS Textract (placeholder - requires boto3)\"\"\"\n        # This would require boto3 and proper AWS credentials\n        # For now, return None to fall back to other engines\n        return None\n    \n    async def _extract_easyocr(self, image_bytes: bytes) -> Dict[str, Any]:\n        \"\"\"Extract using EasyOCR\"\"\"\n        try:\n            import easyocr\n            \n            # Convert bytes to PIL Image\n            image = Image.open(BytesIO(image_bytes))\n            image_np = np.array(image)\n            \n            # Initialize EasyOCR reader (cached after first use)\n            if not hasattr(self, '_easyocr_reader'):\n                self._easyocr_reader = easyocr.Reader(['en'])\n            \n            results = self._easyocr_reader.readtext(image_np)\n            \n            text_lines = []\n            confidence_scores = []\n            \n            for (bbox, text, confidence) in results:\n                text_lines.append(text)\n                confidence_scores.append(confidence)\n            \n            full_text = '\\n'.join(text_lines)\n            avg_confidence = sum(confidence_scores) / len(confidence_scores) if confidence_scores else 0\n            \n            return {\n                'engine': OCREngine.EASY_OCR.value,\n                'text': full_text,\n                'confidence': avg_confidence,\n                'layout': {},\n                'language': 'en'\n            }\n            \n        except ImportError:\n            logger.warning(\"EasyOCR not installed\")\n            return None\n        except Exception as e:\n            logger.error(f\"EasyOCR failed: {e}\")\n            return None\n    \n    async def _extract_paddleocr(self, image_bytes: bytes) -> Dict[str, Any]:\n        \"\"\"Extract using PaddleOCR (placeholder)\"\"\"\n        # PaddleOCR would be good for multilingual support\n        return None\n    \n    async def _extract_tesseract(self, image_bytes: bytes, document_type: DocumentType) -> Dict[str, Any]:\n        \"\"\"Extract using Tesseract with document-specific configuration\"\"\"\n        try:\n            import pytesseract\n            from PIL import Image\n            \n            # Convert bytes to PIL Image\n            image = Image.open(BytesIO(image_bytes))\n            \n            # Document-specific Tesseract configuration\n            config = self._get_tesseract_config(document_type)\n            \n            # Extract text\n            text = pytesseract.image_to_string(image, config=config, timeout=30)\n            \n            # Estimate confidence (Tesseract doesn't always provide this easily)\n            confidence = 0.7  # Default reasonable confidence\n            \n            return {\n                'engine': OCREngine.TESSERACT.value,\n                'text': text,\n                'confidence': confidence,\n                'layout': {},\n                'language': 'en'\n            }\n            \n        except Exception as e:\n            logger.error(f\"Tesseract failed: {e}\")\n            return None\n    \n    def _get_tesseract_config(self, document_type: DocumentType) -> str:\n        \"\"\"Get optimal Tesseract configuration for document type\"\"\"\n        configs = {\n            DocumentType.DRIVERS_LICENSE: '--psm 6 --oem 3 -c tessedit_char_whitelist=0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz /-',\n            DocumentType.CHECK: '--psm 6 --oem 3 -c tessedit_char_whitelist=0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ /-:$.,',\n            DocumentType.BANK_STATEMENT: '--psm 6 --oem 3',\n            DocumentType.PRE_QUALIFICATION_FORM: '--psm 6 --oem 3',\n            DocumentType.TAX_RETURN: '--psm 6 --oem 3'\n        }\n        \n        return configs.get(document_type, '--psm 3 --oem 3')  # Default config\n    \n    def _select_best_result(self, results: List[Dict[str, Any]]) -> Dict[str, Any]:\n        \"\"\"Select the best OCR result from multiple engines\"\"\"\n        if not results:\n            return {\n                'text': '',\n                'confidence': 0,\n                'engine': 'none',\n                'layout': {},\n                'language': 'en'\n            }\n        \n        if len(results) == 1:\n            return results[0]\n        \n        # Score results based on confidence, text length, and engine preference\n        scored_results = []\n        \n        for result in results:\n            score = 0\n            \n            # Base confidence score\n            score += result.get('confidence', 0) * 50\n            \n            # Text length bonus (longer text often means better extraction)\n            text_length = len(result.get('text', '').strip())\n            score += min(text_length / 100, 20)  # Up to 20 points for length\n            \n            # Engine preference bonus\n            engine_bonuses = {\n                OCREngine.GOOGLE_VISION.value: 10,\n                OCREngine.AZURE_COMPUTER_VISION.value: 8,\n                OCREngine.AWS_TEXTRACT.value: 7,\n                OCREngine.EASY_OCR.value: 5,\n                OCREngine.TESSERACT.value: 3\n            }\n            score += engine_bonuses.get(result.get('engine'), 0)\n            \n            scored_results.append((score, result))\n        \n        # Return the highest-scored result\n        best_result = max(scored_results, key=lambda x: x[0])[1]\n        \n        logger.info(f\"Selected best result from {best_result.get('engine')} with score {max(scored_results, key=lambda x: x[0])[0]:.2f}\")\n        \n        return best_result\n    \n    def analyze_document_layout(self, image_bytes: bytes) -> Dict[str, Any]:\n        \"\"\"Analyze document layout using computer vision techniques\"\"\"\n        try:\n            from PIL import Image\n            import cv2\n            \n            # Convert to OpenCV format\n            image = Image.open(BytesIO(image_bytes))\n            image_cv = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)\n            gray = cv2.cvtColor(image_cv, cv2.COLOR_BGR2GRAY)\n            \n            # Detect horizontal and vertical lines (tables)\n            horizontal_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 1))\n            vertical_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 25))\n            \n            horizontal_lines = cv2.morphologyEx(gray, cv2.MORPH_OPEN, horizontal_kernel, iterations=2)\n            vertical_lines = cv2.morphologyEx(gray, cv2.MORPH_OPEN, vertical_kernel, iterations=2)\n            \n            has_tables = np.sum(horizontal_lines) > 1000 and np.sum(vertical_lines) > 1000\n            \n            # Detect text regions\n            contours, _ = cv2.findContours(gray, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)\n            text_regions = len([c for c in contours if cv2.contourArea(c) > 100])\n            \n            # Detect potential signature areas (usually at bottom)\n            height, width = gray.shape\n            bottom_section = gray[int(height*0.8):, :]\n            signature_candidates = cv2.findContours(bottom_section, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]\n            has_signatures = len([c for c in signature_candidates if cv2.contourArea(c) > 200]) > 0\n            \n            return {\n                'has_tables': has_tables,\n                'has_forms': text_regions > 10,  # Many small text regions suggest a form\n                'has_signatures': has_signatures,\n                'text_regions': text_regions,\n                'layout_complexity': 'high' if text_regions > 20 else 'medium' if text_regions > 10 else 'low'\n            }\n            \n        except Exception as e:\n            logger.warning(f\"Layout analysis failed: {e}\")\n            return {\n                'has_tables': False,\n                'has_forms': False,\n                'has_signatures': False,\n                'text_regions': 0,\n                'layout_complexity': 'unknown'\n            }\n\n# Initialize global advanced OCR engine\nadvanced_ocr = AdvancedOCREngine()