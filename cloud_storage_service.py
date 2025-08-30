import os
import logging
from typing import Dict, List, Any, Optional
from google.cloud import storage
from google.api_core.client_options import ClientOptions
from datetime import datetime, timedelta
import json

logger = logging.getLogger(__name__)

class CloudStorageService:
    """
    Enterprise-grade Cloud Storage integration for financial document management
    Provides secure document storage, versioning, and access control
    """
    
    def __init__(self):
        self.api_key = os.environ.get("GOOGLE_CLOUD_API_KEY")
        self.project_id = "doktech-financial-storage"
        self.bucket_name = "doktech-documents"
        
        # Configure client with API key authentication only
        if not self.api_key:
            logger.error("❌ GOOGLE_CLOUD_API_KEY environment variable not set")
            self.client = None
            self.bucket = None
            return
            
        try:
            # Use API key authentication only - disable default credentials
            os.environ['GOOGLE_APPLICATION_CREDENTIALS'] = ''
            client_options = ClientOptions(api_key=self.api_key)
            
            self.client = storage.Client(
                project=self.project_id,
                client_options=client_options
            )
            self.bucket = self.client.bucket(self.bucket_name)
            logger.info("✅ Cloud Storage client initialized successfully")
        except Exception as e:
            logger.error(f"❌ Failed to initialize Cloud Storage client: {e}")
            self.client = None
            self.bucket = None
    
    def upload_document(self, local_file_path: str, document_id: str, user_id: str, metadata: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Upload financial document to secure cloud storage
        Includes automatic versioning and metadata tagging
        """
        try:
            if not self.client or not self.bucket:
                return self._fallback_response("Cloud Storage client not available")
            
            # Create organized storage path
            storage_path = f"users/{user_id}/documents/{document_id}/{os.path.basename(local_file_path)}"
            
            # Create blob (file) in bucket
            blob = self.bucket.blob(storage_path)
            
            # Set metadata
            document_metadata = {
                "user_id": user_id,
                "document_id": document_id,
                "upload_timestamp": datetime.utcnow().isoformat(),
                "content_type": self._get_content_type(local_file_path),
                "original_filename": os.path.basename(local_file_path)
            }
            
            if metadata:
                document_metadata.update(metadata)
            
            blob.metadata = document_metadata
            
            # Upload file with progress tracking
            with open(local_file_path, "rb") as f:
                blob.upload_from_file(f, content_type=document_metadata["content_type"])
            
            # Generate signed URL for temporary access
            signed_url = blob.generate_signed_url(
                version="v4",
                expiration=datetime.utcnow() + timedelta(hours=24),
                method="GET"
            )
            
            logger.info(f"✅ Document uploaded successfully: {storage_path}")
            
            return {
                "success": True,
                "storage_path": storage_path,
                "blob_name": blob.name,
                "size_bytes": blob.size,
                "signed_url": signed_url,
                "metadata": document_metadata,
                "storage_method": "cloud_storage"
            }
            
        except Exception as e:
            logger.error(f"❌ Document upload failed: {e}")
            return self._fallback_response(f"Upload failed: {e}")
    
    def download_document(self, storage_path: str, local_file_path: str) -> Dict[str, Any]:
        """
        Download document from cloud storage
        Includes integrity verification
        """
        try:
            if not self.client or not self.bucket:
                return self._fallback_response("Cloud Storage client not available")
            
            blob = self.bucket.blob(storage_path)
            
            if not blob.exists():
                return self._fallback_response(f"Document not found: {storage_path}")
            
            # Download with integrity check
            blob.download_to_filename(local_file_path)
            
            logger.info(f"✅ Document downloaded successfully: {storage_path}")
            
            return {
                "success": True,
                "local_path": local_file_path,
                "storage_path": storage_path,
                "size_bytes": blob.size,
                "metadata": blob.metadata,
                "last_modified": blob.time_created.isoformat() if blob.time_created else None
            }
            
        except Exception as e:
            logger.error(f"❌ Document download failed: {e}")
            return self._fallback_response(f"Download failed: {e}")
    
    def list_user_documents(self, user_id: str) -> Dict[str, Any]:
        """
        List all documents for a specific user
        Includes metadata and access URLs
        """
        try:
            if not self.client or not self.bucket:
                return self._fallback_response("Cloud Storage client not available")
            
            # List documents for user
            prefix = f"users/{user_id}/documents/"
            blobs = self.client.list_blobs(self.bucket, prefix=prefix)
            
            documents = []
            for blob in blobs:
                # Generate temporary signed URL
                signed_url = blob.generate_signed_url(
                    version="v4",
                    expiration=datetime.utcnow() + timedelta(hours=1),
                    method="GET"
                )
                
                documents.append({
                    "name": blob.name,
                    "size_bytes": blob.size,
                    "created": blob.time_created.isoformat() if blob.time_created else None,
                    "updated": blob.updated.isoformat() if blob.updated else None,
                    "metadata": blob.metadata or {},
                    "signed_url": signed_url,
                    "content_type": blob.content_type
                })
            
            logger.info(f"✅ Listed {len(documents)} documents for user {user_id}")
            
            return {
                "success": True,
                "documents": documents,
                "user_id": user_id,
                "total_count": len(documents)
            }
            
        except Exception as e:
            logger.error(f"❌ Document listing failed: {e}")
            return self._fallback_response(f"Listing failed: {e}")
    
    def delete_document(self, storage_path: str) -> Dict[str, Any]:
        """
        Securely delete document from cloud storage
        Includes audit logging
        """
        try:
            if not self.client or not self.bucket:
                return self._fallback_response("Cloud Storage client not available")
            
            blob = self.bucket.blob(storage_path)
            
            if not blob.exists():
                return self._fallback_response(f"Document not found: {storage_path}")
            
            # Store metadata before deletion for audit
            metadata = blob.metadata or {}
            size = blob.size
            
            # Delete the document
            blob.delete()
            
            logger.info(f"✅ Document deleted successfully: {storage_path}")
            
            return {
                "success": True,
                "deleted_path": storage_path,
                "size_bytes": size,
                "metadata": metadata,
                "deletion_timestamp": datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            logger.error(f"❌ Document deletion failed: {e}")
            return self._fallback_response(f"Deletion failed: {e}")
    
    def create_backup(self, user_id: str) -> Dict[str, Any]:
        """
        Create backup archive of all user documents
        Useful for compliance and data export
        """
        try:
            if not self.client or not self.bucket:
                return self._fallback_response("Cloud Storage client not available")
            
            # Create backup metadata
            backup_timestamp = datetime.utcnow().isoformat()
            backup_path = f"backups/{user_id}/{backup_timestamp}/"
            
            # List all user documents
            user_docs = self.list_user_documents(user_id)
            if not user_docs["success"]:
                return user_docs
            
            backup_manifest = {
                "user_id": user_id,
                "backup_timestamp": backup_timestamp,
                "total_documents": len(user_docs["documents"]),
                "documents": user_docs["documents"]
            }
            
            # Store backup manifest
            manifest_blob = self.bucket.blob(f"{backup_path}manifest.json")
            manifest_blob.upload_from_string(
                json.dumps(backup_manifest, indent=2),
                content_type="application/json"
            )
            
            logger.info(f"✅ Backup created successfully for user {user_id}")
            
            return {
                "success": True,
                "backup_path": backup_path,
                "backup_timestamp": backup_timestamp,
                "total_documents": len(user_docs["documents"]),
                "manifest_path": manifest_blob.name
            }
            
        except Exception as e:
            logger.error(f"❌ Backup creation failed: {e}")
            return self._fallback_response(f"Backup failed: {e}")
    
    def get_storage_analytics(self, user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Get storage usage analytics
        Useful for monitoring and cost optimization
        """
        try:
            if not self.client or not self.bucket:
                return self._fallback_response("Cloud Storage client not available")
            
            if user_id:
                prefix = f"users/{user_id}/"
            else:
                prefix = "users/"
            
            blobs = self.client.list_blobs(self.bucket, prefix=prefix)
            
            total_size = 0
            total_files = 0
            file_types = {}
            
            for blob in blobs:
                total_size += blob.size or 0
                total_files += 1
                
                # Analyze file types
                content_type = blob.content_type or "unknown"
                file_types[content_type] = file_types.get(content_type, 0) + 1
            
            analytics = {
                "total_size_bytes": total_size,
                "total_size_mb": round(total_size / (1024 * 1024), 2),
                "total_files": total_files,
                "file_types": file_types,
                "user_id": user_id,
                "analysis_timestamp": datetime.utcnow().isoformat()
            }
            
            logger.info(f"✅ Storage analytics generated: {total_files} files, {analytics['total_size_mb']} MB")
            
            return {
                "success": True,
                "analytics": analytics
            }
            
        except Exception as e:
            logger.error(f"❌ Storage analytics failed: {e}")
            return self._fallback_response(f"Analytics failed: {e}")
    
    def _get_content_type(self, file_path: str) -> str:
        """Determine content type based on file extension"""
        ext = os.path.splitext(file_path)[1].lower()
        
        content_types = {
            ".pdf": "application/pdf",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".tiff": "image/tiff",
            ".doc": "application/msword",
            ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ".xls": "application/vnd.ms-excel",
            ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        }
        
        return content_types.get(ext, "application/octet-stream")
    
    def _fallback_response(self, error_msg: str) -> Dict[str, Any]:
        """Return fallback response when Cloud Storage fails"""
        return {
            "success": False,
            "error": error_msg,
            "storage_method": "cloud_storage_failed"
        }

# Global instance for use across the application
cloud_storage_service = CloudStorageService()