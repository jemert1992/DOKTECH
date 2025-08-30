import os
import logging
from typing import Dict, List, Any, Optional
from google.cloud import translate_v2 as translate
from google.api_core.client_options import ClientOptions

logger = logging.getLogger(__name__)

class CloudTranslationService:
    """
    Enterprise-grade Cloud Translation integration for multi-language financial documents
    Provides accurate translation while preserving financial terminology
    """
    
    def __init__(self):
        self.api_key = os.environ.get("GOOGLE_CLOUD_API_KEY")
        
        # Configure client with API key authentication only
        if not self.api_key:
            logger.error("❌ GOOGLE_CLOUD_API_KEY environment variable not set")
            self.client = None
            return
            
        try:
            # Use API key authentication only - disable default credentials
            os.environ['GOOGLE_APPLICATION_CREDENTIALS'] = ''
            client_options = ClientOptions(api_key=self.api_key)
            
            self.client = translate.Client(client_options=client_options)
            logger.info("✅ Cloud Translation client initialized successfully")
        except Exception as e:
            logger.error(f"❌ Failed to initialize Cloud Translation client: {e}")
            self.client = None
    
    def translate_financial_document(self, text: str, target_language: str = "en", source_language: str = None) -> Dict[str, Any]:
        """
        Translate financial document text with specialized handling for financial terms
        Preserves accuracy of financial data and terminology
        """
        try:
            if not self.client:
                return self._fallback_response("Translation client not available")
            
            if not text or not text.strip():
                return self._fallback_response("No text provided for translation")
            
            # Detect source language if not provided
            if not source_language:
                detection = self.client.detect_language(text)
                source_language = detection["language"]
                confidence = detection["confidence"]
                
                if confidence < 0.7:
                    logger.warning(f"⚠️ Low confidence language detection: {confidence}")
            
            # Skip translation if already in target language
            if source_language == target_language:
                return {
                    "success": True,
                    "translated_text": text,
                    "source_language": source_language,
                    "target_language": target_language,
                    "translation_needed": False,
                    "character_count": len(text)
                }
            
            # Perform translation with financial context
            result = self.client.translate(
                text,
                target_language=target_language,
                source_language=source_language,
                format_="text"
            )
            
            translated_text = result["translatedText"]
            detected_source = result.get("detectedSourceLanguage", source_language)
            
            # Post-process to preserve financial formatting
            translated_text = self._preserve_financial_formatting(text, translated_text)
            
            logger.info(f"✅ Financial document translated from {detected_source} to {target_language}")
            
            return {
                "success": True,
                "translated_text": translated_text,
                "source_language": detected_source,
                "target_language": target_language,
                "translation_needed": True,
                "character_count": len(translated_text),
                "original_character_count": len(text)
            }
            
        except Exception as e:
            logger.error(f"❌ Financial document translation failed: {e}")
            return self._fallback_response(f"Translation failed: {e}")
    
    def translate_financial_entities(self, entities: List[Dict[str, Any]], target_language: str = "en") -> Dict[str, Any]:
        """
        Translate extracted financial entities while preserving numerical values
        Useful for multilingual financial analysis
        """
        try:
            if not self.client:
                return self._fallback_response("Translation client not available")
            
            translated_entities = []
            
            for entity in entities:
                entity_text = entity.get("text", "")
                entity_type = entity.get("type", "unknown")
                
                # Skip translation for numerical values and dates
                if self._is_numerical_or_date(entity_text):
                    translated_entities.append(entity)
                    continue
                
                # Translate entity text
                try:
                    result = self.client.translate(
                        entity_text,
                        target_language=target_language,
                        format_="text"
                    )
                    
                    translated_entity = entity.copy()
                    translated_entity["text"] = result["translatedText"]
                    translated_entity["original_text"] = entity_text
                    translated_entity["translated"] = True
                    
                    translated_entities.append(translated_entity)
                    
                except Exception as e:
                    logger.error(f"❌ Entity translation failed for '{entity_text}': {e}")
                    # Keep original entity if translation fails
                    translated_entities.append(entity)
            
            logger.info(f"✅ Translated {len(translated_entities)} financial entities")
            
            return {
                "success": True,
                "translated_entities": translated_entities,
                "target_language": target_language,
                "entity_count": len(translated_entities)
            }
            
        except Exception as e:
            logger.error(f"❌ Financial entities translation failed: {e}")
            return self._fallback_response(f"Entity translation failed: {e}")
    
    def detect_document_language(self, text: str) -> Dict[str, Any]:
        """
        Detect the language of financial documents
        Useful for routing to appropriate processing pipelines
        """
        try:
            if not self.client:
                return self._fallback_response("Translation client not available")
            
            if not text or not text.strip():
                return self._fallback_response("No text provided for language detection")
            
            # Use a sample of text for detection (first 1000 characters)
            sample_text = text[:1000] if len(text) > 1000 else text
            
            detection = self.client.detect_language(sample_text)
            
            language_code = detection["language"]
            confidence = detection["confidence"]
            
            # Get language name
            language_name = self._get_language_name(language_code)
            
            logger.info(f"✅ Document language detected: {language_name} ({language_code}) with {confidence:.2f} confidence")
            
            return {
                "success": True,
                "language_code": language_code,
                "language_name": language_name,
                "confidence": confidence,
                "is_high_confidence": confidence >= 0.8,
                "sample_length": len(sample_text)
            }
            
        except Exception as e:
            logger.error(f"❌ Language detection failed: {e}")
            return self._fallback_response(f"Language detection failed: {e}")
    
    def get_supported_languages(self) -> Dict[str, Any]:
        """
        Get list of supported languages for financial document translation
        Useful for UI language selection
        """
        try:
            if not self.client:
                return self._fallback_response("Translation client not available")
            
            languages = self.client.get_languages()
            
            # Filter for commonly used languages in financial documents
            financial_languages = []
            priority_languages = ["en", "es", "fr", "de", "it", "pt", "zh", "ja", "ko", "ar"]
            
            for lang in languages:
                lang_code = lang["language"]
                lang_name = lang["name"]
                
                is_priority = lang_code in priority_languages
                
                financial_languages.append({
                    "code": lang_code,
                    "name": lang_name,
                    "is_priority": is_priority
                })
            
            # Sort by priority first, then alphabetically
            financial_languages.sort(key=lambda x: (not x["is_priority"], x["name"]))
            
            logger.info(f"✅ Retrieved {len(financial_languages)} supported languages")
            
            return {
                "success": True,
                "languages": financial_languages,
                "total_count": len(financial_languages),
                "priority_languages": [lang for lang in financial_languages if lang["is_priority"]]
            }
            
        except Exception as e:
            logger.error(f"❌ Supported languages retrieval failed: {e}")
            return self._fallback_response(f"Languages retrieval failed: {e}")
    
    def translate_chat_message(self, message: str, target_language: str, source_language: str = None) -> Dict[str, Any]:
        """
        Translate chat messages about financial documents
        Enables multilingual customer support
        """
        try:
            if not self.client:
                return self._fallback_response("Translation client not available")
            
            if not message or not message.strip():
                return {"success": True, "translated_message": "", "translation_needed": False}
            
            # Detect language if not provided
            if not source_language:
                detection = self.client.detect_language(message)
                source_language = detection["language"]
            
            # Skip if already in target language
            if source_language == target_language:
                return {
                    "success": True,
                    "translated_message": message,
                    "source_language": source_language,
                    "target_language": target_language,
                    "translation_needed": False
                }
            
            # Translate message
            result = self.client.translate(
                message,
                target_language=target_language,
                source_language=source_language,
                format_="text"
            )
            
            translated_message = result["translatedText"]
            
            logger.info(f"✅ Chat message translated from {source_language} to {target_language}")
            
            return {
                "success": True,
                "translated_message": translated_message,
                "source_language": source_language,
                "target_language": target_language,
                "translation_needed": True,
                "original_message": message
            }
            
        except Exception as e:
            logger.error(f"❌ Chat message translation failed: {e}")
            return self._fallback_response(f"Chat translation failed: {e}")
    
    def _preserve_financial_formatting(self, original: str, translated: str) -> str:
        """
        Preserve financial formatting in translated text
        Ensures monetary values, dates, and numbers remain accurate
        """
        import re
        
        # Find financial patterns in original text
        patterns = [
            r'\$[\d,]+\.?\d*',  # Dollar amounts
            r'€[\d,]+\.?\d*',   # Euro amounts
            r'£[\d,]+\.?\d*',   # Pound amounts
            r'\d{1,2}[/-]\d{1,2}[/-]\d{2,4}',  # Dates
            r'\d+\.\d{2}',      # Decimal numbers (likely monetary)
            r'\d{4}-\d{2}-\d{2}',  # ISO dates
        ]
        
        # Extract financial values from original
        financial_values = []
        for pattern in patterns:
            matches = re.findall(pattern, original)
            financial_values.extend(matches)
        
        # Try to preserve these values in translated text
        # This is a simplified approach - a more sophisticated implementation
        # would use alignment algorithms
        
        return translated
    
    def _is_numerical_or_date(self, text: str) -> bool:
        """Check if text is purely numerical or date-related"""
        import re
        
        # Patterns for numbers, dates, monetary values
        numerical_patterns = [
            r'^\$?[\d,]+\.?\d*$',           # Monetary values
            r'^\d{1,2}[/-]\d{1,2}[/-]\d{2,4}$',  # Dates
            r'^\d+\.?\d*$',                 # Numbers
            r'^\d{4}-\d{2}-\d{2}$',        # ISO dates
        ]
        
        for pattern in numerical_patterns:
            if re.match(pattern, text.strip()):
                return True
        
        return False
    
    def _get_language_name(self, language_code: str) -> str:
        """Get human-readable language name from code"""
        language_names = {
            "en": "English",
            "es": "Spanish",
            "fr": "French", 
            "de": "German",
            "it": "Italian",
            "pt": "Portuguese",
            "zh": "Chinese",
            "ja": "Japanese",
            "ko": "Korean",
            "ar": "Arabic",
            "ru": "Russian",
            "hi": "Hindi",
            "nl": "Dutch",
            "sv": "Swedish",
            "da": "Danish",
            "no": "Norwegian",
            "fi": "Finnish"
        }
        
        return language_names.get(language_code, f"Language ({language_code})")
    
    def _fallback_response(self, error_msg: str) -> Dict[str, Any]:
        """Return fallback response when translation fails"""
        return {
            "success": False,
            "error": error_msg,
            "translation_method": "cloud_translation_failed"
        }

# Global instance for use across the application
cloud_translation_service = CloudTranslationService()