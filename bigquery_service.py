import os
import logging
from typing import Dict, List, Any, Optional
from google.cloud import bigquery
from google.api_core.client_options import ClientOptions
from datetime import datetime, timedelta
import json

logger = logging.getLogger(__name__)

class BigQueryService:
    """
    Enterprise-grade BigQuery integration for advanced financial analytics
    Provides data warehousing, complex queries, and financial insights
    """
    
    def __init__(self):
        self.api_key = os.environ.get("GOOGLE_CLOUD_API_KEY")
        self.project_id = "doktech-financial-analytics"
        self.dataset_id = "financial_data"
        
        # Configure client with API key authentication only
        if not self.api_key:
            logger.error("❌ GOOGLE_CLOUD_API_KEY environment variable not set")
            self.client = None
            return
            
        try:
            # Use API key authentication only - disable default credentials
            os.environ['GOOGLE_APPLICATION_CREDENTIALS'] = ''
            client_options = ClientOptions(api_key=self.api_key)
            
            self.client = bigquery.Client(
                project=self.project_id,
                client_options=client_options
            )
            logger.info("✅ BigQuery client initialized successfully")
            self._ensure_dataset_exists()
        except Exception as e:
            logger.error(f"❌ Failed to initialize BigQuery client: {e}")
            self.client = None
    
    def _ensure_dataset_exists(self):
        """Ensure the financial analytics dataset exists"""
        try:
            dataset_ref = self.client.dataset(self.dataset_id)
            dataset = bigquery.Dataset(dataset_ref)
            dataset.location = "US"
            dataset.description = "Financial document analytics and transaction data"
            
            self.client.create_dataset(dataset, exists_ok=True)
            logger.info(f"✅ Dataset {self.dataset_id} ready")
        except Exception as e:
            logger.error(f"❌ Dataset creation failed: {e}")
    
    def store_document_analytics(self, document_id: str, user_id: str, analytics_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Store comprehensive document analytics in BigQuery
        Enables advanced reporting and trend analysis
        """
        try:
            if not self.client:
                return self._fallback_response("BigQuery client not available")
            
            table_id = f"{self.project_id}.{self.dataset_id}.document_analytics"
            
            # Prepare analytics record
            row = {
                "document_id": document_id,
                "user_id": user_id,
                "processed_timestamp": datetime.utcnow().isoformat(),
                "character_count": analytics_data.get("character_count", 0),
                "page_count": analytics_data.get("page_count", 0),
                "processing_time_seconds": analytics_data.get("processing_time", 0),
                "confidence_score": analytics_data.get("confidence_score", 0.0),
                "document_type": analytics_data.get("document_type", "unknown"),
                "extracted_entities": json.dumps(analytics_data.get("entities", [])),
                "financial_metrics": json.dumps(analytics_data.get("financial_metrics", {})),
                "risk_scores": json.dumps(analytics_data.get("risk_scores", {})),
                "file_size_bytes": analytics_data.get("file_size", 0),
                "ocr_method": analytics_data.get("ocr_method", "unknown")
            }
            
            # Insert row
            errors = self.client.insert_rows_json(table_id, [row])
            
            if errors:
                logger.error(f"❌ BigQuery insert errors: {errors}")
                return self._fallback_response(f"Insert failed: {errors}")
            
            logger.info(f"✅ Document analytics stored for document {document_id}")
            
            return {
                "success": True,
                "document_id": document_id,
                "table_id": table_id,
                "timestamp": row["processed_timestamp"]
            }
            
        except Exception as e:
            logger.error(f"❌ Document analytics storage failed: {e}")
            return self._fallback_response(f"Analytics storage failed: {e}")
    
    def store_financial_transactions(self, document_id: str, user_id: str, transactions: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Store extracted financial transactions for advanced analysis
        Enables cash flow analysis and pattern detection
        """
        try:
            if not self.client:
                return self._fallback_response("BigQuery client not available")
            
            table_id = f"{self.project_id}.{self.dataset_id}.financial_transactions"
            
            rows = []
            for i, transaction in enumerate(transactions):
                row = {
                    "transaction_id": f"{document_id}_{i}",
                    "document_id": document_id,
                    "user_id": user_id,
                    "extracted_timestamp": datetime.utcnow().isoformat(),
                    "transaction_date": transaction.get("date", ""),
                    "description": transaction.get("description", ""),
                    "amount": self._parse_amount(transaction.get("amount", "0")),
                    "transaction_type": transaction.get("type", "unknown"),
                    "category": transaction.get("category", "unknown"),
                    "balance": self._parse_amount(transaction.get("balance", "0")),
                    "confidence_score": transaction.get("confidence", 0.0),
                    "raw_text": transaction.get("raw_text", "")
                }
                rows.append(row)
            
            if not rows:
                return {"success": True, "message": "No transactions to store"}
            
            # Insert transactions
            errors = self.client.insert_rows_json(table_id, rows)
            
            if errors:
                logger.error(f"❌ BigQuery transaction insert errors: {errors}")
                return self._fallback_response(f"Transaction insert failed: {errors}")
            
            logger.info(f"✅ {len(rows)} transactions stored for document {document_id}")
            
            return {
                "success": True,
                "document_id": document_id,
                "transaction_count": len(rows),
                "table_id": table_id
            }
            
        except Exception as e:
            logger.error(f"❌ Transaction storage failed: {e}")
            return self._fallback_response(f"Transaction storage failed: {e}")
    
    def get_financial_insights(self, user_id: str, days_back: int = 90) -> Dict[str, Any]:
        """
        Generate comprehensive financial insights using BigQuery analytics
        Provides cash flow trends, spending patterns, and risk analysis
        """
        try:
            if not self.client:
                return self._fallback_response("BigQuery client not available")
            
            # Complex analytics query
            query = f"""
            WITH transaction_summary AS (
                SELECT 
                    DATE(PARSE_TIMESTAMP('%Y-%m-%dT%H:%M:%E*S', transaction_date)) as trans_date,
                    SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END) as daily_credits,
                    SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END) as daily_debits,
                    COUNT(*) as transaction_count,
                    AVG(amount) as avg_transaction
                FROM `{self.project_id}.{self.dataset_id}.financial_transactions`
                WHERE user_id = @user_id
                    AND DATE(PARSE_TIMESTAMP('%Y-%m-%dT%H:%M:%E*S', extracted_timestamp)) >= DATE_SUB(CURRENT_DATE(), INTERVAL @days_back DAY)
                GROUP BY trans_date
            ),
            monthly_summary AS (
                SELECT 
                    FORMAT_DATE('%Y-%m', trans_date) as month,
                    SUM(daily_credits) as monthly_credits,
                    SUM(daily_debits) as monthly_debits,
                    AVG(daily_credits) as avg_daily_credits,
                    AVG(daily_debits) as avg_daily_debits
                FROM transaction_summary
                GROUP BY month
                ORDER BY month DESC
            )
            SELECT 
                -- Overall metrics
                (SELECT COUNT(DISTINCT document_id) FROM `{self.project_id}.{self.dataset_id}.financial_transactions` WHERE user_id = @user_id) as total_documents,
                (SELECT COUNT(*) FROM `{self.project_id}.{self.dataset_id}.financial_transactions` WHERE user_id = @user_id) as total_transactions,
                (SELECT SUM(daily_credits) FROM transaction_summary) as total_credits,
                (SELECT SUM(daily_debits) FROM transaction_summary) as total_debits,
                (SELECT AVG(avg_transaction) FROM transaction_summary) as overall_avg_transaction,
                
                -- Monthly breakdown
                ARRAY(SELECT AS STRUCT month, monthly_credits, monthly_debits, avg_daily_credits, avg_daily_debits FROM monthly_summary) as monthly_data,
                
                -- Risk indicators
                (SELECT STDDEV(daily_credits - daily_debits) FROM transaction_summary) as cash_flow_volatility,
                (SELECT COUNT(*) FROM transaction_summary WHERE daily_debits > daily_credits) as negative_days
            """
            
            job_config = bigquery.QueryJobConfig(
                query_parameters=[
                    bigquery.ScalarQueryParameter("user_id", "STRING", user_id),
                    bigquery.ScalarQueryParameter("days_back", "INT64", days_back)
                ]
            )
            
            query_job = self.client.query(query, job_config=job_config)
            results = list(query_job)
            
            if not results:
                return {"success": True, "insights": {}, "message": "No financial data available"}
            
            row = results[0]
            
            insights = {
                "user_id": user_id,
                "analysis_period_days": days_back,
                "total_documents": row.total_documents or 0,
                "total_transactions": row.total_transactions or 0,
                "total_credits": float(row.total_credits or 0),
                "total_debits": float(row.total_debits or 0),
                "net_cash_flow": float((row.total_credits or 0) - (row.total_debits or 0)),
                "average_transaction": float(row.overall_avg_transaction or 0),
                "cash_flow_volatility": float(row.cash_flow_volatility or 0),
                "negative_cash_flow_days": row.negative_days or 0,
                "monthly_breakdown": [dict(month_data) for month_data in (row.monthly_data or [])],
                "generated_timestamp": datetime.utcnow().isoformat()
            }
            
            # Calculate risk score
            insights["risk_score"] = self._calculate_risk_score(insights)
            
            logger.info(f"✅ Financial insights generated for user {user_id}")
            
            return {
                "success": True,
                "insights": insights
            }
            
        except Exception as e:
            logger.error(f"❌ Financial insights query failed: {e}")
            return self._fallback_response(f"Insights query failed: {e}")
    
    def get_document_analytics_summary(self, user_id: str) -> Dict[str, Any]:
        """
        Get comprehensive document processing analytics
        Useful for performance monitoring and optimization
        """
        try:
            if not self.client:
                return self._fallback_response("BigQuery client not available")
            
            query = f"""
            SELECT 
                COUNT(*) as total_documents,
                AVG(processing_time_seconds) as avg_processing_time,
                AVG(confidence_score) as avg_confidence,
                AVG(character_count) as avg_character_count,
                SUM(file_size_bytes) as total_file_size,
                
                -- Document type breakdown
                COUNTIF(document_type = 'bank_statement') as bank_statements,
                COUNTIF(document_type = 'invoice') as invoices,
                COUNTIF(document_type = 'tax_document') as tax_documents,
                COUNTIF(document_type = 'unknown') as unknown_documents,
                
                -- Processing method breakdown
                COUNTIF(ocr_method = 'gemini') as gemini_processed,
                COUNTIF(ocr_method = 'tesseract') as tesseract_processed,
                COUNTIF(ocr_method = 'document_ai') as document_ai_processed,
                
                -- Quality metrics
                COUNTIF(confidence_score >= 0.9) as high_confidence_docs,
                COUNTIF(confidence_score < 0.5) as low_confidence_docs,
                
                MAX(processed_timestamp) as last_processed,
                MIN(processed_timestamp) as first_processed
                
            FROM `{self.project_id}.{self.dataset_id}.document_analytics`
            WHERE user_id = @user_id
            """
            
            job_config = bigquery.QueryJobConfig(
                query_parameters=[
                    bigquery.ScalarQueryParameter("user_id", "STRING", user_id)
                ]
            )
            
            query_job = self.client.query(query, job_config=job_config)
            results = list(query_job)
            
            if not results:
                return {"success": True, "analytics": {}, "message": "No analytics data available"}
            
            row = results[0]
            
            analytics = {
                "user_id": user_id,
                "total_documents": row.total_documents or 0,
                "avg_processing_time": float(row.avg_processing_time or 0),
                "avg_confidence_score": float(row.avg_confidence or 0),
                "avg_character_count": float(row.avg_character_count or 0),
                "total_file_size_mb": round((row.total_file_size or 0) / (1024 * 1024), 2),
                "document_types": {
                    "bank_statements": row.bank_statements or 0,
                    "invoices": row.invoices or 0,
                    "tax_documents": row.tax_documents or 0,
                    "unknown": row.unknown_documents or 0
                },
                "processing_methods": {
                    "gemini": row.gemini_processed or 0,
                    "tesseract": row.tesseract_processed or 0,
                    "document_ai": row.document_ai_processed or 0
                },
                "quality_metrics": {
                    "high_confidence_documents": row.high_confidence_docs or 0,
                    "low_confidence_documents": row.low_confidence_docs or 0,
                    "quality_score": round((row.high_confidence_docs or 0) / max(row.total_documents or 1, 1) * 100, 1)
                },
                "first_processed": row.first_processed,
                "last_processed": row.last_processed,
                "generated_timestamp": datetime.utcnow().isoformat()
            }
            
            logger.info(f"✅ Document analytics summary generated for user {user_id}")
            
            return {
                "success": True,
                "analytics": analytics
            }
            
        except Exception as e:
            logger.error(f"❌ Document analytics summary failed: {e}")
            return self._fallback_response(f"Analytics summary failed: {e}")
    
    def _parse_amount(self, amount_str: str) -> float:
        """Parse financial amount from string"""
        try:
            # Remove common currency symbols and formatting
            cleaned = str(amount_str).replace("$", "").replace(",", "").replace("(", "-").replace(")", "").strip()
            return float(cleaned) if cleaned else 0.0
        except:
            return 0.0
    
    def _calculate_risk_score(self, insights: Dict[str, Any]) -> float:
        """Calculate financial risk score based on insights"""
        try:
            # Risk factors (0-1 scale, higher = riskier)
            factors = []
            
            # Cash flow volatility
            volatility = insights.get("cash_flow_volatility", 0)
            if volatility > 1000:
                factors.append(0.8)
            elif volatility > 500:
                factors.append(0.5)
            else:
                factors.append(0.2)
            
            # Negative cash flow frequency
            negative_days = insights.get("negative_cash_flow_days", 0)
            total_days = insights.get("analysis_period_days", 90)
            negative_ratio = negative_days / max(total_days, 1)
            factors.append(negative_ratio)
            
            # Net cash flow ratio
            total_credits = insights.get("total_credits", 0)
            total_debits = insights.get("total_debits", 0)
            if total_credits > 0:
                flow_ratio = total_debits / total_credits
                if flow_ratio > 1.2:
                    factors.append(0.9)
                elif flow_ratio > 1.0:
                    factors.append(0.6)
                else:
                    factors.append(0.3)
            else:
                factors.append(1.0)  # No income is high risk
            
            # Average risk score
            risk_score = sum(factors) / len(factors) if factors else 0.5
            return round(risk_score, 3)
            
        except Exception as e:
            logger.error(f"Risk score calculation failed: {e}")
            return 0.5  # Neutral risk
    
    def _fallback_response(self, error_msg: str) -> Dict[str, Any]:
        """Return fallback response when BigQuery fails"""
        return {
            "success": False,
            "error": error_msg,
            "analytics_method": "bigquery_failed"
        }

# Global instance for use across the application
bigquery_service = BigQueryService()