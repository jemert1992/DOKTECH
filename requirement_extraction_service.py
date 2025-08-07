import re
import logging
from ai_service import answer_document_question

logger = logging.getLogger(__name__)

def extract_comprehensive_requirements(document_text):
    """
    Extract all types of requirements and next steps from a document using multiple approaches.
    This is designed for title companies to understand what needs to be done.
    """
    try:
        # Focus on first few pages where requirements typically appear
        first_pages = extract_first_pages(document_text, num_pages=5)
        
        # Use AI to analyze the document comprehensively
        ai_requirements = get_ai_requirements_analysis(first_pages)
        
        # Use pattern matching to find structured requirements
        pattern_requirements = get_pattern_based_requirements(first_pages)
        
        # Combine and deduplicate results
        all_requirements = combine_and_organize_requirements(ai_requirements, pattern_requirements)
        
        return {
            'found_requirements': len(all_requirements) > 0,
            'requirements': all_requirements,
            'total_count': len(all_requirements),
            'analysis_method': 'comprehensive_extraction'
        }
        
    except Exception as e:
        logger.error(f"Comprehensive requirement extraction failed: {e}")
        return {
            'found_requirements': False,
            'requirements': [],
            'total_count': 0,
            'error': str(e)
        }

def extract_first_pages(document_text, num_pages=5):
    """Extract text from the first N pages of the document."""
    pages = document_text.split('--- Page ')
    first_pages_text = ""
    
    for i, page in enumerate(pages[:num_pages + 1]):  # +1 because first split is usually header
        first_pages_text += page + "\n"
    
    return first_pages_text

def get_ai_requirements_analysis(text):
    """Use AI to comprehensively analyze document for requirements."""
    prompt = """
You are analyzing a loan document for a title company. Your job is to identify ALL actionable requirements, steps, and instructions that the title company needs to follow to close this loan successfully.

Look for these common formats in the document:
- "LENDER REQUIREMENTS" sections
- "HOW TO CLOSE A LOAN" procedures
- "REQUIREMENTS FOR [TYPE]" sections  
- "NEXT STEPS" or "TO-DO" lists
- "CONDITIONS PRECEDENT" or "CONDITIONS"
- "PRIOR TO DOCS" (PTD) requirements
- Numbered procedural steps (1., 2., 3.)
- Required documentation checklists
- Settlement agent instructions
- Closing timelines and deadlines

Extract each requirement as a separate item. For each requirement, provide:
1. The exact text of the requirement
2. What type of requirement it is (documentation, procedure, condition, etc.)
3. Any specific deadlines or timing mentioned

Format your response as a numbered list with clear, actionable items.
"""

    try:
        ai_response = answer_document_question(text, prompt, [])
        return parse_ai_response_to_requirements(ai_response)
    except Exception as e:
        logger.error(f"AI requirements analysis failed: {e}")
        return []

def get_pattern_based_requirements(text):
    """Use regex patterns to find structured requirements."""
    requirements = []
    
    # Common requirement section patterns
    section_patterns = [
        r'(?:LENDER\s+)?REQUIREMENTS?(?:\s+FOR\s+[\w\s]+)?[:\s]*\n(.*?)(?=\n\n|\n[A-Z]{3,}|--- Page|\Z)',
        r'HOW\s+TO\s+CLOSE(?:\s+A\s+|\s+THE\s+)?LOAN(?:\s+FOR\s+[\w\s]+)?[:\s]*\n(.*?)(?=\n\n|\n[A-Z]{3,}|--- Page|\Z)',
        r'(?:CONDITIONS?|NEXT\s+STEPS?|TO[-\s]?DO|INSTRUCTIONS?)[:\s]*\n(.*?)(?=\n\n|\n[A-Z]{3,}|--- Page|\Z)',
        r'PRIOR\s+TO\s+DOCS?[:\s]*\n(.*?)(?=\n\n|\n[A-Z]{3,}|--- Page|\Z)',
        r'(?:CLOSING|SETTLEMENT)\s+(?:PROCEDURES?|INSTRUCTIONS?|REQUIREMENTS?)[:\s]*\n(.*?)(?=\n\n|\n[A-Z]{3,}|--- Page|\Z)'
    ]
    
    for pattern in section_patterns:
        matches = re.findall(pattern, text, re.IGNORECASE | re.DOTALL)
        for match in matches:
            # Extract numbered items from the match
            numbered_items = re.findall(r'(\d+\.\s*[^\n]+(?:\n(?!\d+\.)[^\n]*)*)', match)
            for item in numbered_items:
                clean_item = item.strip()
                if len(clean_item) > 20:  # Filter out very short items
                    requirements.append({
                        'text': clean_item,
                        'type': 'structured_procedure',
                        'source': 'pattern_matching',
                        'confidence': 'high'
                    })
    
    # Look for bullet points and action items
    bullet_patterns = [
        r'[•\-\*]\s+([^\n]+(?:\n(?![•\-\*])[^\n]*)*)',
        r'(?:^|\n)([A-Z][^.]+(?:must|required|need|obtain|provide|submit|complete|ensure|verify)[^.]*\.)'
    ]
    
    for pattern in bullet_patterns:
        matches = re.findall(pattern, text, re.MULTILINE | re.IGNORECASE)
        for match in matches:
            clean_match = match.strip()
            if len(clean_match) > 25:
                requirements.append({
                    'text': clean_match,
                    'type': 'action_item',
                    'source': 'pattern_matching',
                    'confidence': 'medium'
                })
    
    return requirements

