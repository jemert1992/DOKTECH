import os
import logging
from typing import Dict, List, Any, Optional
from google.cloud import monitoring_v3
from google.cloud import logging as cloud_logging
from google.api_core.client_options import ClientOptions
from datetime import datetime, timedelta
import json

logger = logging.getLogger(__name__)

class CloudMonitoringService:
    """
    Enterprise-grade Cloud Monitoring and Logging integration
    Provides comprehensive observability for financial document processing
    """
    
    def __init__(self):
        self.api_key = os.environ.get("GOOGLE_CLOUD_API_KEY")
        self.project_id = "doktech-monitoring"
        
        # Configure clients with API key authentication only
        if not self.api_key:
            logger.error("❌ GOOGLE_CLOUD_API_KEY environment variable not set")
            self.monitoring_client = None
            self.logging_client = None
            self.cloud_logger = None
            return
            
        try:
            # Use API key authentication only - disable default credentials
            os.environ['GOOGLE_APPLICATION_CREDENTIALS'] = ''
            client_options = ClientOptions(api_key=self.api_key)
            
            self.monitoring_client = monitoring_v3.MetricServiceClient(client_options=client_options)
            # Skip cloud logging client for now to avoid conflicts
            self.logging_client = None
            
            # Setup structured logging
            self.logging_client.setup_logging()
            self.cloud_logger = self.logging_client.logger("doktech-financial-platform")
            
            logger.info("✅ Cloud Monitoring and Logging clients initialized successfully")
            self._setup_custom_metrics()
        except Exception as e:
            logger.error(f"❌ Failed to initialize monitoring clients: {e}")
            self.monitoring_client = None
            self.logging_client = None
            self.cloud_logger = None
    
    def _setup_custom_metrics(self):
        """Setup custom metrics for financial document processing"""
        try:
            if not self.monitoring_client:
                return
            
            project_name = f"projects/{self.project_id}"
            
            # Document processing metrics
            metrics = [
                {
                    "type": "custom.googleapis.com/doktech/document_processing_time",
                    "display_name": "Document Processing Time",
                    "description": "Time taken to process financial documents",
                    "metric_kind": monitoring_v3.MetricDescriptor.MetricKind.GAUGE,
                    "value_type": monitoring_v3.MetricDescriptor.ValueType.DOUBLE
                },
                {
                    "type": "custom.googleapis.com/doktech/document_confidence_score",
                    "display_name": "Document Confidence Score", 
                    "description": "OCR confidence score for processed documents",
                    "metric_kind": monitoring_v3.MetricDescriptor.MetricKind.GAUGE,
                    "value_type": monitoring_v3.MetricDescriptor.ValueType.DOUBLE
                },
                {
                    "type": "custom.googleapis.com/doktech/financial_transaction_count",
                    "display_name": "Financial Transactions Extracted",
                    "description": "Number of financial transactions extracted from documents",
                    "metric_kind": monitoring_v3.MetricDescriptor.MetricKind.CUMULATIVE,
                    "value_type": monitoring_v3.MetricDescriptor.ValueType.INT64
                },
                {
                    "type": "custom.googleapis.com/doktech/risk_score",
                    "display_name": "Financial Risk Score",
                    "description": "Calculated financial risk score for users",
                    "metric_kind": monitoring_v3.MetricDescriptor.MetricKind.GAUGE,
                    "value_type": monitoring_v3.MetricDescriptor.ValueType.DOUBLE
                }
            ]
            
            for metric_config in metrics:
                try:
                    descriptor = monitoring_v3.MetricDescriptor(
                        type=metric_config["type"],
                        display_name=metric_config["display_name"],
                        description=metric_config["description"],
                        metric_kind=metric_config["metric_kind"],
                        value_type=metric_config["value_type"]
                    )
                    
                    self.monitoring_client.create_metric_descriptor(
                        name=project_name,
                        metric_descriptor=descriptor
                    )
                    logger.info(f"✅ Created custom metric: {metric_config['display_name']}")
                    
                except Exception as e:
                    if "already exists" not in str(e).lower():
                        logger.error(f"❌ Metric creation failed: {e}")
                        
        except Exception as e:
            logger.error(f"❌ Custom metrics setup failed: {e}")
    
    def log_document_processing(self, document_id: str, user_id: str, processing_data: Dict[str, Any], severity: str = "INFO") -> Dict[str, Any]:
        """
        Log comprehensive document processing information
        Includes performance metrics and processing details
        """
        try:
            if not self.cloud_logger:
                return self._fallback_response("Cloud logger not available")
            
            log_entry = {
                "event_type": "document_processing",
                "document_id": document_id,
                "user_id": user_id,
                "timestamp": datetime.utcnow().isoformat(),
                "processing_metrics": {
                    "processing_time_seconds": processing_data.get("processing_time", 0),
                    "character_count": processing_data.get("character_count", 0),
                    "confidence_score": processing_data.get("confidence_score", 0.0),
                    "document_type": processing_data.get("document_type", "unknown"),
                    "ocr_method": processing_data.get("ocr_method", "unknown"),
                    "file_size_bytes": processing_data.get("file_size", 0)
                },
                "extraction_results": {
                    "entities_extracted": len(processing_data.get("entities", [])),
                    "transactions_found": len(processing_data.get("transactions", [])),
                    "tables_detected": len(processing_data.get("tables", []))
                }
            }
            
            # Log to Cloud Logging
            self.cloud_logger.log_struct(
                log_entry,
                severity=severity,
                labels={
                    "service": "doktech-financial-platform",
                    "user_id": user_id,
                    "document_type": processing_data.get("document_type", "unknown")
                }
            )
            
            # Send metrics to Cloud Monitoring
            if self.monitoring_client:
                self._send_processing_metrics(document_id, user_id, processing_data)
            
            logger.info(f"✅ Document processing logged: {document_id}")
            
            return {
                "success": True,
                "document_id": document_id,
                "log_entry_id": f"doc_process_{document_id}_{int(datetime.utcnow().timestamp())}"
            }
            
        except Exception as e:
            logger.error(f"❌ Document processing logging failed: {e}")
            return self._fallback_response(f"Logging failed: {e}")
    
    def log_financial_analysis(self, user_id: str, analysis_results: Dict[str, Any], severity: str = "INFO") -> Dict[str, Any]:
        """
        Log financial analysis results and risk assessments
        Critical for compliance and audit trails
        """
        try:
            if not self.cloud_logger:
                return self._fallback_response("Cloud logger not available")
            
            log_entry = {
                "event_type": "financial_analysis",
                "user_id": user_id,
                "timestamp": datetime.utcnow().isoformat(),
                "analysis_results": {
                    "total_documents": analysis_results.get("total_documents", 0),
                    "total_transactions": analysis_results.get("total_transactions", 0),
                    "net_cash_flow": analysis_results.get("net_cash_flow", 0),
                    "risk_score": analysis_results.get("risk_score", 0.0),
                    "cash_flow_volatility": analysis_results.get("cash_flow_volatility", 0),
                    "negative_cash_flow_days": analysis_results.get("negative_cash_flow_days", 0)
                },
                "risk_indicators": {
                    "high_risk": analysis_results.get("risk_score", 0) > 0.7,
                    "volatile_cash_flow": analysis_results.get("cash_flow_volatility", 0) > 1000,
                    "frequent_overdrafts": analysis_results.get("negative_cash_flow_days", 0) > 15
                }
            }
            
            # Determine severity based on risk level
            risk_score = analysis_results.get("risk_score", 0)
            if risk_score > 0.8:
                severity = "ERROR"
            elif risk_score > 0.6:
                severity = "WARNING"
            
            self.cloud_logger.log_struct(
                log_entry,
                severity=severity,
                labels={
                    "service": "doktech-financial-platform",
                    "user_id": user_id,
                    "analysis_type": "financial_risk_assessment"
                }
            )
            
            # Send risk metrics
            if self.monitoring_client:
                self._send_risk_metrics(user_id, analysis_results)
            
            logger.info(f"✅ Financial analysis logged for user {user_id}")
            
            return {
                "success": True,
                "user_id": user_id,
                "risk_level": "HIGH" if risk_score > 0.7 else "MEDIUM" if risk_score > 0.4 else "LOW"
            }
            
        except Exception as e:
            logger.error(f"❌ Financial analysis logging failed: {e}")
            return self._fallback_response(f"Analysis logging failed: {e}")
    
    def log_security_event(self, event_type: str, user_id: str, details: Dict[str, Any]) -> Dict[str, Any]:
        """
        Log security events for audit and compliance
        Critical for financial document processing platforms
        """
        try:
            if not self.cloud_logger:
                return self._fallback_response("Cloud logger not available")
            
            log_entry = {
                "event_type": "security_event",
                "security_event_type": event_type,
                "user_id": user_id,
                "timestamp": datetime.utcnow().isoformat(),
                "details": details,
                "source_ip": details.get("source_ip", "unknown"),
                "user_agent": details.get("user_agent", "unknown")
            }
            
            self.cloud_logger.log_struct(
                log_entry,
                severity="WARNING",
                labels={
                    "service": "doktech-financial-platform",
                    "event_category": "security",
                    "user_id": user_id
                }
            )
            
            logger.info(f"✅ Security event logged: {event_type} for user {user_id}")
            
            return {
                "success": True,
                "event_type": event_type,
                "user_id": user_id
            }
            
        except Exception as e:
            logger.error(f"❌ Security event logging failed: {e}")
            return self._fallback_response(f"Security logging failed: {e}")
    
    def get_performance_metrics(self, hours_back: int = 24) -> Dict[str, Any]:
        """
        Retrieve performance metrics for monitoring dashboard
        Provides insights into system health and performance
        """
        try:
            if not self.monitoring_client:
                return self._fallback_response("Monitoring client not available")
            
            project_name = f"projects/{self.project_id}"
            
            # Time range for metrics
            end_time = datetime.utcnow()
            start_time = end_time - timedelta(hours=hours_back)
            
            interval = monitoring_v3.TimeInterval({
                "end_time": {"seconds": int(end_time.timestamp())},
                "start_time": {"seconds": int(start_time.timestamp())}
            })
            
            # Query custom metrics
            metrics_data = {}
            
            metric_types = [
                "custom.googleapis.com/doktech/document_processing_time",
                "custom.googleapis.com/doktech/document_confidence_score",
                "custom.googleapis.com/doktech/financial_transaction_count"
            ]
            
            for metric_type in metric_types:
                try:
                    results = self.monitoring_client.list_time_series(
                        request={
                            "name": project_name,
                            "filter": f'metric.type="{metric_type}"',
                            "interval": interval
                        }
                    )
                    
                    # Process time series data
                    values = []
                    for result in results:
                        for point in result.points:
                            values.append(point.value.double_value or point.value.int64_value or 0)
                    
                    if values:
                        metrics_data[metric_type] = {
                            "average": sum(values) / len(values),
                            "min": min(values),
                            "max": max(values),
                            "count": len(values)
                        }
                        
                except Exception as e:
                    logger.error(f"❌ Failed to query metric {metric_type}: {e}")
            
            logger.info(f"✅ Performance metrics retrieved for last {hours_back} hours")
            
            return {
                "success": True,
                "time_range_hours": hours_back,
                "metrics": metrics_data,
                "generated_at": datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            logger.error(f"❌ Performance metrics retrieval failed: {e}")
            return self._fallback_response(f"Metrics retrieval failed: {e}")
    
    def _send_processing_metrics(self, document_id: str, user_id: str, processing_data: Dict[str, Any]):
        """Send processing metrics to Cloud Monitoring"""
        try:
            project_name = f"projects/{self.project_id}"
            
            # Processing time metric
            if processing_data.get("processing_time"):
                series = monitoring_v3.TimeSeries()
                series.metric.type = "custom.googleapis.com/doktech/document_processing_time"
                series.metric.labels["document_id"] = document_id
                series.metric.labels["user_id"] = user_id
                
                point = series.points.add()
                point.value.double_value = float(processing_data["processing_time"])
                point.interval.end_time.seconds = int(datetime.utcnow().timestamp())
                
                self.monitoring_client.create_time_series(
                    name=project_name,
                    time_series=[series]
                )
            
            # Confidence score metric
            if processing_data.get("confidence_score"):
                series = monitoring_v3.TimeSeries()
                series.metric.type = "custom.googleapis.com/doktech/document_confidence_score"
                series.metric.labels["document_id"] = document_id
                series.metric.labels["user_id"] = user_id
                
                point = series.points.add()
                point.value.double_value = float(processing_data["confidence_score"])
                point.interval.end_time.seconds = int(datetime.utcnow().timestamp())
                
                self.monitoring_client.create_time_series(
                    name=project_name,
                    time_series=[series]
                )
                
        except Exception as e:
            logger.error(f"❌ Processing metrics sending failed: {e}")
    
    def _send_risk_metrics(self, user_id: str, analysis_results: Dict[str, Any]):
        """Send risk assessment metrics to Cloud Monitoring"""
        try:
            project_name = f"projects/{self.project_id}"
            
            # Risk score metric
            if analysis_results.get("risk_score"):
                series = monitoring_v3.TimeSeries()
                series.metric.type = "custom.googleapis.com/doktech/risk_score"
                series.metric.labels["user_id"] = user_id
                
                point = series.points.add()
                point.value.double_value = float(analysis_results["risk_score"])
                point.interval.end_time.seconds = int(datetime.utcnow().timestamp())
                
                self.monitoring_client.create_time_series(
                    name=project_name,
                    time_series=[series]
                )
                
        except Exception as e:
            logger.error(f"❌ Risk metrics sending failed: {e}")
    
    def _fallback_response(self, error_msg: str) -> Dict[str, Any]:
        """Return fallback response when monitoring fails"""
        return {
            "success": False,
            "error": error_msg,
            "monitoring_method": "cloud_monitoring_failed"
        }

# Global instance for use across the application
cloud_monitoring_service = CloudMonitoringService()