"""
Professional Financial Analysis Report Generator
Creates comprehensive PDF reports for SBA/MCA lending analysis
"""

import io
import json
import logging
from datetime import datetime
from typing import List, Dict, Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.platypus import Image as ReportLabImage
from reportlab.graphics.shapes import Drawing
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

logger = logging.getLogger(__name__)

def generate_financial_analysis_pdf(documents: List, batch_id: str) -> io.BytesIO:
    """
    Generate comprehensive financial analysis report
    """
    try:
        # Create PDF buffer
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.5*inch)
        
        # Collect all content
        story = []
        styles = getSampleStyleSheet()
        
        # Custom styles
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Title'],
            fontSize=24,
            spaceAfter=30,
            textColor=colors.darkblue,
            alignment=TA_CENTER
        )
        
        heading_style = ParagraphStyle(
            'CustomHeading',
            parent=styles['Heading1'],
            fontSize=16,
            spaceAfter=12,
            textColor=colors.darkblue,
            borderColor=colors.lightgrey,
            borderWidth=1,
            borderPadding=8
        )
        
        # Generate report content
        story.extend(_generate_cover_page(batch_id, documents, title_style, styles))
        story.append(PageBreak())
        
        story.extend(_generate_executive_summary(documents, heading_style, styles))
        story.append(PageBreak())
        
        story.extend(_generate_financial_analysis_section(documents, heading_style, styles))
        story.append(PageBreak())
        
        story.extend(_generate_document_breakdown(documents, heading_style, styles))
        story.append(PageBreak())
        
        story.extend(_generate_recommendations_section(documents, heading_style, styles))
        
        # Build PDF
        doc.build(story)
        buffer.seek(0)
        
        logger.info(f"Generated comprehensive financial report for batch {batch_id}")
        return buffer
        
    except Exception as e:
        logger.error(f"Error generating PDF report: {e}")
        raise

def _generate_cover_page(batch_id: str, documents: List, title_style, styles) -> List:
    """Generate professional cover page"""
    content = []
    
    # Title
    content.append(Paragraph("COMPREHENSIVE FINANCIAL ANALYSIS REPORT", title_style))
    content.append(Spacer(1, 0.5*inch))
    
    # Batch info
    batch_info = f"""
    <b>Batch ID:</b> {batch_id[:16]}...<br/>
    <b>Report Date:</b> {datetime.now().strftime('%B %d, %Y')}<br/>
    <b>Documents Analyzed:</b> {len(documents)}<br/>
    <b>Analysis Type:</b> SBA & MCA Lending Intelligence
    """
    content.append(Paragraph(batch_info, styles['Normal']))
    content.append(Spacer(1, 1*inch))
    
    # Document list
    content.append(Paragraph("<b>Documents Included:</b>", styles['Heading2']))
    for i, doc in enumerate(documents, 1):
        doc_info = f"{i}. {doc.original_filename}"
        content.append(Paragraph(doc_info, styles['Normal']))
    
    content.append(Spacer(1, 1*inch))
    
    # Disclaimer
    disclaimer = """
    <b>CONFIDENTIAL FINANCIAL ANALYSIS</b><br/>
    This report contains confidential financial information and proprietary analysis. 
    The findings and recommendations are based on automated analysis of provided documents 
    and should be reviewed by qualified underwriting professionals before making lending decisions.
    """
    content.append(Paragraph(disclaimer, styles['Normal']))
    
    return content

