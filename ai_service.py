import json
import os
import logging
from openai import OpenAI

# the newest OpenAI model is "gpt-4o" which was released May 13, 2024.
# do not change this unless explicitly requested by the user
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "default_key")
openai = OpenAI(api_key=OPENAI_API_KEY)

logger = logging.getLogger(__name__)

def analyze_document_structure(text):
    """Analyze document structure and identify sections."""
    try:
        prompt = f"""
        Analyze the following document text and identify its main sections and structure.
        Return a JSON object with the following format:
        {{
            "document_type": "report/contract/article/etc",
            "sections": [
                {{
                    "title": "Section Title",
                    "type": "executive_summary/introduction/financial_data/conclusion/etc",
                    "start_index": 0,
                    "end_index": 100,
                    "content": "section content preview"
                }}
            ],
            "summary": "Brief summary of the document"
        }}
        
        Document text:
        {text[:8000]}  # Limit to first 8000 characters for analysis
        """
        
        response = openai.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "system",
                    "content": "You are an expert document analyst. Analyze document structure and identify key sections."
                },
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"},
            max_tokens=2000,
            timeout=30  # 30 second timeout
        )
        
        result = json.loads(response.choices[0].message.content)
        return result
    except Exception as e:
        logger.error(f"Failed to analyze document structure: {e}")
        return {
            "document_type": "unknown",
            "sections": [],
            "summary": "Unable to analyze document structure"
        }

def extract_section_by_query(text, query):
    """Extract specific sections based on natural language query."""
    try:
        prompt = f"""
        Based on the user query: "{query}"
        
        Extract relevant sections from the following document text.
        Return a JSON object with this format:
        {{
            "found_sections": [
                {{
                    "title": "Section Title",
                    "content": "Full section content",
                    "relevance_score": 0.95
                }}
            ],
            "summary": "Brief explanation of what was found"
        }}
        
        Document text:
        {text}
        """
        
        response = openai.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "system",
                    "content": "You are an expert at extracting specific information from documents based on user queries."
                },
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"},
            max_tokens=3000,
            timeout=30
        )
        
        result = json.loads(response.choices[0].message.content)
        return result
    except Exception as e:
        logger.error(f"Failed to extract section: {e}")
        return {
            "found_sections": [],
            "summary": f"Unable to process query: {str(e)}"
        }

def answer_document_question(text, question, conversation_history=None):
    """Answer questions about the document content."""
    try:
        messages = [
            {
                "role": "system",
                "content": "You are an AI assistant specialized in answering questions about document content. "
                          "Provide accurate, detailed answers based on the document text provided."
            }
        ]
        
        # Add conversation history if provided
        if conversation_history:
            for msg in conversation_history[-10:]:  # Last 10 messages for context
                messages.append({
                    "role": "user" if msg.is_user else "assistant",
                    "content": msg.content
                })
        
        # Add current question with document context
        prompt = f"""
        Document content:
        {text}
        
        Question: {question}
        
        Please provide a detailed answer based on the document content above.
        """
        
        messages.append({"role": "user", "content": prompt})
        
        response = openai.chat.completions.create(
            model="gpt-4o",
            messages=messages,
            max_tokens=1500,
            temperature=0.3,
            timeout=30
        )
        
        return response.choices[0].message.content
    except Exception as e:
        logger.error(f"Failed to answer question: {e}")
        return f"I apologize, but I encountered an error while processing your question: {str(e)}"

def categorize_document(text):
    """Categorize the document type and content."""
    try:
        prompt = f"""
        Analyze the following document and categorize it.
        Return a JSON object with this format:
        {{
            "category": "business_report/legal_document/academic_paper/manual/etc",
            "subcategory": "more specific category",
            "confidence": 0.95,
            "key_topics": ["topic1", "topic2", "topic3"],
            "language": "english/spanish/etc"
        }}
        
        Document text (first 2000 characters):
        {text[:2000]}
        """
        
        response = openai.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "system",
                    "content": "You are an expert document classifier. Analyze documents and provide accurate categorization."
                },
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"},
            max_tokens=500
        )
        
        result = json.loads(response.choices[0].message.content)
        return result
    except Exception as e:
        logger.error(f"Failed to categorize document: {e}")
        return {
            "category": "unknown",
            "subcategory": "unknown",
            "confidence": 0.0,
            "key_topics": [],
            "language": "unknown"
        }
