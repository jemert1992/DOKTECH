"""
Validation schemas for API requests and responses
"""
from typing import Dict, Any, List, Optional
import re

class ValidationError(Exception):
    def __init__(self, message: str, field: str = None):
        self.message = message
        self.field = field
        super().__init__(message)

class BaseSchema:
    """Base validation schema"""
    
    @staticmethod
    def validate_string(value: Any, field_name: str, min_length: int = 0, max_length: int = None, required: bool = True) -> str:
        if value is None or value == "":
            if required:
                raise ValidationError(f"{field_name} is required", field_name)
            return ""
        
        if not isinstance(value, str):
            raise ValidationError(f"{field_name} must be a string", field_name)
        
        value = value.strip()
        
        if len(value) < min_length:
            raise ValidationError(f"{field_name} must be at least {min_length} characters", field_name)
        
        if max_length and len(value) > max_length:
            raise ValidationError(f"{field_name} must be no more than {max_length} characters", field_name)
        
        return value
    
    @staticmethod
    def validate_integer(value: Any, field_name: str, min_value: int = None, max_value: int = None) -> int:
        if not isinstance(value, int):
            try:
                value = int(value)
            except (ValueError, TypeError):
                raise ValidationError(f"{field_name} must be an integer", field_name)
        
        if min_value is not None and value < min_value:
            raise ValidationError(f"{field_name} must be at least {min_value}", field_name)
        
        if max_value is not None and value > max_value:
            raise ValidationError(f"{field_name} must be no more than {max_value}", field_name)
        
        return value
    
    @staticmethod
    def validate_list(value: Any, field_name: str, max_length: int = None, item_validator = None) -> List:
        if value is None:
            return []
        
        if not isinstance(value, list):
            raise ValidationError(f"{field_name} must be a list", field_name)
        
        if max_length and len(value) > max_length:
            raise ValidationError(f"{field_name} can contain at most {max_length} items", field_name)
        
        if item_validator:
            validated_items = []
            for i, item in enumerate(value):
                try:
                    validated_items.append(item_validator(item))
                except ValidationError as e:
                    raise ValidationError(f"{field_name}[{i}]: {e.message}", f"{field_name}[{i}]")
            return validated_items
        
        return value

class ChatMessageSchema(BaseSchema):
    """Validation schema for chat messages"""
    
    @classmethod
    def validate(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        validated = {}
        
        # Validate message
        validated['message'] = cls.validate_string(
            data.get('message'), 
            'message', 
            min_length=1, 
            max_length=1000
        )
        
        # Remove harmful content
        if cls._contains_harmful_content(validated['message']):
            raise ValidationError("Message contains inappropriate content", 'message')
        
        return validated
    
    @staticmethod
    def _contains_harmful_content(text: str) -> bool:
        """Basic harmful content detection"""
        harmful_patterns = [
            r'<script',
            r'javascript:',
            r'on\w+\s*=',
            r'eval\s*\(',
            r'alert\s*\(',
        ]
        
        text_lower = text.lower()
        for pattern in harmful_patterns:
            if re.search(pattern, text_lower):
                return True
        
        return False

class FindRequirementsSchema(BaseSchema):
    """Validation schema for find requirements requests"""
    
    @classmethod
    def validate(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        validated = {}
        
        # Optional parameters
        validated['max_pages'] = cls.validate_integer(
            data.get('max_pages', 5), 
            'max_pages', 
            min_value=1, 
            max_value=10
        )
        
        validated['include_confidence'] = bool(data.get('include_confidence', True))
        
        validated['priority_filter'] = data.get('priority_filter', 'all')
        if validated['priority_filter'] not in ['all', 'high', 'medium', 'low']:
            validated['priority_filter'] = 'all'
        
        return validated

class ExtractPagesSchema(BaseSchema):
    """Validation schema for extract pages requests"""
    
    @classmethod
    def validate(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        validated = {}
        
        # Validate selection method
        validated['selection'] = cls.validate_string(
            data.get('selection', 'auto'),
            'selection'
        )
        
        if validated['selection'] not in ['auto', 'manual', 'ai_recommended']:
            validated['selection'] = 'auto'
        
        # Validate page numbers if manual selection
        if validated['selection'] == 'manual':
            validated['page_numbers'] = cls.validate_list(
                data.get('page_numbers', []),
                'page_numbers',
                max_length=50,
                item_validator=lambda x: cls.validate_integer(x, 'page_number', min_value=1, max_value=1000)
            )
            
            if not validated['page_numbers']:
                raise ValidationError("page_numbers is required for manual selection", 'page_numbers')
        
        # Validate requirement texts for AI recommendation
        if validated['selection'] == 'ai_recommended':
            validated['requirement_texts'] = cls.validate_list(
                data.get('requirement_texts', []),
                'requirement_texts',
                max_length=20,
                item_validator=lambda x: cls.validate_string(x, 'requirement_text', min_length=5, max_length=500)
            )
        
        # Optional parameters
        validated['max_pages'] = cls.validate_integer(
            data.get('max_pages', 10),
            'max_pages',
            min_value=1,
            max_value=50
        )
        
        validated['include_excerpts'] = bool(data.get('include_excerpts', True))
        validated['confidence_threshold'] = data.get('confidence_threshold', 0.7)
        
        return validated

# Response schemas for documentation and validation
class ResponseSchemas:
    """Standard response formats"""
    
    @staticmethod
    def success_response(data: Any = None, message: str = None) -> Dict[str, Any]:
        """Standard success response format"""
        response = {"ok": True}
        if data is not None:
            response["data"] = data
        if message:
            response["message"] = message
        return response
    
    @staticmethod
    def error_response(code: str, message: str, details: Any = None) -> Dict[str, Any]:
        """Standard error response format"""
        response = {
            "ok": False,
            "error": {
                "code": code,
                "message": message
            }
        }
        if details:
            response["error"]["details"] = details
        return response
    
    @staticmethod
    def chat_response(ai_response: str, timestamp: str) -> Dict[str, Any]:
        """Chat API response format"""
        return {
            "ai_response": ai_response,
            "timestamp": timestamp
        }
    
    @staticmethod
    def requirements_response(requirements: List[Dict], document_info: Dict) -> Dict[str, Any]:
        """Find requirements API response format"""
        return {
            "requirements": requirements,
            "document_id": document_info.get("id"),
            "total_requirements": len(requirements),
            "pages_processed": document_info.get("pages_processed", 0),
            "processing_time": document_info.get("processing_time", 0),
            "summary": f"Found {len(requirements)} requirements"
        }
    
    @staticmethod
    def extraction_response(extracted_pages: List[Dict], metadata: Dict) -> Dict[str, Any]:
        """Extract pages API response format"""
        return {
            "extracted_pages": extracted_pages,
            "total_pages": len(extracted_pages),
            "extraction_method": metadata.get("method", "auto"),
            "confidence_scores": metadata.get("confidence_scores", []),
            "processing_time": metadata.get("processing_time", 0)
        }

def validate_request(schema_class, data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate request data using the specified schema
    
    Args:
        schema_class: The validation schema class
        data: The data to validate
        
    Returns:
        Dict of validated data
        
    Raises:
        ValidationError: If validation fails
    """
    try:
        return schema_class.validate(data)
    except ValidationError:
        raise
    except Exception as e:
        raise ValidationError(f"Validation failed: {str(e)}")