def _generate_executive_summary(documents: List, heading_style, styles) -> List:
    """Generate executive summary with key insights"""
    content = []
    content.append(Paragraph("EXECUTIVE SUMMARY", heading_style))
    
    # Compile financial data
    total_docs = len(documents)
    docs_with_analysis = 0
    total_revenue = 0
    total_mcas = 0
    high_risk_docs = 0
    
    lending_recommendations = {'sba': 0, 'mca': 0, 'unknown': 0}
    
    for doc in documents:
        if doc.financial_analysis_result:
            docs_with_analysis += 1
            try:
                analysis = json.loads(doc.financial_analysis_result)
                
                # Revenue data
                revenue_data = analysis.get('revenue_analysis', {})
                total_revenue += revenue_data.get('true_revenue', 0)
                
                # MCA detection
                mca_data = analysis.get('cash_advance_detection', {})
                total_mcas += len(mca_data.get('detected_mcas', []))
                
                # Risk assessment
                health_data = analysis.get('financial_health', {})
                if health_data.get('risk_level') in ['high', 'critical']:
                    high_risk_docs += 1
                
                # Lending recommendations
                lending_type = analysis.get('lending_type_recommendation', 'unknown')
                lending_recommendations[lending_type] = lending_recommendations.get(lending_type, 0) + 1
                
            except:
                pass
    
    # Summary statistics
    summary_data = [
        ['Total Documents Analyzed', str(total_docs)],
        ['Documents with Financial Analysis', str(docs_with_analysis)],
        ['Combined True Revenue', f'${total_revenue:,.2f}'],
        ['Existing Cash Advances Detected', str(total_mcas)],
        ['High Risk Documents', str(high_risk_docs)],
        ['SBA Recommended', str(lending_recommendations.get('sba', 0))],
        ['MCA Recommended', str(lending_recommendations.get('mca', 0))],
    ]
    
    summary_table = Table(summary_data, colWidths=[3*inch, 2*inch])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.darkblue),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 12),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    
    content.append(summary_table)
    content.append(Spacer(1, 0.3*inch))
    
    # Key findings
    content.append(Paragraph("<b>Key Financial Insights:</b>", styles['Heading3']))
    
    findings = []
    if docs_with_analysis > 0:
        avg_revenue = total_revenue / docs_with_analysis if docs_with_analysis else 0
        findings.append(f"• Average true revenue per document: ${avg_revenue:,.2f}")
        
        if total_mcas > 0:
            findings.append(f"• {total_mcas} existing MCA obligations detected across portfolio")
        else:
            findings.append("• No existing cash advance stacking detected")
            
        if high_risk_docs > 0:
            findings.append(f"• {high_risk_docs} documents flagged as high risk requiring careful review")
        else:
            findings.append("• No critical risk flags identified in financial analysis")
            
        sba_count = lending_recommendations.get('sba', 0)
        mca_count = lending_recommendations.get('mca', 0)
        
        if sba_count > mca_count:
            findings.append(f"• Portfolio shows strong SBA lending characteristics ({sba_count} documents)")
        elif mca_count > sba_count:
            findings.append(f"• Portfolio suited for MCA products ({mca_count} documents)")
        else:
            findings.append("• Mixed lending recommendations require individual document review")
    else:
        findings.append("• Financial analysis pending - comprehensive insights will be available upon completion")
    
    for finding in findings:
        content.append(Paragraph(finding, styles['Normal']))
    
    return content

def _generate_financial_analysis_section(documents: List, heading_style, styles) -> List:
    """Generate detailed financial analysis section"""
    content = []
    content.append(Paragraph("DETAILED FINANCIAL ANALYSIS", heading_style))
    
    for doc in documents:
        if not doc.financial_analysis_result:
            continue
            
        try:
            analysis = json.loads(doc.financial_analysis_result)
            
            # Document header
            content.append(Paragraph(f"<b>{doc.original_filename}</b>", styles['Heading3']))
            
            # Analysis table
            revenue_data = analysis.get('revenue_analysis', {})
            mca_data = analysis.get('cash_advance_detection', {})
            health_data = analysis.get('financial_health', {})
            
            analysis_table_data = [
                ['Metric', 'Value', 'Assessment'],
                ['Lending Recommendation', analysis.get('lending_type_recommendation', 'N/A').upper(), ''],
                ['True Revenue', f"${revenue_data.get('true_revenue', 0):,.2f}", f"{revenue_data.get('revenue_percentage', 0):.1f}% of deposits"],
                ['Monthly Revenue', f"${revenue_data.get('monthly_true_revenue', 0):,.2f}", ''],
                ['Revenue Consistency', f"{revenue_data.get('revenue_consistency_score', 0):.1%}", 'Higher is better'],
                ['Existing MCAs', str(len(mca_data.get('detected_mcas', []))), ''],
                ['Daily Remittance', f"${mca_data.get('total_daily_remittance', 0):.2f}", ''],
                ['Risk Level', health_data.get('risk_level', 'unknown').upper(), ''],
                ['Average Balance', f"${health_data.get('average_daily_balance', 0):,.2f}", ''],
                ['NSF Incidents', str(health_data.get('nsf_incidents', 0)), ''],
                ['Confidence Score', f"{analysis.get('confidence_score', 0):.1%}", 'Analysis reliability']
            ]
            
            analysis_table = Table(analysis_table_data, colWidths=[2*inch, 1.5*inch, 2*inch])
            analysis_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.darkblue),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 10),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ]))
            
            content.append(analysis_table)
            content.append(Spacer(1, 0.2*inch))
            
            # Red flags
            red_flags = analysis.get('red_flags', [])
            if red_flags:
                content.append(Paragraph("<b>Red Flags:</b>", styles['Heading4']))
                for flag in red_flags[:5]:  # Limit to top 5
                    content.append(Paragraph(f"⚠️ {flag}", styles['Normal']))
                content.append(Spacer(1, 0.1*inch))
            
            # Underwriting recommendation
            recommendation = analysis.get('underwriting_recommendation', '')
            if recommendation:
                content.append(Paragraph("<b>Underwriting Recommendation:</b>", styles['Heading4']))
                content.append(Paragraph(recommendation, styles['Normal']))
            
            content.append(Spacer(1, 0.3*inch))
            
        except Exception as e:
            logger.warning(f"Error processing financial analysis for {doc.original_filename}: {e}")
            continue
    
    return content

