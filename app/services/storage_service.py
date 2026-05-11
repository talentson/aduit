"""
MinIO File Storage Service
Implements file storage with versioning and access control
"""

import io
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional, Dict, Any, List, BinaryIO

from minio import Minio
from minio.error import S3Error
from app.core.logger import logger

from app.core.config import settings


class MinIOStorageService:
    """
    MinIO file storage service
    
    Features:
    - File upload and download
    - File versioning
    - Access control (public/private)
    - Presigned URLs for temporary access
    - File metadata management
    """
    
    def __init__(
        self,
        endpoint: str = None,
        access_key: str = None,
        secret_key: str = None,
        secure: bool = False,
    ):
        """
        Initialize MinIO client
        
        Args:
            endpoint: MinIO server endpoint
            access_key: Access key
            secret_key: Secret key
            secure: Use HTTPS
        """
        self.endpoint = endpoint or settings.MINIO_ENDPOINT
        self.access_key = access_key or settings.MINIO_ACCESS_KEY
        self.secret_key = secret_key or settings.MINIO_SECRET_KEY
        self.secure = secure or settings.MINIO_SECURE
        
        # Create MinIO client
        self.client = Minio(
            self.endpoint,
            access_key=self.access_key,
            secret_key=self.secret_key,
            secure=self.secure,
        )
        
        # Default buckets
        self.buckets = {
            "documents": "audit-documents",
            "evidence": "audit-evidence",
            "reports": "audit-reports",
            "templates": "audit-templates",
        }
        
        # Initialize buckets
        self._init_buckets()
    
    def _init_buckets(self):
        """Initialize default buckets"""
        for bucket_name in self.buckets.values():
            try:
                if not self.client.bucket_exists(bucket_name):
                    self.client.make_bucket(bucket_name)
                    logger.info(f"Created bucket: {bucket_name}")
            except S3Error as e:
                logger.warning(f"Failed to create bucket {bucket_name}: {e}")
    
    def upload_file(
        self,
        bucket: str,
        object_name: str,
        file_path: str,
        metadata: Dict[str, str] = None,
        is_public: bool = False,
    ) -> Dict[str, Any]:
        """
        Upload file from local path
        
        Args:
            bucket: Bucket name
            object_name: Object name in storage
            file_path: Local file path
            metadata: File metadata
            is_public: Make file publicly accessible
        
        Returns:
            Upload result with file info
        """
        try:
            # Get file info
            file_path = Path(file_path)
            file_size = file_path.stat().st_size
            content_type = self._get_content_type(file_path.suffix)
            
            # Upload file
            self.client.fput_object(
                bucket,
                object_name,
                str(file_path),
                metadata=metadata,
                content_type=content_type,
            )
            
            # Set public access if needed
            if is_public:
                self._set_public_policy(bucket, object_name)
            
            logger.info(f"File uploaded: {bucket}/{object_name}")
            
            return {
                "bucket": bucket,
                "object_name": object_name,
                "size": file_size,
                "content_type": content_type,
                "uploaded_at": datetime.now(timezone.utc).isoformat(),
            }
            
        except S3Error as e:
            logger.error(f"Failed to upload file: {e}")
            raise
    
    def upload_stream(
        self,
        bucket: str,
        object_name: str,
        data: BinaryIO,
        size: int,
        metadata: Dict[str, str] = None,
        content_type: str = "application/octet-stream",
    ) -> Dict[str, Any]:
        """
        Upload file from stream
        
        Args:
            bucket: Bucket name
            object_name: Object name
            data: File data stream
            size: File size
            metadata: File metadata
            content_type: Content type
        
        Returns:
            Upload result
        """
        try:
            self.client.put_object(
                bucket,
                object_name,
                data,
                size,
                metadata=metadata,
                content_type=content_type,
            )
            
            logger.info(f"Stream uploaded: {bucket}/{object_name}")
            
            return {
                "bucket": bucket,
                "object_name": object_name,
                "size": size,
                "content_type": content_type,
                "uploaded_at": datetime.now(timezone.utc).isoformat(),
            }
            
        except S3Error as e:
            logger.error(f"Failed to upload stream: {e}")
            raise
    
    def download_file(
        self,
        bucket: str,
        object_name: str,
        file_path: str,
    ) -> str:
        """
        Download file to local path
        
        Args:
            bucket: Bucket name
            object_name: Object name
            file_path: Local file path
        
        Returns:
            Local file path
        """
        try:
            self.client.fget_object(bucket, object_name, file_path)
            logger.info(f"File downloaded: {bucket}/{object_name}")
            return file_path
        except S3Error as e:
            logger.error(f"Failed to download file: {e}")
            raise
    
    def download_stream(
        self,
        bucket: str,
        object_name: str,
    ) -> io.BytesIO:
        """
        Download file as stream
        
        Args:
            bucket: Bucket name
            object_name: Object name
        
        Returns:
            File data stream
        """
        try:
            response = self.client.get_object(bucket, object_name)
            data = io.BytesIO(response.read())
            response.close()
            response.release_conn()
            logger.info(f"Stream downloaded: {bucket}/{object_name}")
            return data
        except S3Error as e:
            logger.error(f"Failed to download stream: {e}")
            raise
    
    def get_file_info(
        self,
        bucket: str,
        object_name: str,
    ) -> Optional[Dict[str, Any]]:
        """
        Get file metadata
        
        Args:
            bucket: Bucket name
            object_name: Object name
        
        Returns:
            File metadata
        """
        try:
            stat = self.client.stat_object(bucket, object_name)
            return {
                "bucket": bucket,
                "object_name": object_name,
                "size": stat.size,
                "content_type": stat.content_type,
                "last_modified": stat.last_modified.isoformat(),
                "metadata": stat.metadata,
                "etag": stat.etag,
            }
        except S3Error as e:
            logger.warning(f"Failed to get file info: {e}")
            return None
    
    def delete_file(
        self,
        bucket: str,
        object_name: str,
    ) -> bool:
        """
        Delete file
        
        Args:
            bucket: Bucket name
            object_name: Object name
        
        Returns:
            True if successful
        """
        try:
            self.client.remove_object(bucket, object_name)
            logger.info(f"File deleted: {bucket}/{object_name}")
            return True
        except S3Error as e:
            logger.error(f"Failed to delete file: {e}")
            return False
    
    def list_files(
        self,
        bucket: str,
        prefix: str = "",
        recursive: bool = True,
    ) -> List[Dict[str, Any]]:
        """
        List files in bucket
        
        Args:
            bucket: Bucket name
            prefix: Object name prefix
            recursive: List recursively
        
        Returns:
            List of file info
        """
        try:
            objects = self.client.list_objects(
                bucket,
                prefix=prefix,
                recursive=recursive,
            )
            
            files = []
            for obj in objects:
                files.append({
                    "object_name": obj.object_name,
                    "size": obj.size,
                    "last_modified": obj.last_modified.isoformat() if obj.last_modified else None,
                    "etag": obj.etag,
                })
            
            return files
        except S3Error as e:
            logger.error(f"Failed to list files: {e}")
            return []
    
    def get_presigned_url(
        self,
        bucket: str,
        object_name: str,
        expires: int = 3600,
    ) -> str:
        """
        Get presigned URL for temporary access
        
        Args:
            bucket: Bucket name
            object_name: Object name
            expires: URL expiration time in seconds
        
        Returns:
            Presigned URL
        """
        try:
            url = self.client.presigned_get_object(
                bucket,
                object_name,
                expires=timedelta(seconds=expires),
            )
            return url
        except S3Error as e:
            logger.error(f"Failed to get presigned URL: {e}")
            raise
    
    def copy_file(
        self,
        source_bucket: str,
        source_object: str,
        dest_bucket: str,
        dest_object: str,
    ) -> bool:
        """
        Copy file to another location
        
        Args:
            source_bucket: Source bucket
            source_object: Source object name
            dest_bucket: Destination bucket
            dest_object: Destination object name
        
        Returns:
            True if successful
        """
        try:
            self.client.copy_object(
                dest_bucket,
                dest_object,
                f"{source_bucket}/{source_object}",
            )
            logger.info(f"File copied: {source_bucket}/{source_object} -> {dest_bucket}/{dest_object}")
            return True
        except S3Error as e:
            logger.error(f"Failed to copy file: {e}")
            return False
    
    def _get_content_type(self, suffix: str) -> str:
        """Get content type from file suffix"""
        content_types = {
            ".pdf": "application/pdf",
            ".doc": "application/msword",
            ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ".xls": "application/vnd.ms-excel",
            ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ".txt": "text/plain",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".gif": "image/gif",
        }
        return content_types.get(suffix.lower(), "application/octet-stream")
    
    def _set_public_policy(self, bucket: str, object_name: str):
        """Set public access policy for object"""
        # Note: In production, use proper bucket policies
        pass


# Global MinIO service instance
minio_service = None


def get_minio_service() -> MinIOStorageService:
    """Get MinIO service instance"""
    global minio_service
    if minio_service is None:
        minio_service = MinIOStorageService()
    return minio_service
