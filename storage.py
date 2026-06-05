"""
Cloud Storage service wrapper for file operations.
"""
from typing import Optional, List, BinaryIO
from pathlib import Path
from google.cloud import storage
from ..utils.logger import get_logger


logger = get_logger(__name__)


class StorageService:
    """Wrapper for Cloud Storage operations"""
    
    def __init__(self, project_id: str):
        self.project_id = project_id
        self.client = storage.Client(project=project_id)
        logger.info("Storage service initialized", project=project_id)
    
    def download_file(
        self,
        bucket_name: str,
        blob_name: str,
        destination_path: str
    ) -> bool:
        """Download a file from Cloud Storage"""
        try:
            bucket = self.client.bucket(bucket_name)
            blob = bucket.blob(blob_name)
            
            # Create parent directories if they don't exist
            Path(destination_path).parent.mkdir(parents=True, exist_ok=True)
            
            blob.download_to_filename(destination_path)
            
            logger.info(
                "File downloaded",
                bucket=bucket_name,
                blob=blob_name,
                destination=destination_path
            )
            return True
        
        except Exception as e:
            logger.error(
                "Error downloading file",
                bucket=bucket_name,
                blob=blob_name,
                error=str(e)
            )
            return False
    
    def upload_file(
        self,
        bucket_name: str,
        source_path: str,
        destination_blob_name: str,
        content_type: Optional[str] = None
    ) -> bool:
        """Upload a file to Cloud Storage"""
        try:
            bucket = self.client.bucket(bucket_name)
            blob = bucket.blob(destination_blob_name)
            
            if content_type:
                blob.content_type = content_type
            
            blob.upload_from_filename(source_path)
            
            logger.info(
                "File uploaded",
                bucket=bucket_name,
                source=source_path,
                destination=destination_blob_name
            )
            return True
        
        except Exception as e:
            logger.error(
                "Error uploading file",
                bucket=bucket_name,
                source=source_path,
                error=str(e)
            )
            return False
    
    def upload_from_string(
        self,
        bucket_name: str,
        destination_blob_name: str,
        data: str,
        content_type: str = "text/plain"
    ) -> bool:
        """Upload string data to Cloud Storage"""
        try:
            bucket = self.client.bucket(bucket_name)
            blob = bucket.blob(destination_blob_name)
            blob.content_type = content_type
            
            blob.upload_from_string(data)
            
            logger.info(
                "String data uploaded",
                bucket=bucket_name,
                destination=destination_blob_name,
                size=len(data)
            )
            return True
        
        except Exception as e:
            logger.error(
                "Error uploading string data",
                bucket=bucket_name,
                error=str(e)
            )
            return False
    
    def list_blobs(
        self,
        bucket_name: str,
        prefix: Optional[str] = None,
        delimiter: Optional[str] = None
    ) -> List[str]:
        """List blobs in a bucket"""
        try:
            bucket = self.client.bucket(bucket_name)
            blobs = bucket.list_blobs(prefix=prefix, delimiter=delimiter)
            
            blob_names = [blob.name for blob in blobs]
            
            logger.debug(
                "Listed blobs",
                bucket=bucket_name,
                count=len(blob_names),
                prefix=prefix
            )
            
            return blob_names
        
        except Exception as e:
            logger.error(
                "Error listing blobs",
                bucket=bucket_name,
                error=str(e)
            )
            return []
    
    def delete_blob(self, bucket_name: str, blob_name: str) -> bool:
        """Delete a blob from Cloud Storage"""
        try:
            bucket = self.client.bucket(bucket_name)
            blob = bucket.blob(blob_name)
            blob.delete()
            
            logger.info(
                "Blob deleted",
                bucket=bucket_name,
                blob=blob_name
            )
            return True
        
        except Exception as e:
            logger.error(
                "Error deleting blob",
                bucket=bucket_name,
                blob=blob_name,
                error=str(e)
            )
            return False
    
    def blob_exists(self, bucket_name: str, blob_name: str) -> bool:
        """Check if a blob exists"""
        try:
            bucket = self.client.bucket(bucket_name)
            blob = bucket.blob(blob_name)
            return blob.exists()
        except Exception as e:
            logger.error(
                "Error checking blob existence",
                bucket=bucket_name,
                blob=blob_name,
                error=str(e)
            )
            return False
    
    def get_blob_metadata(self, bucket_name: str, blob_name: str) -> dict:
        """Get metadata for a blob"""
        try:
            bucket = self.client.bucket(bucket_name)
            blob = bucket.blob(blob_name)
            blob.reload()
            
            return {
                "name": blob.name,
                "size": blob.size,
                "content_type": blob.content_type,
                "created": blob.time_created,
                "updated": blob.updated,
                "md5_hash": blob.md5_hash,
            }
        except Exception as e:
            logger.error(
                "Error getting blob metadata",
                bucket=bucket_name,
                blob=blob_name,
                error=str(e)
            )
            return {}