def _generate_document_breakdown(documents: List, heading_style, styles) -> List:
    """Generate individual document breakdown"""
    content = []
    content.append(Paragraph("DOCUMENT BREAKDOWN", heading_style))
    
    # Summary table
    doc_data = [['Document Name', 'Type', 'Status', 'Pages', 'Upload Date']]
    
    for doc in documents:
        doc_data.append([
            doc.original_filename[:30] + '...' if len(doc.original_filename) > 30 else doc.original_filename,
            doc.document_type or 'Auto-detected',
            'Processed' if doc.processed else 'Processing',
            str(doc.page_count) if doc.page_count else 'N/A',
            doc.upload_date.strftime('%m/%d/%Y') if doc.upload_date else 'N/A'
        ])
    
    doc_table = Table(doc_data, colWidths=[2.5*inch, 1*inch, 1*inch, 0.7*inch, 1*inch])
    doc_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.darkblue),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    
    content.append(doc_table)
    content.append(Spacer(1, 0.3*inch))
    
    # Processing notes
    content.append(Paragraph("<b>Processing Notes:</b>", styles['Heading3']))
    
    for doc in documents:
        if doc.processing_notes:
            content.append(Paragraph(f"<b>{doc.original_filename}:</b> {doc.processing_notes}", styles['Normal']))
    
    return content

def _generate_recommendations_section(documents: List, heading_style, styles) -> List:
    """Generate final recommendations section"""
    content = []
    content.append(Paragraph("LENDING RECOMMENDATIONS", heading_style))
    
    # Analyze overall portfolio
    sba_candidates = []
    mca_candidates = []
    high_risk = []
    
    for doc in documents:
        if doc.financial_analysis_result:
            try:
                analysis = json.loads(doc.financial_analysis_result)
                lending_type = analysis.get('lending_type_recommendation', '')
                risk_level = analysis.get('financial_health', {}).get('risk_level', '')
                
                if lending_type == 'sba':
                    sba_candidates.append(doc.original_filename)
                elif lending_type == 'mca':
                    mca_candidates.append(doc.original_filename)
                
                if risk_level in ['high', 'critical']:
                    high_risk.append(doc.original_filename)
                    
            except:
                continue
    
    # SBA Recommendations
    if sba_candidates:
        content.append(Paragraph("<b>SBA Lending Candidates:</b>", styles['Heading3']))
        content.append(Paragraph(f"The following {len(sba_candidates)} documents show characteristics suitable for SBA lending:", styles['Normal']))
        for candidate in sba_candidates:
            content.append(Paragraph(f"• {candidate}", styles['Normal']))
        content.append(Spacer(1, 0.2*inch))
    
    # MCA Recommendations  
    if mca_candidates:
        content.append(Paragraph("<b>MCA Candidates:</b>", styles['Heading3']))
        content.append(Paragraph(f"The following {len(mca_candidates)} documents are suitable for MCA products:", styles['Normal']))
        for candidate in mca_candidates:
            content.append(Paragraph(f"• {candidate}", styles['Normal']))
        content.append(Spacer(1, 0.2*inch))
    
    # High Risk Items
    if high_risk:
        content.append(Paragraph("<b>High Risk Items Requiring Review:</b>", styles['Heading3']))
        content.append(Paragraph(f"The following {len(high_risk)} documents require careful underwriter review:", styles['Normal']))
        for risk_item in high_risk:
            content.append(Paragraph(f"⚠️ {risk_item}", styles['Normal']))
        content.append(Spacer(1, 0.2*inch))
    
    # Final recommendations
    content.append(Paragraph("<b>Overall Portfolio Assessment:</b>", styles['Heading3']))
    
    total_analyzed = len([d for d in documents if d.financial_analysis_result])
    
    if total_analyzed == 0:
        content.append(Paragraph("Comprehensive financial analysis is still processing. Please generate report again once analysis is complete.", styles['Normal']))
    else:
        portfolio_text = f"""
        Based on analysis of {total_analyzed} documents with financial intelligence:
        
        • {len(sba_candidates)} documents suitable for SBA lending products
        • {len(mca_candidates)} documents appropriate for MCA/merchant cash advance
        • {len(high_risk)} documents requiring additional underwriter review
        
        This automated analysis provides initial screening insights. All lending decisions should be reviewed 
        by qualified underwriting professionals and verified against current lending policies.
        """
        content.append(Paragraph(portfolio_text, styles['Normal']))
    
    # Footer
    content.append(Spacer(1, 0.5*inch))
    footer_text = f"""
    <b>Report Generated:</b> {datetime.now().strftime('%B %d, %Y at %I:%M %p')}<br/>
    <b>System:</b> DokTech Financial Intelligence Platform<br/>
    <b>Analysis Version:</b> SBA/MCA Comprehensive v2.0
    """
    content.append(Paragraph(footer_text, styles['Normal']))
    
    return content