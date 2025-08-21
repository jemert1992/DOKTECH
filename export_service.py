"""
Export Service for Document Sections and Requirements
Provides multiple export formats for organized document sections.
"""

import json
import csv
import io
import logging
from datetime import datetime
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_CENTER

logger = logging.getLogger(__name__)

class DocumentExporter:
    """Handles exporting document sections in various formats."""
    
    def __init__(self):
        self.styles = getSampleStyleSheet()
        self._setup_custom_styles()
    
    def _setup_custom_styles(self):
        """Setup custom styles for PDF export."""
        self.styles.add(ParagraphStyle(
            name='SectionTitle',
            parent=self.styles['Heading2'],
            fontSize=14,
            spaceAfter=12,
            textColor=colors.HexColor('#2c3e50')
        ))
        
        self.styles.add(ParagraphStyle(
            name='RequirementText',
            parent=self.styles['Normal'],
            fontSize=10,
            spaceAfter=8,
            leftIndent=20
        ))
        
        self.styles.add(ParagraphStyle(
            name='DocumentHeader',
            parent=self.styles['Title'],
            fontSize=16,
            alignment=TA_CENTER,
            spaceAfter=20
        ))

    def export_sections_to_pdf(self, sections, document_name, export_type="sections"):
        """
        Export document sections to PDF format.
        
        Args:
            sections: List of sections/requirements to export
            document_name: Original document name
            export_type: Type of export ("sections", "requirements", "combined")
        
        Returns:
            bytes: PDF file content
        """
        try:
            buffer = io.BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=1*inch)
            story = []
            
            # Title page
            title = f"Document Export: {document_name}"
            story.append(Paragraph(title, self.styles['DocumentHeader']))
            story.append(Spacer(1, 0.25*inch))
            
            # Export metadata
            export_info = [
                ["Export Type:", export_type.title()],
                ["Generated:", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
                ["Total Items:", str(len(sections))],
                ["Source Document:", document_name]
            ]
            
            info_table = Table(export_info, colWidths=[1.5*inch, 4*inch])
            info_table.setStyle(TableStyle([
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 10),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ]))
            story.append(info_table)
            story.append(Spacer(1, 0.5*inch))
            
            # Content sections
            if export_type == "requirements":
                self._add_requirements_to_story(story, sections)
            elif export_type == "sections":
                self._add_sections_to_story(story, sections)
            else:  # combined
                self._add_combined_to_story(story, sections)
            
            doc.build(story)
            pdf_content = buffer.getvalue()
            buffer.close()
            
            return pdf_content
            
        except Exception as e:
            logger.error(f"PDF export error: {e}")
            raise
    
    def _add_requirements_to_story(self, story, requirements):
        """Add requirements content to PDF story."""
        story.append(Paragraph("Lender Requirements", self.styles['SectionTitle']))
        story.append(Spacer(1, 0.2*inch))
        
        for i, req in enumerate(requirements, 1):
            # Requirement header
            req_title = f"Requirement {i}"
            if hasattr(req, 'requirement_text'):
                req_content = req.requirement_text
                pages = getattr(req, 'pages_found', 'Unknown')
            else:
                # Handle dict format from extraction
                req_content = req.get('requirement', req.get('text', 'No content'))
                pages = ', '.join(map(str, req.get('pages', []))) or 'Unknown'
            
            story.append(Paragraph(req_title, self.styles['Heading3']))
            story.append(Paragraph(f"<b>Pages:</b> {pages}", self.styles['Normal']))
            story.append(Spacer(1, 0.1*inch))
            story.append(Paragraph(req_content, self.styles['RequirementText']))
            story.append(Spacer(1, 0.25*inch))
    
    def _add_sections_to_story(self, story, sections):
        """Add document sections content to PDF story."""
        story.append(Paragraph("Document Sections", self.styles['SectionTitle']))
        story.append(Spacer(1, 0.2*inch))
        
        for section in sections:
            # Section header
            title = getattr(section, 'title', 'Untitled Section')
            section_type = getattr(section, 'section_type', 'General')
            
            story.append(Paragraph(title, self.styles['Heading3']))
            story.append(Paragraph(f"<b>Type:</b> {section_type}", self.styles['Normal']))
            story.append(Spacer(1, 0.1*inch))
            
            # Section content
            content = getattr(section, 'content', 'No content available')
            story.append(Paragraph(content, self.styles['RequirementText']))
            story.append(Spacer(1, 0.25*inch))
    
    def _add_combined_to_story(self, story, data):
        """Add combined sections and requirements to PDF story."""
        if 'sections' in data:
            self._add_sections_to_story(story, data['sections'])
            story.append(Spacer(1, 0.5*inch))
        
        if 'requirements' in data:
            self._add_requirements_to_story(story, data['requirements'])

    def export_sections_to_csv(self, sections, export_type="sections"):
        """
        Export sections to CSV format.
        
        Args:
            sections: List of sections/requirements to export
            export_type: Type of export ("sections", "requirements")
        
        Returns:
            str: CSV content as string
        """
        try:
            output = io.StringIO()
            
            if export_type == "requirements":
                writer = csv.writer(output)
                writer.writerow(['Requirement #', 'Content', 'Pages', 'Type'])
                
                for i, req in enumerate(sections, 1):
                    if hasattr(req, 'requirement_text'):
                        content = req.requirement_text
                        pages = getattr(req, 'pages_found', 'Unknown')
                        req_type = getattr(req, 'requirement_type', 'General')
                    else:
                        content = req.get('requirement', req.get('text', ''))
                        pages = ', '.join(map(str, req.get('pages', [])))
                        req_type = req.get('type', 'General')
                    
                    writer.writerow([i, content, pages, req_type])
            
            else:  # sections
                writer = csv.writer(output)
                writer.writerow(['Section Title', 'Content', 'Type', 'Created Date'])
                
                for section in sections:
                    title = getattr(section, 'title', 'Untitled')
                    content = getattr(section, 'content', '')
                    section_type = getattr(section, 'section_type', 'General')
                    created_date = getattr(section, 'created_date', datetime.now()).strftime('%Y-%m-%d %H:%M')
                    
                    writer.writerow([title, content, section_type, created_date])
            
            csv_content = output.getvalue()
            output.close()
            return csv_content
            
        except Exception as e:
            logger.error(f"CSV export error: {e}")
            raise

    def export_sections_to_json(self, sections, document_info, export_type="sections"):
        """
        Export sections to JSON format.
        
        Args:
            sections: List of sections/requirements to export
            document_info: Document metadata
            export_type: Type of export ("sections", "requirements", "combined")
        
        Returns:
            str: JSON content as string
        """
        try:
            export_data = {
                'export_metadata': {
                    'export_type': export_type,
                    'generated_at': datetime.now().isoformat(),
                    'document_name': document_info.get('name', 'Unknown'),
                    'document_id': document_info.get('id'),
                    'total_items': len(sections)
                }
            }
            
            if export_type == "requirements":
                export_data['requirements'] = []
                for i, req in enumerate(sections, 1):
                    if hasattr(req, 'requirement_text'):
                        req_data = {
                            'id': i,
                            'content': req.requirement_text,
                            'pages': getattr(req, 'pages_found', 'Unknown'),
                            'type': getattr(req, 'requirement_type', 'General'),
                            'created_at': getattr(req, 'created_date', datetime.now()).isoformat()
                        }
                    else:
                        req_data = {
                            'id': i,
                            'content': req.get('requirement', req.get('text', '')),
                            'pages': req.get('pages', []),
                            'type': req.get('type', 'General')
                        }
                    export_data['requirements'].append(req_data)
            
            else:  # sections
                export_data['sections'] = []
                for section in sections:
                    section_data = {
                        'title': getattr(section, 'title', 'Untitled'),
                        'content': getattr(section, 'content', ''),
                        'type': getattr(section, 'section_type', 'General'),
                        'created_at': getattr(section, 'created_date', datetime.now()).isoformat()
                    }
                    export_data['sections'].append(section_data)
            
            return json.dumps(export_data, indent=2)
            
        except Exception as e:
            logger.error(f"JSON export error: {e}")
            raise

    def get_export_filename(self, document_name, export_type, file_format):
        """Generate appropriate filename for export."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = document_name.replace('.pdf', '').replace(' ', '_')
        return f"{base_name}_{export_type}_{timestamp}.{file_format}"

# Global exporter instance
exporter = DocumentExporter()