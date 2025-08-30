import os
import logging
from typing import Dict, List, Any, Optional
from google.cloud import documentai
from google.api_core.client_options import ClientOptions
import json

logger = logging.getLogger(__name__)

class DocumentAIService:
    """
    Enterprise-grade Document AI integration for financial document processing
    Specialized processors for bank statements, invoices, and financial forms
    """
    
    def __init__(self):
        self.api_key = os.environ.get("GOOGLE_CLOUD_API_KEY")
        self.project_id = "doktech-financial-ai"  # Default project ID
        self.location = "us"  # Document AI location
        
        # Configure client with API key authentication
        client_options = ClientOptions(
            api_endpoint=f"{self.location}-documentai.googleapis.com",
            api_key=self.api_key
        )
        
        try:
            self.client = documentai.DocumentProcessorServiceClient(
                client_options=client_options
            )
            logger.info("✅ Document AI client initialized successfully")
        except Exception as e:
            logger.error(f"❌ Failed to initialize Document AI client: {e}")
            self.client = None
    
    def process_bank_statement(self, file_path: str, mime_type: str = "application/pdf") -> Dict[str, Any]:
        """
        Process bank statements using Document AI's specialized bank statement processor
        Returns structured financial data with high accuracy
        """
        try:
            if not self.client:
                return self._fallback_response("Document AI client not available")
            
            # Bank Statement Processor (pretrained)
            processor_name = f"projects/{self.project_id}/locations/{self.location}/processors/bank-statement-processor"
            
            with open(file_path, "rb") as f:
                document_content = f.read()
            
            # Configure the request
            raw_document = documentai.RawDocument(
                content=document_content,
                mime_type=mime_type
            )
            
            request = documentai.ProcessRequest(
                name=processor_name,
                raw_document=raw_document
            )
            
            # Process the document
            result = self.client.process_document(request=request)
            document = result.document
            
            # Extract structured financial data
            extracted_data = self._extract_bank_statement_data(document)
            
            logger.info(f"✅ Document AI bank statement processing successful: {len(extracted_data.get('transactions', []))} transactions found")
            
            return {
                "success": True,
                "processor_type": "bank_statement",
                "extracted_data": extracted_data,
                "raw_text": document.text,
                "character_count": len(document.text),
                "processing_method": "document_ai_bank_statement"
            }
            
        except Exception as e:
            logger.error(f"❌ Document AI bank statement processing failed: {e}")
            return self._fallback_response(f"Document AI processing failed: {e}")
    
    def process_financial_form(self, file_path: str, form_type: str = "general") -> Dict[str, Any]:
        """
        Process financial forms and documents using Document AI Form Parser
        Handles loan applications, financial statements, tax documents
        """
        try:
            if not self.client:
                return self._fallback_response("Document AI client not available")
            
            # Form Parser (general financial documents)
            processor_name = f"projects/{self.project_id}/locations/{self.location}/processors/form-parser"
            
            with open(file_path, "rb") as f:
                document_content = f.read()
            
            raw_document = documentai.RawDocument(
                content=document_content,
                mime_type="application/pdf"
            )
            
            request = documentai.ProcessRequest(
                name=processor_name,
                raw_document=raw_document
            )
            
            result = self.client.process_document(request=request)
            document = result.document
            
            # Extract form fields and key-value pairs
            extracted_data = self._extract_form_data(document)
            
            logger.info(f"✅ Document AI form processing successful: {len(extracted_data.get('form_fields', []))} fields extracted")
            
            return {
                "success": True,
                "processor_type": "financial_form",
                "extracted_data": extracted_data,
                "raw_text": document.text,
                "character_count": len(document.text),
                "processing_method": "document_ai_form_parser"
            }
            
        except Exception as e:
            logger.error(f"❌ Document AI form processing failed: {e}")
            return self._fallback_response(f"Form processing failed: {e}")
    
    def classify_document(self, file_path: str) -> Dict[str, Any]:
        """
        Classify financial documents using Document AI
        Determines document type for routing to appropriate processors
        """
        try:
            if not self.client:
                return {"document_type": "unknown", "confidence": 0.0}
            
            # Use OCR processor for classification
            processor_name = f"projects/{self.project_id}/locations/{self.location}/processors/ocr"
            
            with open(file_path, "rb") as f:
                document_content = f.read()
            
            raw_document = documentai.RawDocument(
                content=document_content,
                mime_type="application/pdf"
            )
            
            request = documentai.ProcessRequest(
                name=processor_name,
                raw_document=raw_document
            )
            
            result = self.client.process_document(request=request)
            document = result.document
            
            # Analyze text to classify document type
            classification = self._classify_document_type(document.text)
            
            return classification
            
        except Exception as e:
            logger.error(f"❌ Document classification failed: {e}")
            return {"document_type": "unknown", "confidence": 0.0, "error": str(e)}
    
    def _extract_bank_statement_data(self, document: documentai.Document) -> Dict[str, Any]:
        """Extract structured data from bank statement processing result"""
        data = {
            "account_info": {},
            "transactions": [],
            "balances": {},
            "statement_period": {},
            "bank_info": {}
        }
        
        # Extract entities (structured fields)
        for entity in document.entities:
            entity_type = entity.type_
            entity_value = entity.mention_text
            confidence = entity.confidence
            
            if entity_type in ["account_number", "routing_number", "account_type"]:
                data["account_info"][entity_type] = {
                    "value": entity_value,
                    "confidence": confidence
                }
            elif entity_type in ["opening_balance", "closing_balance"]:
                data["balances"][entity_type] = {
                    "value": entity_value,
                    "confidence": confidence
                }
            elif entity_type in ["statement_start_date", "statement_end_date"]:
                data["statement_period"][entity_type] = {
                    "value": entity_value,
                    "confidence": confidence
                }
            elif entity_type.startswith("transaction_"):
                # Group transaction fields
                if "current_transaction" not in data:
                    data["current_transaction"] = {}
                data["current_transaction"][entity_type] = {
                    "value": entity_value,
                    "confidence": confidence
                }
        
        # Extract tables (transaction lists)
        for table in document.pages[0].tables if document.pages else []:
            transactions = self._extract_transaction_table(table)
            data["transactions"].extend(transactions)
        
        return data
    
    def _extract_form_data(self, document: documentai.Document) -> Dict[str, Any]:
        """Extract structured data from form processing result"""
        data = {
            "form_fields": [],
            "key_value_pairs": {},
            "tables": []
        }
        
        # Extract form fields
        for page in document.pages:
            for form_field in page.form_fields:
                field_name = self._get_text(form_field.field_name, document.text)
                field_value = self._get_text(form_field.field_value, document.text)
                
                data["form_fields"].append({
                    "name": field_name,
                    "value": field_value,
                    "confidence": form_field.field_name.confidence
                })
                
                data["key_value_pairs"][field_name] = field_value
        
        return data
    
    def _extract_transaction_table(self, table) -> List[Dict[str, Any]]:
        """Extract transactions from table structure"""
        transactions = []
        headers = []
        
        # Get table headers from first row
        if table.header_rows:
            for cell in table.header_rows[0].cells:
                headers.append(self._get_cell_text(cell))
        
        # Extract transaction data from body rows
        for row in table.body_rows:
            transaction = {}
            for i, cell in enumerate(row.cells):
                header = headers[i] if i < len(headers) else f"column_{i}"
                transaction[header] = self._get_cell_text(cell)
            
            if transaction:  # Only add non-empty transactions
                transactions.append(transaction)
        
        return transactions
    
    def _get_text(self, text_anchor, full_text: str) -> str:
        """Extract text from text anchor"""
        if not text_anchor or not text_anchor.text_segments:
            return ""
        
        text_segments = []
        for segment in text_anchor.text_segments:
            start_index = int(segment.start_index) if segment.start_index else 0
            end_index = int(segment.end_index) if segment.end_index else len(full_text)
            text_segments.append(full_text[start_index:end_index])
        
        return "".join(text_segments).strip()
    
    def _get_cell_text(self, cell) -> str:
        """Extract text from table cell"""
        if not cell.layout or not cell.layout.text_anchor:
            return ""
        
        # This would need the document text context
        return ""  # Simplified for now
    
    def _classify_document_type(self, text: str) -> Dict[str, Any]:
        """Classify document type based on content analysis"""
        text_lower = text.lower()
        
        # Bank statement indicators
        bank_indicators = ["account summary", "statement period", "beginning balance", "ending balance", "transaction history"]
        bank_score = sum(1 for indicator in bank_indicators if indicator in text_lower)
        
        # Invoice indicators  
        invoice_indicators = ["invoice", "bill to", "invoice number", "due date", "amount due"]
        invoice_score = sum(1 for indicator in invoice_indicators if indicator in text_lower)
        
        # Tax document indicators
        tax_indicators = ["form 1040", "w-2", "1099", "tax return", "irs"]
        tax_score = sum(1 for indicator in tax_indicators if indicator in text_lower)
        
        # Determine document type
        scores = {
            "bank_statement": bank_score,
            "invoice": invoice_score, 
            "tax_document": tax_score
        }
        
        document_type = max(scores.keys(), key=lambda k: scores[k])
        confidence = scores[document_type] / 5.0  # Normalize to 0-1
        
        return {
            "document_type": document_type if confidence > 0.2 else "unknown",
            "confidence": min(confidence, 1.0),
            "scores": scores
        }
    
    def _fallback_response(self, error_msg: str) -> Dict[str, Any]:
        """Return fallback response when Document AI fails"""
        return {
            "success": False,
            "error": error_msg,
            "extracted_data": {},
            "raw_text": "",
            "character_count": 0,
            "processing_method": "document_ai_failed"
        }

# Global instance for use across the application
document_ai_service = DocumentAIService()