def parse_ai_response_to_requirements(ai_response):
    """Convert AI response text into structured requirement objects."""
    requirements = []
    
    if not ai_response:
        return requirements
    
    lines = ai_response.split('\n')
    current_item = []
    
    for line in lines:
        line = line.strip()
        
        # Check for list indicators
        if line and (line.startswith('-') or line.startswith('•') or 
                    line.startswith('*') or re.match(r'^\d+\.', line) or
                    line.startswith('✓') or line.startswith('□')):
            
            # Save previous item
            if current_item:
                item_text = ' '.join(current_item)
                if len(item_text) > 15:
                    requirements.append({
                        'text': item_text,
                        'type': 'ai_identified',
                        'source': 'ai_analysis',
                        'confidence': 'high'
                    })
            
            current_item = [line]
            
        elif line and current_item and not line.isupper():
            # Continue multi-line items
            current_item.append(line)
            
        elif line.isupper() and current_item:
            # New section starts
            break
    
    # Add the last item
    if current_item:
        item_text = ' '.join(current_item)
        if len(item_text) > 15:
            requirements.append({
                'text': item_text,
                'type': 'ai_identified',
                'source': 'ai_analysis',
                'confidence': 'high'
            })
    
    return requirements

def combine_and_organize_requirements(ai_requirements, pattern_requirements):
    """Combine requirements from different sources and remove duplicates."""
    all_requirements = []
    seen_texts = set()
    
    # Add AI requirements first (usually higher quality)
    for req in ai_requirements:
        text_key = req['text'][:50].lower()  # Use first 50 chars for comparison
        if text_key not in seen_texts:
            seen_texts.add(text_key)
            all_requirements.append({
                'requirement_text': req['text'],
                'category': req.get('type', 'general'),
                'source': req.get('source', 'ai_analysis'),
                'confidence': req.get('confidence', 'medium'),
                'priority': determine_priority(req['text'])
            })
    
    # Add pattern-based requirements if not duplicate
    for req in pattern_requirements:
        text_key = req['text'][:50].lower()
        if text_key not in seen_texts:
            seen_texts.add(text_key)
            all_requirements.append({
                'requirement_text': req['text'],
                'category': req.get('type', 'general'),
                'source': req.get('source', 'pattern_matching'),
                'confidence': req.get('confidence', 'medium'),
                'priority': determine_priority(req['text'])
            })
    
    # Sort by priority and confidence
    all_requirements.sort(key=lambda x: (
        priority_order(x['priority']),
        confidence_order(x['confidence'])
    ))
    
    return all_requirements

def determine_priority(text):
    """Determine priority based on text content."""
    high_priority_words = ['required', 'must', 'mandatory', 'prior to docs', 'ptd', 'deadline']
    medium_priority_words = ['should', 'need', 'obtain', 'provide', 'ensure']
    
    text_lower = text.lower()
    
    if any(word in text_lower for word in high_priority_words):
        return 'high'
    elif any(word in text_lower for word in medium_priority_words):
        return 'medium'
    else:
        return 'low'

def priority_order(priority):
    """Return numeric order for priority sorting."""
    order = {'high': 1, 'medium': 2, 'low': 3}
    return order.get(priority, 4)

def confidence_order(confidence):
    """Return numeric order for confidence sorting."""
    order = {'high': 1, 'medium': 2, 'low': 3}
    return order.get(confidence, 4)