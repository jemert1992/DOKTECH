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
    """Analyze document structure and identify sections for real estate/lender documents with enhanced requirement detection."""
    try:
        prompt = f"""
        Analyze this document from a title company perspective. Look at the beginning of the document to understand the structure and identify ALL types of requirements or next steps.

        The document may contain various formats of requirements such as:
        - "LENDER REQUIREMENTS" 
        - "HOW TO CLOSE A LOAN"
        - "REQUIREMENTS FOR [LOAN TYPE]"
        - "NEXT STEPS" or "CONDITIONS"
        - "PRIOR TO DOCS" or "PTD"
        - Numbered procedural steps
        - Required documentation lists
        - Settlement instructions

        Return a JSON object with this format:
        {{
            "document_type": "Lender Package/Real Estate Document/Loan Application/Closing Instructions/Title Document",
            "has_requirements": true/false,
            "requirement_section_titles": ["found section titles"],
            "sections": [
                {{
                    "section_title": "Section Title",
                    "type": "requirements/procedures/documentation/conditions",
                    "start_index": 0,
                    "end_index": 100,
                    "content": "section content preview",
                    "actionable_items": ["list of actionable items found"]
                }}
            ],
            "summary": "Brief summary focusing on what title company needs to do",
            "next_steps_identified": ["key next steps for title company"]
        }}
        
        Document text (focusing on beginning sections):
        {text[:10000]}
        """
        
        response = openai.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "system",
                    "content": "You are an expert real estate and lending document analyst. When analyzing documents, prioritize these classifications: 1) Lender Package (contains requirements, conditions, or lending instructions), 2) Real Estate Document (property-related), 3) Loan Application, 4) Closing Instructions, 5) Title Document. Most documents with requirements or conditions should be classified as 'Lender Package' rather than 'Legal' documents."
                },
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"},
            max_tokens=2500,
            timeout=30
        )
        
        content = response.choices[0].message.content
        if not content:
            raise ValueError("Empty response from AI")
        result = json.loads(content)
        return result
    except Exception as e:
        logger.error(f"Failed to analyze document structure: {e}")
        return {
            "document_type": "unknown",
            "has_requirements": False,
            "requirement_section_titles": [],
            "sections": [],
            "summary": "Unable to analyze document structure",
            "next_steps_identified": []
        }

def extract_section_by_query(text, query):
    """Extract specific sections based on natural language query with confidence scores."""
    try:
        prompt = f"""
        Based on the user query: "{query}"
        
        Extract relevant sections from the following document text and provide confidence indicators.
        Return a JSON object with this format:
        {{
            "found_sections": [
                {{
                    "title": "Section Title",
                    "content": "Full section content",
                    "relevance_score": 0.95,
                    "confidence": 85,
                    "extracted_fields": [
                        {{
                            "field_name": "Property Address",
                            "field_value": "123 Main Street, City, State",
                            "confidence": 92,
                            "field_type": "address"
                        }},
                        {{
                            "field_name": "Loan Amount",
                            "field_value": "$500,000",
                            "confidence": 87,
                            "field_type": "financial"
                        }}
                    ]
                }}
            ],
            "summary": "Brief explanation of what was found",
            "extraction_confidence": 88
        }}
        
        For each extracted field, provide:
        - field_name: Clear description of what this field represents
        - field_value: The actual extracted value
        - confidence: 0-100 score indicating how certain you are about this extraction
        - field_type: Category like "address", "financial", "date", "contact", "legal", "property"
        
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
        
        content = response.choices[0].message.content
        if not content:
            raise ValueError("Empty response from AI")
        result = json.loads(content)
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
                "content": """You are an AI assistant specialized in analyzing financial and real estate documents. 

Format your responses with clear structure using:
- **Bold headings** for main sections
- • Bullet points for lists and key information  
- **Bold text** for important details like amounts, dates, names
- Line breaks between sections for readability
- Numbered lists (1., 2., 3.) for sequential information

Always structure responses with:
1. **Document Overview** (brief summary)
2. **Key Information** (main details in bullet points)
3. **Important Details** (specific numbers, dates, amounts)
4. **Summary** (conclusion or next steps if applicable)

