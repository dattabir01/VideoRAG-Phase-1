"""
Cloud Function: Text Document Processor
Triggered by file upload to Cloud Storage.
Extracts text, chunks it, and publishes to Pub/Sub for embedding generation.
"""
import os
import json
import tempfile
from pathlib import Path
from typing import Dict, Any
from google.cloud import pubsub_v1
import functions_framework


# Import shared utilities
import sys
sys.path.append('/workspace')
from src.shared.config.settings import config
from src.shared.utils.logger import get_logger, set_correlation_id
from src.shared.utils.text_processor import TextProcessor
from src.shared.utils.storage import StorageService
from src.shared.utils.firestore import FirestoreService


logger = get_logger(__name__)
text_processor = TextProcessor(
    chunk_size=config.chunk_size,
    chunk_overlap=config.chunk_overlap
)
storage_service = StorageService(config.project_id)
firestore_service = FirestoreService(config.project_id)
publisher = pubsub_v1.PublisherClient()


@functions_framework.cloud_event
def process_text_document(cloud_event):
    """
    Process text document from Cloud Storage.
    
    Args:
        cloud_event: CloudEvent with file upload data
    """
    # Extract event data
    data = cloud_event.data
    bucket_name = data['bucket']
    file_name = data['name']
    
    # Set correlation ID
    set_correlation_id(file_name)

    logger.info(
        "Processing document started",
        bucket=bucket_name,
        file=file_name
    )

    # Initialize doc_id before the try block so it's available in the except handler
    doc_id = None

    try:
        # Get file extension
        file_ext = Path(file_name).suffix[1:].lower()
        
        # Check if it's a supported text file
        supported_types = ['txt', 'pdf', 'docx', 'doc', 'html']
        if file_ext not in supported_types:
            logger.info(
                "Skipping non-text file",
                file=file_name,
                extension=file_ext
            )
            return
        
        # Generate document ID
        doc_id = Path(file_name).stem.replace(' ', '_')
        
        # Save initial metadata to Firestore
        metadata = {
            'filename': file_name,
            'bucket': bucket_name,
            'file_type': file_ext,
        }
        firestore_service.save_document_metadata(doc_id, metadata)
        
        # Download file to temp location
        with tempfile.TemporaryDirectory() as temp_dir:
            local_path = os.path.join(temp_dir, Path(file_name).name)
            
            success = storage_service.download_file(
                bucket_name,
                file_name,
                local_path
            )
            
            if not success:
                raise Exception("Failed to download file")
            
            # Extract text
            logger.info("Extracting text", file=file_name)
            raw_text = text_processor.extract_text(local_path, file_ext)
            
            # Clean text
            cleaned_text = text_processor.clean_text(raw_text)
            
            # Chunk text
            logger.info("Chunking text", file=file_name)
            chunks = text_processor.chunk_text(cleaned_text)
            
            logger.info(
                "Text processing completed",
                file=file_name,
                chunks=len(chunks),
                total_chars=len(cleaned_text)
            )
            
            # Update Firestore with processing results
            firestore_service.update_document_status(
                doc_id,
                'chunked',
                {
                    'chunk_count': len(chunks),
                    'total_chars': len(cleaned_text),
                }
            )
            
            # Publish chunks to Pub/Sub for embedding generation
            topic_path = os.getenv('PUBSUB_TOPIC')
            
            for chunk in chunks:
                message_data = {
                    'document_id': doc_id,
                    'chunk_index': chunk['chunk_index'],
                    'text': chunk['text'],
                    'metadata': {
                        **metadata,
                        'chunk_metadata': {
                            'start_sentence': chunk['start_sentence'],
                            'end_sentence': chunk['end_sentence'],
                            'char_count': chunk['char_count'],
                        }
                    }
                }
                
                # Publish to Pub/Sub
                message_bytes = json.dumps(message_data).encode('utf-8')
                future = publisher.publish(topic_path, message_bytes)
                future.result()  # Wait for publish to complete
            
            logger.info(
                "Published chunks to Pub/Sub",
                file=file_name,
                chunks=len(chunks),
                topic=topic_path
            )
            
            # Update status to 'embedding_pending'
            firestore_service.update_document_status(
                doc_id,
                'embedding_pending'
            )
    
    except Exception as e:
        logger.error(
            "Error processing document",
            file=file_name,
            error=str(e)
        )
        
        # Update Firestore with error if doc_id was set before the failure
        if doc_id is not None:
            try:
                firestore_service.update_document_status(
                    doc_id,
                    'error',
                    {'error_message': str(e)}
                )
            except Exception as inner_e:
                logger.error(
                    "Failed to update error status in Firestore",
                    file=file_name,
                    error=str(inner_e)
                )

        raise
