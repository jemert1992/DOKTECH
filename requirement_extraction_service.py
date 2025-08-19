import re
import logging
from ai_service import answer_document_question

logger = logging.getLogger(__name__)

def extract_comprehensive_requirements(document_text):
    """
    Extract lender requirements using a two-phase approach:
    Phase 1: Find requirements checklist from pages 1-3
    Phase 2: Search entire document for pages containing those requirements
    """
    try:
        # Phase 1: Extract requirement list from first few pages
        logger.info("Phase 1: Extracting requirements list from first few pages")
        requirements_list = extract_requirements_checklist(document_text, num_pages=3)
        
        if not requirements_list:
            logger.warning("No requirements found in checklist - falling back to comprehensive analysis")
            return extract_comprehensive_requirements_fallback(document_text)
        
        # Phase 2: Search entire document for pages containing these requirements
        logger.info(f"Phase 2: Searching document for {len(requirements_list)} requirements")
        requirements_with_pages = find_requirements_in_document(requirements_list, document_text)
        
        return {
            'found_requirements': len(requirements_with_pages) > 0,
            'requirements': requirements_with_pages,
            'total_count': len(requirements_with_pages),
            'analysis_method': 'two_phase_extraction'
        }
        
    except Exception as e:
        logger.error(f"Two-phase requirement extraction failed: {e}")
        return {
            'found_requirements': False,
            'requirements': [],
            'total_count': 0,
            'error': str(e)
        }

def extract_requirements_checklist(document_text, num_pages=3):
    """Phase 1: Extract the list of requirements from the first few pages."""
    try:
        # Focus on first few pages where requirements typically appear
        first_pages = extract_first_pages(document_text, num_pages)
        
        if not first_pages.strip():
            logger.warning("No text found in first pages for requirement extraction")
            return []
        
        # Prepare AI prompt focused on extracting the checklist
        prompt = f"""
        You are analyzing a loan document to identify the specific lender requirements checklist. 
        Focus ONLY on extracting the list of what is required - not where it's fulfilled.
        
        Look for sections like:
        - "LENDER REQUIREMENTS"
        - "PRIOR TO DOCS" or "PRIOR TO CLOSING"
        - "CONDITIONS" or "CONDITIONS TO CLOSE"
        - "REQUIRED DOCUMENTS"
        - "HOW TO CLOSE A LOAN"
        - "NEXT STEPS" or "TO DO"
        
        Extract each requirement as a separate item. Focus on concrete items like:
        - Specific documents needed (deed, insurance, etc.)
        - Actions to be completed
        - Conditions to be met
        
        Document text (first {num_pages} pages):
        {first_pages[:5000]}
        
        Respond with a simple numbered list:
        1. [First requirement]
        2. [Second requirement]
        3. [Third requirement]
        etc.
        
        Only include clear, specific requirements. Do not include general statements.
        """
        
        # Get AI analysis
        response = answer_document_question(prompt, max_tokens=600)
        
        if not response:
            logger.warning("No AI response received for requirements checklist extraction")
            return []
        
        # Parse the numbered list response
        requirements = []
        lines = response.strip().split('\n')
        for line in lines:
            line = line.strip()
            if line and (line[0].isdigit() or line.startswith('•') or line.startswith('-')):
                # Clean up the requirement text
                requirement = line.split('.', 1)[-1].strip() if '.' in line else line
                requirement = requirement.lstrip('•-').strip()
                if requirement and len(requirement) > 10:  # Filter out very short items
                    requirements.append(requirement)
        
        logger.info(f"Extracted {len(requirements)} requirements from checklist: {[r[:30] + '...' for r in requirements[:3]]}")
        return requirements
        
    except Exception as e:
        logger.error(f"Error extracting requirements checklist: {e}")
        return []