Be conversational but professional. Focus on the most relevant information first."""
            }
        ]
        
        # Add conversation history if provided (limit to avoid token overload)
        if conversation_history:
            for msg in conversation_history[-3:]:  # Last 3 messages for context to stay under token limit
                role = "user" if msg.get('is_user', False) else "assistant"
                content = msg.get('content', '')
                # Limit message content to avoid token issues
                if len(content) > 500:
                    content = content[:500] + "..."
                messages.append({
                    "role": role,
                    "content": content
                })
        
        # Add current question with document context (limit text to avoid token limits)
        limited_text = text[:5000] if len(text) > 5000 else text  # Limit to ~5k chars to avoid token limits
        prompt = f"""
        Document content (excerpt):
        {limited_text}
        
        Question: {question}
        
        Please analyze this document and provide a well-structured response with clear formatting. Use markdown-style formatting with **bold headings**, bullet points, and proper line breaks for readability.
        """
        
        messages.append({"role": "user", "content": prompt})
        
        response = openai.chat.completions.create(
            model="gpt-4o",
            messages=messages,
            max_tokens=800,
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
        
        content = response.choices[0].message.content
        if not content:
            raise ValueError("Empty response from AI")
        result = json.loads(content)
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

def summarize_document(text):
    """Generate a comprehensive document summary."""
    try:
        response = openai.chat.completions.create(
            model="gpt-4o",  # the newest OpenAI model is "gpt-4o" which was released May 13, 2024. do not change this unless explicitly requested by the user
            messages=[
                {
                    "role": "system",
                    "content": """You are an expert document analyst. Create a concise but comprehensive summary of the document. 
                    Also determine the document type and provide a confidence score.
                    
                    Format your response as JSON:
                    {
                        "summary": "A comprehensive summary of the document",
                        "document_type": "category (legal, medical, financial, etc.)",
                        "confidence": 0.85
                    }"""
                },
                {
                    "role": "user",
                    "content": f"Analyze and summarize this document:\n\n{text[:4000]}"
                }
            ],
            response_format={"type": "json_object"},
            max_tokens=800,
            temperature=0.3
        )
        
        content = response.choices[0].message.content
        if not content:
            raise ValueError("Empty response from AI")
        result = json.loads(content)
        logger.info(f"Document summary generated successfully")
        return result
        
    except Exception as e:
        logger.error(f"Document summarization failed: {e}")
        return {
            "summary": "Unable to generate summary at this time.",
            "document_type": "unknown",
            "confidence": 0.0
        }

def generate_document_insights(text):
    """Generate AI-powered insights including key points and potential issues."""
    try:
        response = openai.chat.completions.create(
            model="gpt-4o",  # the newest OpenAI model is "gpt-4o" which was released May 13, 2024. do not change this unless explicitly requested by the user
            messages=[
                {
                    "role": "system",
                    "content": """You are a document analysis expert. Analyze the document and provide:
                    1. Key points (3-5 most important points)
                    2. Potential issues or concerns (if any)
                    3. Overall analysis of the document
                    
                    Format your response as JSON:
                    {
                        "key_points": ["point 1", "point 2", ...],
                        "issues": ["issue 1", "issue 2", ...],
                        "analysis": "Overall analysis of the document",
                        "confidence": 0.85
                    }"""
                },
                {
                    "role": "user",
                    "content": f"Analyze this document for insights:\n\n{text[:4000]}"
                }
            ],
            response_format={"type": "json_object"},
            max_tokens=1000,
            temperature=0.3
        )
        
        content = response.choices[0].message.content
        if not content:
            raise ValueError("Empty response from AI")
        result = json.loads(content)
        logger.info(f"Document insights generated successfully")
        return result
        
    except Exception as e:
        logger.error(f"Document insights generation failed: {e}")
        return {
            "key_points": ["Unable to generate key points at this time."],
            "issues": [],
            "analysis": "Analysis not available.",
            "confidence": 0.0
        }

def extract_keywords_and_entities(text):
    """Extract keywords and named entities from the document."""
    try:
        response = openai.chat.completions.create(
            model="gpt-4o",  # the newest OpenAI model is "gpt-4o" which was released May 13, 2024. do not change this unless explicitly requested by the user
            messages=[
                {
                    "role": "system",
                    "content": """You are a text analysis expert. Extract:
                    1. The most important keywords (5-10 words)
                    2. Named entities like names, organizations, locations, dates
                    
                    Format your response as JSON:
                    {
                        "keywords": ["keyword1", "keyword2", ...],
                        "entities": ["entity1", "entity2", ...],
                        "confidence": 0.85
                    }"""
                },
                {
                    "role": "user",
                    "content": f"Extract keywords and entities from this text:\n\n{text[:4000]}"
                }
            ],
            response_format={"type": "json_object"},
            max_tokens=600,
            temperature=0.2
        )
        
        content = response.choices[0].message.content
        if not content:
            raise ValueError("Empty response from AI")
        result = json.loads(content)
        logger.info(f"Keywords and entities extracted successfully")
        return result
        
    except Exception as e:
        logger.error(f"Keyword extraction failed: {e}")
        return {
            "keywords": [],
            "entities": [],
            "confidence": 0.0
        }
