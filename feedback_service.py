"""
Feedback Service for OCR and Extraction Accuracy Improvement
Handles user feedback, corrections, and active learning pipeline.
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from sqlalchemy import func, and_, or_
from app import db
from models import Document, OCRFeedback, ExtractionFeedback, FeedbackAnalytics, User

logger = logging.getLogger(__name__)

class FeedbackService:
    """Service for managing user feedback and accuracy improvements."""
    
    def submit_ocr_feedback(self, document_id: int, user_id: int, feedback_data: Dict) -> Dict:
        """Submit OCR correction feedback from user."""
        try:
            # Validate document access
            document = Document.query.filter_by(id=document_id, user_id=user_id).first()
            if not document:
                return {'success': False, 'error': 'Document not found or access denied'}
            
            # Create OCR feedback entry
            feedback = OCRFeedback(
                document_id=document_id,
                user_id=user_id,
                page_number=feedback_data.get('page_number'),
                text_region=feedback_data.get('text_region', ''),
                original_text=feedback_data.get('original_text', ''),
                corrected_text=feedback_data.get('corrected_text', ''),
                correction_reason=feedback_data.get('correction_reason', 'user_correction'),
                confidence_score=feedback_data.get('confidence_score', 0.8),
                feedback_type=feedback_data.get('feedback_type', 'text_correction'),
                severity=feedback_data.get('severity', 'medium')
            )
            
            db.session.add(feedback)
            db.session.commit()
            
            # Update analytics
            self._update_feedback_analytics('ocr')
            
            logger.info(f"OCR feedback submitted for document {document_id} by user {user_id}")
            
            return {
                'success': True,
                'feedback_id': feedback.id,
                'message': 'OCR feedback submitted successfully'
            }
            
        except Exception as e:
            logger.error(f"Error submitting OCR feedback: {e}")
            db.session.rollback()
            return {'success': False, 'error': str(e)}
    
    def submit_extraction_feedback(self, document_id: int, user_id: int, feedback_data: Dict) -> Dict:
        """Submit extraction field correction feedback from user."""
        try:
            # Validate document access
            document = Document.query.filter_by(id=document_id, user_id=user_id).first()
            if not document:
                return {'success': False, 'error': 'Document not found or access denied'}
            
            # Create extraction feedback entry
            feedback = ExtractionFeedback(
                document_id=document_id,
                user_id=user_id,
                field_name=feedback_data.get('field_name', ''),
                field_type=feedback_data.get('field_type', 'text'),
                original_value=feedback_data.get('original_value', ''),
                corrected_value=feedback_data.get('corrected_value', ''),
                extraction_method=feedback_data.get('extraction_method', 'ai_analysis'),
                correction_reason=feedback_data.get('correction_reason', 'user_correction'),
                confidence_score=feedback_data.get('confidence_score', 0.8),
                context_notes=feedback_data.get('context_notes', ''),
                accuracy_impact=feedback_data.get('accuracy_impact', 'medium'),
                business_impact=feedback_data.get('business_impact', 'medium')
            )
            
            db.session.add(feedback)
            db.session.commit()
            
            # Update analytics
            self._update_feedback_analytics('extraction')
            
            logger.info(f"Extraction feedback submitted for document {document_id} by user {user_id}")
            
            return {
                'success': True,
                'feedback_id': feedback.id,
                'message': 'Extraction feedback submitted successfully'
            }
            
        except Exception as e:
            logger.error(f"Error submitting extraction feedback: {e}")
            db.session.rollback()
            return {'success': False, 'error': str(e)}
    
    def get_document_feedback(self, document_id: int, user_id: int) -> Dict:
        """Get all feedback for a specific document."""
        try:
            # Validate document access
            document = Document.query.filter_by(id=document_id, user_id=user_id).first()
            if not document:
                return {'success': False, 'error': 'Document not found or access denied'}
            
            # Get OCR feedback
            ocr_feedback = OCRFeedback.query.filter_by(document_id=document_id).all()
            ocr_data = [{
                'id': fb.id,
                'page_number': fb.page_number,
                'original_text': fb.original_text,
                'corrected_text': fb.corrected_text,
                'correction_reason': fb.correction_reason,
                'feedback_type': fb.feedback_type,
                'severity': fb.severity,
                'status': fb.status,
                'created_at': fb.created_at.isoformat(),
                'user_id': fb.user_id
            } for fb in ocr_feedback]
            
            # Get extraction feedback
            extraction_feedback = ExtractionFeedback.query.filter_by(document_id=document_id).all()
            extraction_data = [{
                'id': fb.id,
                'field_name': fb.field_name,
                'field_type': fb.field_type,
                'original_value': fb.original_value,
                'corrected_value': fb.corrected_value,
                'correction_reason': fb.correction_reason,
                'accuracy_impact': fb.accuracy_impact,
                'business_impact': fb.business_impact,
                'status': fb.status,
                'created_at': fb.created_at.isoformat(),
                'user_id': fb.user_id
            } for fb in extraction_feedback]
            
            return {
                'success': True,
                'document_id': document_id,
                'ocr_feedback': ocr_data,
                'extraction_feedback': extraction_data,
                'total_feedback': len(ocr_data) + len(extraction_data)
            }
            
        except Exception as e:
            logger.error(f"Error getting document feedback: {e}")
            return {'success': False, 'error': str(e)}
    
    def get_feedback_analytics(self, user_id: int, days: int = 30) -> Dict:
        """Get feedback analytics for user or system."""
        try:
            end_date = datetime.utcnow().date()
            start_date = end_date - timedelta(days=days)
            
            # Get user's documents in time range
            user_docs = Document.query.filter(
                Document.user_id == user_id,
                Document.upload_date >= start_date
            ).all()
            doc_ids = [doc.id for doc in user_docs]
            
            if not doc_ids:
                return {
                    'success': True,
                    'analytics': {
                        'total_documents': 0,
                        'documents_with_feedback': 0,
                        'feedback_rate': 0.0,
                        'ocr_feedback_count': 0,
                        'extraction_feedback_count': 0,
                        'avg_feedback_per_doc': 0.0,
                        'error_hotspots': [],
                        'improvement_trends': []
                    }
                }
            
            # OCR feedback analytics
            ocr_feedback = OCRFeedback.query.filter(
                OCRFeedback.document_id.in_(doc_ids),
                OCRFeedback.created_at >= start_date
            ).all()
            
            # Extraction feedback analytics
            extraction_feedback = ExtractionFeedback.query.filter(
                ExtractionFeedback.document_id.in_(doc_ids),
                ExtractionFeedback.created_at >= start_date
            ).all()
            
            # Calculate metrics
            total_docs = len(user_docs)
            docs_with_feedback = len(set([fb.document_id for fb in ocr_feedback + extraction_feedback]))
            feedback_rate = (docs_with_feedback / total_docs * 100) if total_docs > 0 else 0
            
            # Error hotspots analysis
            error_hotspots = self._analyze_error_hotspots(ocr_feedback, extraction_feedback)
            
            # Improvement trends
            improvement_trends = self._analyze_improvement_trends(user_id, days)
            
            analytics = {
                'total_documents': total_docs,
                'documents_with_feedback': docs_with_feedback,
                'feedback_rate': round(feedback_rate, 2),
                'ocr_feedback_count': len(ocr_feedback),
                'extraction_feedback_count': len(extraction_feedback),
                'avg_feedback_per_doc': round((len(ocr_feedback) + len(extraction_feedback)) / total_docs, 2) if total_docs > 0 else 0,
                'error_hotspots': error_hotspots,
                'improvement_trends': improvement_trends,
                'quality_score': self._calculate_quality_score(ocr_feedback, extraction_feedback)
            }
            
            return {'success': True, 'analytics': analytics}
            
        except Exception as e:
            logger.error(f"Error getting feedback analytics: {e}")
            return {'success': False, 'error': str(e)}
    
    def _analyze_error_hotspots(self, ocr_feedback: List, extraction_feedback: List) -> List[Dict]:
        """Analyze common error patterns."""
        hotspots = []
        
        try:
            # OCR error patterns
            ocr_reasons = {}
            for fb in ocr_feedback:
                reason = fb.correction_reason or 'unknown'
                ocr_reasons[reason] = ocr_reasons.get(reason, 0) + 1
            
            # Extraction error patterns
            extraction_reasons = {}
            for fb in extraction_feedback:
                reason = fb.correction_reason or 'unknown'
                extraction_reasons[reason] = extraction_reasons.get(reason, 0) + 1
            
            # Combine and sort
            for reason, count in sorted(ocr_reasons.items(), key=lambda x: x[1], reverse=True)[:5]:
                hotspots.append({
                    'type': 'OCR',
                    'category': reason,
                    'count': count,
                    'description': f'OCR {reason} errors'
                })
            
            for reason, count in sorted(extraction_reasons.items(), key=lambda x: x[1], reverse=True)[:5]:
                hotspots.append({
                    'type': 'Extraction',
                    'category': reason,
                    'count': count,
                    'description': f'Extraction {reason} errors'
                })
            
        except Exception as e:
            logger.error(f"Error analyzing error hotspots: {e}")
        
        return hotspots[:10]  # Return top 10 hotspots
    
    def _analyze_improvement_trends(self, user_id: int, days: int) -> List[Dict]:
        """Analyze improvement trends over time."""
        trends = []
        
        try:
            # Weekly feedback counts for the time period
            weeks = days // 7
            for week in range(weeks):
                week_start = datetime.utcnow() - timedelta(days=(week + 1) * 7)
                week_end = datetime.utcnow() - timedelta(days=week * 7)
                
                # Get feedback for this week
                user_docs = Document.query.filter(
                    Document.user_id == user_id,
                    Document.upload_date >= week_start,
                    Document.upload_date < week_end
                ).all()
                doc_ids = [doc.id for doc in user_docs]
                
                if doc_ids:
                    ocr_count = OCRFeedback.query.filter(
                        OCRFeedback.document_id.in_(doc_ids)
                    ).count()
                    
                    extraction_count = ExtractionFeedback.query.filter(
                        ExtractionFeedback.document_id.in_(doc_ids)
                    ).count()
                    
                    trends.append({
                        'week': f"Week {weeks - week}",
                        'date_start': week_start.strftime('%Y-%m-%d'),
                        'documents_processed': len(user_docs),
                        'ocr_feedback': ocr_count,
                        'extraction_feedback': extraction_count,
                        'total_feedback': ocr_count + extraction_count,
                        'feedback_rate': (ocr_count + extraction_count) / len(user_docs) * 100 if user_docs else 0
                    })
            
        except Exception as e:
            logger.error(f"Error analyzing improvement trends: {e}")
        
        return list(reversed(trends))  # Return chronologically
    
    def _calculate_quality_score(self, ocr_feedback: List, extraction_feedback: List) -> float:
        """Calculate overall quality score based on feedback."""
        try:
            total_feedback = len(ocr_feedback) + len(extraction_feedback)
            if total_feedback == 0:
                return 100.0  # Perfect score if no feedback
            
            # Weight by severity and impact
            penalty_score = 0
            for fb in ocr_feedback:
                severity_weight = {'low': 1, 'medium': 2, 'high': 3, 'critical': 5}.get(fb.severity, 2)
                penalty_score += severity_weight
            
            for fb in extraction_feedback:
                impact_weight = {'low': 1, 'medium': 2, 'high': 3, 'critical': 5}.get(fb.business_impact, 2)
                penalty_score += impact_weight
            
            # Calculate score (higher penalty = lower score)
            max_possible_penalty = total_feedback * 5  # All critical
            quality_score = 100 - (penalty_score / max_possible_penalty * 100) if max_possible_penalty > 0 else 100
            
            return round(max(0, quality_score), 1)
            
        except Exception as e:
            logger.error(f"Error calculating quality score: {e}")
            return 85.0  # Default score
    
    def _update_feedback_analytics(self, feedback_type: str):
        """Update daily analytics when feedback is submitted."""
        try:
            today = datetime.utcnow().date()
            
            # Get or create today's analytics entry
            analytics = FeedbackAnalytics.query.filter_by(
                date=today,
                period_type='daily'
            ).first()
            
            if not analytics:
                analytics = FeedbackAnalytics(
                    date=today,
                    period_type='daily'
                )
                db.session.add(analytics)
            
            # Update counters
            if feedback_type == 'ocr':
                analytics.total_ocr_feedback = (analytics.total_ocr_feedback or 0) + 1
            elif feedback_type == 'extraction':
                analytics.total_extraction_feedback = (analytics.total_extraction_feedback or 0) + 1
            
            # Recalculate rates
            total_docs_today = Document.query.filter(
                func.date(Document.upload_date) == today
            ).count()
            
            if total_docs_today > 0:
                analytics.ocr_error_rate = (analytics.total_ocr_feedback or 0) / total_docs_today * 100
                analytics.extraction_error_rate = (analytics.total_extraction_feedback or 0) / total_docs_today * 100
            
            db.session.commit()
            
        except Exception as e:
            logger.error(f"Error updating feedback analytics: {e}")
            db.session.rollback()
    
    def get_system_feedback_summary(self) -> Dict:
        """Get system-wide feedback summary for admin/monitoring."""
        try:
            # Last 30 days stats
            thirty_days_ago = datetime.utcnow() - timedelta(days=30)
            
            total_ocr_feedback = OCRFeedback.query.filter(
                OCRFeedback.created_at >= thirty_days_ago
            ).count()
            
            total_extraction_feedback = ExtractionFeedback.query.filter(
                ExtractionFeedback.created_at >= thirty_days_ago
            ).count()
            
            critical_issues = (
                OCRFeedback.query.filter(
                    OCRFeedback.created_at >= thirty_days_ago,
                    OCRFeedback.severity == 'critical'
                ).count() +
                ExtractionFeedback.query.filter(
                    ExtractionFeedback.created_at >= thirty_days_ago,
                    ExtractionFeedback.business_impact == 'critical'
                ).count()
            )
            
            # Response time metrics
            resolved_feedback = OCRFeedback.query.filter(
                OCRFeedback.created_at >= thirty_days_ago,
                OCRFeedback.status.in_(['reviewed', 'incorporated'])
            ).all()
            
            avg_response_time = None
            if resolved_feedback:
                response_times = []
                for fb in resolved_feedback:
                    if fb.reviewed_at:
                        response_time = (fb.reviewed_at - fb.created_at).total_seconds() / 3600  # hours
                        response_times.append(response_time)
                
                if response_times:
                    avg_response_time = sum(response_times) / len(response_times)
            
            return {
                'success': True,
                'summary': {
                    'total_ocr_feedback_30d': total_ocr_feedback,
                    'total_extraction_feedback_30d': total_extraction_feedback,
                    'critical_issues_30d': critical_issues,
                    'avg_response_time_hours': round(avg_response_time, 2) if avg_response_time else None,
                    'active_users_with_feedback': self._get_active_feedback_users(),
                    'top_error_categories': self._get_top_error_categories()
                }
            }
            
        except Exception as e:
            logger.error(f"Error getting system feedback summary: {e}")
            return {'success': False, 'error': str(e)}
    
    def _get_active_feedback_users(self) -> int:
        """Get count of users who have submitted feedback in last 30 days."""
        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        
        ocr_users = set(fb.user_id for fb in OCRFeedback.query.filter(
            OCRFeedback.created_at >= thirty_days_ago
        ).all())
        
        extraction_users = set(fb.user_id for fb in ExtractionFeedback.query.filter(
            ExtractionFeedback.created_at >= thirty_days_ago
        ).all())
        
        return len(ocr_users.union(extraction_users))
    
    def _get_top_error_categories(self) -> List[Dict]:
        """Get top error categories from recent feedback."""
        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        
        categories = {}
        
        # OCR error categories
        ocr_feedback = OCRFeedback.query.filter(
            OCRFeedback.created_at >= thirty_days_ago
        ).all()
        
        for fb in ocr_feedback:
            reason = fb.correction_reason or 'unknown'
            categories[f"OCR: {reason}"] = categories.get(f"OCR: {reason}", 0) + 1
        
        # Extraction error categories
        extraction_feedback = ExtractionFeedback.query.filter(
            ExtractionFeedback.created_at >= thirty_days_ago
        ).all()
        
        for fb in extraction_feedback:
            reason = fb.correction_reason or 'unknown'
            categories[f"Extraction: {reason}"] = categories.get(f"Extraction: {reason}", 0) + 1
        
        # Return top 10
        return [
            {'category': cat, 'count': count}
            for cat, count in sorted(categories.items(), key=lambda x: x[1], reverse=True)[:10]
        ]

# Global feedback service instance
feedback_service = FeedbackService()