def find_requirements_in_document(requirements_list, document_text):
    """Phase 2: Search the entire document to find pages containing each requirement."""
    try:
        # Try multiple page splitting patterns
        page_texts = {}
        
        # Pattern 1: "--- Page N ---"
        if '--- Page ' in document_text:
            pages = document_text.split('--- Page ')
            logger.info(f"Found {len(pages)} sections using '--- Page ' pattern")
            
            for page in pages[1:]:  # Skip first empty split
                if page.strip():
                    page_lines = page.strip().split('\n')
                    if page_lines:
                        try:
                            # Parse page number from format like "1 ---" or "1---"
                            page_header = page_lines[0].strip()
                            page_num_str = page_header.split('---')[0].strip()
                            page_num = int(page_num_str)
                            page_content = '\n'.join(page_lines[1:])
                            page_texts[page_num] = page_content.lower()  # Lowercase for matching
                            logger.info(f"Parsed page {page_num} with {len(page_content)} characters")
                        except (ValueError, IndexError) as e:
                            logger.warning(f"Failed to parse page number from: {page_lines[0][:50]} - {e}")
                            continue
        
        # Pattern 2: "Page N" at start of lines
        elif '\nPage ' in document_text or document_text.startswith('Page '):
            import re
            page_matches = list(re.finditer(r'\n(?:Page (\d+))', document_text))
            logger.info(f"Found {len(page_matches)} page markers using 'Page N' pattern")
            
            for i, match in enumerate(page_matches):
                page_num = int(match.group(1))
                start_pos = match.end()
                end_pos = page_matches[i + 1].start() if i + 1 < len(page_matches) else len(document_text)
                page_content = document_text[start_pos:end_pos].strip().lower()
                page_texts[page_num] = page_content
                logger.info(f"Parsed page {page_num} with {len(page_content)} characters")
        
        # Pattern 3: No clear page markers - divide into chunks
        else:
            logger.warning("No clear page markers found - dividing document into chunks")
            words = document_text.split()
            chunk_size = len(words) // 10  # Divide into roughly 10 sections
            if chunk_size < 100:
                chunk_size = 100  # Minimum chunk size
            
            for i in range(0, len(words), chunk_size):
                page_num = (i // chunk_size) + 1
                chunk_words = words[i:i + chunk_size]
                page_content = ' '.join(chunk_words).lower()
                page_texts[page_num] = page_content
                logger.info(f"Created chunk {page_num} with {len(page_content)} characters")
        
        logger.info(f"Successfully parsed {len(page_texts)} pages: {sorted(page_texts.keys())}")
        
        if not page_texts:
            logger.warning("No pages found in document - creating single page")
            page_texts[1] = document_text.lower()  # Treat entire document as page 1
        
        requirements_with_pages = []
        
        # For each requirement, find which pages contain related content
        for req_idx, requirement in enumerate(requirements_list):
            matching_pages = []
            
            # Extract key terms from the requirement for searching
            key_terms = extract_key_terms(requirement)
            
            # Search through all pages for these terms
            for page_num, page_content in page_texts.items():
                # Check if this page contains content related to this requirement
                relevance_score = calculate_page_relevance(key_terms, page_content)
                
                if relevance_score > 0.2:  # Lower threshold for better matching
                    matching_pages.append(page_num)
            
            if matching_pages:
                sorted_pages = sorted(matching_pages[:15])  # Limit to top 15 pages
                requirements_with_pages.append({
                    'requirement': requirement,
                    'requirement_text': requirement,  # Add both for compatibility
                    'type': classify_requirement_type(requirement),
                    'pages': sorted_pages,
                    'items': [requirement]  # Keep original format for compatibility
                })
                logger.info(f"Requirement '{requirement[:50]}...' found on pages: {sorted_pages}")
            else:
                # If no matches found, try with broader search or use first few pages
                fallback_pages = [p for p in range(1, min(6, max(page_texts.keys()) + 1)) if p in page_texts]
                if not fallback_pages:
                    fallback_pages = [1, 2, 3]  # Default fallback
                    
                requirements_with_pages.append({
                    'requirement': requirement,
                    'requirement_text': requirement,
                    'type': classify_requirement_type(requirement),
                    'pages': fallback_pages,
                    'items': [requirement]
                })
                logger.warning(f"No specific pages found for requirement: {requirement[:50]}... Using fallback: {fallback_pages}")
        
        return requirements_with_pages
        
    except Exception as e:
        logger.error(f"Error finding requirements in document: {e}")
        return []

def extract_key_terms(requirement):
    """Extract key searchable terms from a requirement."""
    import re
    
    # Remove common words and focus on key terms
    stop_words = {'the', 'and', 'or', 'of', 'to', 'in', 'for', 'with', 'by', 'from', 'as', 'is', 'are', 'be', 'been', 'being', 'have', 'has', 'had', 'will', 'would', 'could', 'should', 'may', 'might', 'must', 'shall', 'that', 'this', 'these', 'those'}
    
    # Extract words and important phrases
    words = re.findall(r'\b[a-zA-Z]{3,}\b', requirement.lower())
    key_terms = [word for word in words if word not in stop_words]
    
    # Also look for specific document types and important phrases
    important_patterns = [
        r'\b(?:deed|title|insurance|policy|survey|appraisal|inspection|loan|mortgage|closing|settlement|notary|notarized|executed|signed|original|copy|certified)\b',
        r'\b(?:prior to|before|after|within|by)\b',
        r'\b(?:hud|settlement|statement|disclosure|commitment|binder|endorsement)\b'
    ]
    
    for pattern in important_patterns:
        matches = re.findall(pattern, requirement.lower())
        key_terms.extend(matches)
    
    return list(set(key_terms))  # Remove duplicates

def calculate_page_relevance(key_terms, page_content):
    """Calculate how relevant a page is to a requirement based on key terms."""
    if not key_terms or not page_content:
        return 0.0
    
    matches = 0
    total_terms = len(key_terms)
    
    for term in key_terms:
        if term in page_content:
            matches += 1
            # Give extra weight to exact phrase matches
            if len(term) > 5:  # Longer terms are more significant
                matches += 0.5
    
    # Calculate relevance score (percentage of terms found)
    relevance = matches / total_terms if total_terms > 0 else 0.0
    return relevance

def classify_requirement_type(requirement):
    """Classify the type of requirement based on its content."""
    req_lower = requirement.lower()
    
    if any(word in req_lower for word in ['deed', 'title', 'policy', 'insurance', 'commitment']):
        return 'documentation'
    elif any(word in req_lower for word in ['inspection', 'survey', 'appraisal']):
        return 'inspection'
    elif any(word in req_lower for word in ['sign', 'execute', 'notarize', 'closing']):
        return 'procedure'
    elif any(word in req_lower for word in ['prior to', 'before', 'deadline', 'condition']):
        return 'condition'
    else:
        return 'general'

def extract_comprehensive_requirements_fallback(document_text):
    """Fallback to original comprehensive analysis if checklist approach fails."""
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
            'analysis_method': 'comprehensive_extraction_fallback'
        }
        
    except Exception as e:
        logger.error(f"Fallback comprehensive requirement extraction failed: {e}")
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