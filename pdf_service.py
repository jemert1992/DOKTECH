"""
PDF generation service for creating new PDFs from extracted content.
"""

import os
import logging
from io import BytesIO
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from PyPDF2 import PdfReader, PdfWriter
from PIL import Image
from pdf2image import convert_from_path
import tempfile

logger = logging.getLogger(__name__)

def convert_image_to_pdf(image_path):
    """Convert an image file to PDF format for consistent processing."""
    try:
        # Open and process the image
        with Image.open(image_path) as img:
            # Convert RGBA to RGB if needed
            if img.mode == 'RGBA':
                # Create a white background
                rgb_img = Image.new('RGB', img.size, (255, 255, 255))
                rgb_img.paste(img, mask=img.split()[-1])  # Use alpha channel as mask
                img = rgb_img
            elif img.mode != 'RGB':
                img = img.convert('RGB')
            
            # Generate output filename
            base_path = os.path.splitext(image_path)[0]
            pdf_path = f"{base_path}_converted.pdf"
            
            # Create PDF with high quality
            img.save(pdf_path, "PDF", quality=95, resolution=300.0)
            
            logger.info(f"Successfully converted image to PDF: {pdf_path}")
            return pdf_path
            
    except Exception as e:
        logger.error(f"Failed to convert image to PDF: {e}")
        return None

class PDFGenerator:
    """Service for generating PDFs from extracted content."""
    
    def __init__(self):
        self.styles = getSampleStyleSheet()
        self.title_style = ParagraphStyle(
            'CustomTitle',
            parent=self.styles['Heading1'],
            fontSize=16,
            spaceAfter=30,
            alignment=TA_CENTER
        )
        self.page_title_style = ParagraphStyle(
            'PageTitle',
            parent=self.styles['Heading2'],
            fontSize=14,
            spaceAfter=20,
            alignment=TA_LEFT
        )
        self.content_style = ParagraphStyle(
            'Content',
            parent=self.styles['Normal'],
            fontSize=10,
            spaceAfter=12,
            alignment=TA_LEFT
        )
    
    def create_requirements_pdf(self, document_sections, original_filename):
        """Create a new PDF containing only the lender requirement pages."""
        try:
            # Create PDF buffer
            buffer = BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=letter,
                                  rightMargin=72, leftMargin=72,
                                  topMargin=72, bottomMargin=18)
            
            # Build content
            story = []
            
            # Add title
            title = f"Lender Requirements - {original_filename}"
            story.append(Paragraph(title, self.title_style))
            story.append(Spacer(1, 0.5*inch))
            
            # Add each requirement section
            for section in document_sections:
                # Add page title
                story.append(Paragraph(section.section_title, self.page_title_style))
                
                # Add content
                content_lines = section.content.split('\n')
                for line in content_lines:
                    if line.strip():
                        # Clean up the line for PDF display
                        clean_line = line.strip()
                        if clean_line:
                            story.append(Paragraph(clean_line, self.content_style))
                
                # Add page break after each section
                story.append(PageBreak())
            
            # Build PDF
            doc.build(story)
            
            # Get PDF bytes
            pdf_bytes = buffer.getvalue()
            buffer.close()
            
            return pdf_bytes
            
        except Exception as e:
            logger.error(f"Error creating requirements PDF: {e}")
            raise
    
    def extract_pages_from_original(self, original_pdf_path, page_numbers):
        """Extract specific pages from the original PDF."""
        try:
            # Read the original PDF
            with open(original_pdf_path, 'rb') as file:
                reader = PdfReader(file)
                writer = PdfWriter()
                
                # Add specified pages
                for page_num in sorted(page_numbers):
                    # Convert to 0-based index
                    page_index = page_num - 1
                    if 0 <= page_index < len(reader.pages):
                        writer.add_page(reader.pages[page_index])
                
                # Create output buffer
                output_buffer = BytesIO()
                writer.write(output_buffer)
                
                # Get PDF bytes
                pdf_bytes = output_buffer.getvalue()
                output_buffer.close()
                
                return pdf_bytes
                
        except Exception as e:
            logger.error(f"Error extracting pages from original PDF: {e}")
            raise
    
    def save_pdf_to_file(self, pdf_bytes, filename):
        """Save PDF bytes to a file with enhanced error handling."""
        try:
            # Ensure uploads directory exists
            uploads_dir = 'uploads'
            if not os.path.exists(uploads_dir):
                os.makedirs(uploads_dir)
            
            # Sanitize filename for security
            safe_filename = secure_filename(filename)
            filepath = os.path.join(uploads_dir, safe_filename)
            
            # Write PDF bytes
            with open(filepath, 'wb') as f:
                f.write(pdf_bytes)
                
            logger.info(f"Successfully saved PDF: {safe_filename} ({len(pdf_bytes)} bytes)")
            return filepath
        except Exception as e:
            logger.error(f"Error saving PDF to file: {e}")
            raise

def secure_filename(filename):
    """Secure filename by removing dangerous characters."""
    import re
    # Remove any path separators and dangerous characters
    filename = re.sub(r'[^\w\s-.]', '', filename)
    # Replace spaces with underscores
    filename = re.sub(r'\s+', '_', filename)
    # Limit length
    if len(filename) > 255:
        name, ext = os.path.splitext(filename)
        filename = name[:250] + ext
    return filename

# Global instance
pdf_generator = PDFGenerator()

def create_requirements_pdf(document_sections, original_filename):
    """Create a PDF containing lender requirement pages."""
    return pdf_generator.create_requirements_pdf(document_sections, original_filename)

def extract_pages_from_pdf(original_pdf_path, page_numbers):
    """Extract specific pages from original PDF."""
    return pdf_generator.extract_pages_from_original(original_pdf_path, page_numbers)

def save_pdf_file(pdf_bytes, filename):
    """Save PDF bytes to file."""
    return pdf_generator.save_pdf_to_file(pdf_bytes, filename)