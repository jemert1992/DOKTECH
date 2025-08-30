import os
import logging
from typing import Dict, List, Any, Optional, Callable
from google.cloud import pubsub_v1
from google.api_core.client_options import ClientOptions
import json
from datetime import datetime
import asyncio
from concurrent.futures import ThreadPoolExecutor

logger = logging.getLogger(__name__)

class PubSubService:
    """
    Enterprise-grade Pub/Sub integration for asynchronous document processing
    Provides scalable message queues and event-driven architecture
    """
    
    def __init__(self):
        self.api_key = os.environ.get("GOOGLE_CLOUD_API_KEY")
        self.project_id = "doktech-messaging"
        
        # Configure clients with API key authentication only
        if not self.api_key:
            logger.error("❌ GOOGLE_CLOUD_API_KEY environment variable not set")
            self.publisher = None
            self.subscriber = None
            return
            
        try:
            # Use API key authentication only - disable default credentials
            os.environ['GOOGLE_APPLICATION_CREDENTIALS'] = ''
            client_options = ClientOptions(api_key=self.api_key)
            
            self.publisher = pubsub_v1.PublisherClient(client_options=client_options)
            self.subscriber = pubsub_v1.SubscriberClient(client_options=client_options)
            logger.info("✅ Pub/Sub clients initialized successfully")
            self._setup_topics_and_subscriptions()
        except Exception as e:
            logger.error(f"❌ Failed to initialize Pub/Sub clients: {e}")
            self.publisher = None
            self.subscriber = None
    
    def _setup_topics_and_subscriptions(self):
        """Setup required topics and subscriptions for document processing"""
        try:
            topics = [
                "document-upload",
                "document-processed", 
                "analysis-complete",
                "financial-alerts",
                "batch-processing"
            ]
            
            for topic_name in topics:
                topic_path = self.publisher.topic_path(self.project_id, topic_name)
                try:
                    self.publisher.create_topic(request={"name": topic_path})
                    logger.info(f"✅ Created topic: {topic_name}")
                except Exception as e:
                    if "already exists" not in str(e).lower():
                        logger.error(f"❌ Topic creation failed for {topic_name}: {e}")
                
                # Create subscription for each topic
                subscription_name = f"{topic_name}-subscription"
                subscription_path = self.subscriber.subscription_path(self.project_id, subscription_name)
                try:
                    self.subscriber.create_subscription(
                        request={"name": subscription_path, "topic": topic_path}
                    )
                    logger.info(f"✅ Created subscription: {subscription_name}")
                except Exception as e:
                    if "already exists" not in str(e).lower():
                        logger.error(f"❌ Subscription creation failed for {subscription_name}: {e}")
                        
        except Exception as e:
            logger.error(f"❌ Topic/subscription setup failed: {e}")
    
    def publish_document_upload(self, document_id: str, user_id: str, file_path: str, metadata: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Publish document upload event for asynchronous processing
        Triggers downstream OCR and analysis workflows
        """
        try:
            if not self.publisher:
                return self._fallback_response("Publisher not available")
            
            topic_path = self.publisher.topic_path(self.project_id, "document-upload")
            
            message_data = {
                "event_type": "document_uploaded",
                "document_id": document_id,
                "user_id": user_id,
                "file_path": file_path,
                "timestamp": datetime.utcnow().isoformat(),
                "metadata": metadata or {}
            }
            
            # Publish message
            message_json = json.dumps(message_data)
            future = self.publisher.publish(topic_path, message_json.encode("utf-8"))
            message_id = future.result()
            
            logger.info(f"✅ Document upload event published: {message_id}")
            
            return {
                "success": True,
                "message_id": message_id,
                "topic": "document-upload",
                "document_id": document_id
            }
            
        except Exception as e:
            logger.error(f"❌ Document upload event publishing failed: {e}")
            return self._fallback_response(f"Publishing failed: {e}")
    
    def publish_analysis_complete(self, document_id: str, user_id: str, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
        """
        Publish analysis completion event
        Notifies other services that document processing is complete
        """
        try:
            if not self.publisher:
                return self._fallback_response("Publisher not available")
            
            topic_path = self.publisher.topic_path(self.project_id, "analysis-complete")
            
            message_data = {
                "event_type": "analysis_completed",
                "document_id": document_id,
                "user_id": user_id,
                "timestamp": datetime.utcnow().isoformat(),
                "analysis_results": {
                    "character_count": analysis_results.get("character_count", 0),
                    "confidence_score": analysis_results.get("confidence_score", 0.0),
                    "document_type": analysis_results.get("document_type", "unknown"),
                    "processing_time": analysis_results.get("processing_time", 0),
                    "entities_found": len(analysis_results.get("entities", [])),
                    "transactions_found": len(analysis_results.get("transactions", []))
                }
            }
            
            message_json = json.dumps(message_data)
            future = self.publisher.publish(topic_path, message_json.encode("utf-8"))
            message_id = future.result()
            
            logger.info(f"✅ Analysis complete event published: {message_id}")
            
            return {
                "success": True,
                "message_id": message_id,
                "topic": "analysis-complete",
                "document_id": document_id
            }
            
        except Exception as e:
            logger.error(f"❌ Analysis complete event publishing failed: {e}")
            return self._fallback_response(f"Publishing failed: {e}")
    
    def publish_financial_alert(self, user_id: str, alert_type: str, alert_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Publish financial alerts for risk monitoring
        Triggers notifications and compliance actions
        """
        try:
            if not self.publisher:
                return self._fallback_response("Publisher not available")
            
            topic_path = self.publisher.topic_path(self.project_id, "financial-alerts")
            
            message_data = {
                "event_type": "financial_alert",
                "user_id": user_id,
                "alert_type": alert_type,
                "timestamp": datetime.utcnow().isoformat(),
                "severity": alert_data.get("severity", "medium"),
                "alert_data": alert_data
            }
            
            message_json = json.dumps(message_data)
            future = self.publisher.publish(topic_path, message_json.encode("utf-8"))
            message_id = future.result()
            
            logger.info(f"✅ Financial alert published: {alert_type} for user {user_id}")
            
            return {
                "success": True,
                "message_id": message_id,
                "topic": "financial-alerts",
                "alert_type": alert_type
            }
            
        except Exception as e:
            logger.error(f"❌ Financial alert publishing failed: {e}")
            return self._fallback_response(f"Publishing failed: {e}")
    
    def publish_batch_processing_request(self, user_id: str, document_ids: List[str], processing_type: str) -> Dict[str, Any]:
        """
        Publish batch processing request for multiple documents
        Enables efficient bulk processing workflows
        """
        try:
            if not self.publisher:
                return self._fallback_response("Publisher not available")
            
            topic_path = self.publisher.topic_path(self.project_id, "batch-processing")
            
            message_data = {
                "event_type": "batch_processing_request",
                "user_id": user_id,
                "document_ids": document_ids,
                "processing_type": processing_type,
                "timestamp": datetime.utcnow().isoformat(),
                "document_count": len(document_ids)
            }
            
            message_json = json.dumps(message_data)
            future = self.publisher.publish(topic_path, message_json.encode("utf-8"))
            message_id = future.result()
            
            logger.info(f"✅ Batch processing request published: {len(document_ids)} documents")
            
            return {
                "success": True,
                "message_id": message_id,
                "topic": "batch-processing",
                "document_count": len(document_ids)
            }
            
        except Exception as e:
            logger.error(f"❌ Batch processing request publishing failed: {e}")
            return self._fallback_response(f"Publishing failed: {e}")
    
    def setup_message_handler(self, topic_name: str, handler_function: Callable) -> Dict[str, Any]:
        """
        Setup message handler for asynchronous processing
        Enables event-driven document processing pipeline
        """
        try:
            if not self.subscriber:
                return self._fallback_response("Subscriber not available")
            
            subscription_name = f"{topic_name}-subscription"
            subscription_path = self.subscriber.subscription_path(self.project_id, subscription_name)
            
            def callback(message):
                try:
                    # Decode message
                    message_data = json.loads(message.data.decode("utf-8"))
                    
                    # Call handler function
                    result = handler_function(message_data)
                    
                    if result.get("success", False):
                        message.ack()
                        logger.info(f"✅ Message processed successfully: {message.message_id}")
                    else:
                        message.nack()
                        logger.error(f"❌ Message processing failed: {message.message_id}")
                        
                except Exception as e:
                    logger.error(f"❌ Message callback error: {e}")
                    message.nack()
            
            # Start listening for messages
            streaming_pull_future = self.subscriber.subscribe(subscription_path, callback=callback)
            
            logger.info(f"✅ Message handler setup for topic: {topic_name}")
            
            return {
                "success": True,
                "topic": topic_name,
                "subscription": subscription_name,
                "streaming_future": streaming_pull_future
            }
            
        except Exception as e:
            logger.error(f"❌ Message handler setup failed: {e}")
            return self._fallback_response(f"Handler setup failed: {e}")
    
    def get_subscription_metrics(self, topic_name: str) -> Dict[str, Any]:
        """
        Get metrics for message queue monitoring
        Useful for performance optimization and scaling decisions
        """
        try:
            if not self.subscriber:
                return self._fallback_response("Subscriber not available")
            
            subscription_name = f"{topic_name}-subscription"
            subscription_path = self.subscriber.subscription_path(self.project_id, subscription_name)
            
            # Get subscription info (simplified - real implementation would use monitoring API)
            subscription = self.subscriber.get_subscription(request={"subscription": subscription_path})
            
            metrics = {
                "subscription_name": subscription_name,
                "topic": topic_name,
                "ack_deadline_seconds": subscription.ack_deadline_seconds,
                "message_retention_duration": str(subscription.message_retention_duration),
                "timestamp": datetime.utcnow().isoformat()
            }
            
            logger.info(f"✅ Subscription metrics retrieved for {topic_name}")
            
            return {
                "success": True,
                "metrics": metrics
            }
            
        except Exception as e:
            logger.error(f"❌ Subscription metrics failed: {e}")
            return self._fallback_response(f"Metrics failed: {e}")
    
    def _fallback_response(self, error_msg: str) -> Dict[str, Any]:
        """Return fallback response when Pub/Sub fails"""
        return {
            "success": False,
            "error": error_msg,
            "messaging_method": "pubsub_failed"
        }

# Global instance for use across the application
pubsub_service = PubSubService()