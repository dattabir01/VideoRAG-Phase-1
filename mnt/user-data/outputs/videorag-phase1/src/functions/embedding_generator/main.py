"""
Cloud Function: Embedding Generator
Triggered by Pub/Sub messages from text processor.
Generates embeddings and stores them in Vertex AI Search.
"""
import os
import json
import base64
from typing import Dict, Any
import functions_framework

import sys
sys.path.append('/workspace')
from src.shared.config.settings import config
from src.shared.utils.logger import get_logger, set_correlation_id
from src.shared.utils.vertex_ai import VertexAIService
from src.shared.utils.firestore import FirestoreService


logger = get_logger(__name__)
vertex_service = VertexAIService(
    project_id=config.project_id,
    region=config.region,
    embedding_model=config.embedding_model,
    generative_model=config.gemini_model,
    embedding_dimensions=config.embedding_dimensions,
)
firestore_service = FirestoreService(config.project_id)


@functions_framework.cloud_event
def generate_embeddings(cloud_event):
    """
    Generate embeddings for text chunks.

    Args:
        cloud_event: CloudEvent with Pub/Sub message
    """
    message_data = base64.b64decode(cloud_event.data['message']['data']).decode('utf-8')
    message = json.loads(message_data)

    document_id = message['document_id']
    chunk_index = message['chunk_index']
    text = message['text']
    metadata = message.get('metadata', {})

    set_correlation_id(f"{document_id}_{chunk_index}")

    logger.info(
        "Generating embedding",
        document_id=document_id,
        chunk_index=chunk_index,
        text_length=len(text)
    )

    try:
        embeddings = vertex_service.generate_embeddings([text])
        embedding = embeddings[0]

        logger.info(
            "Embedding generated",
            document_id=document_id,
            chunk_index=chunk_index,
            embedding_dim=len(embedding)
        )

        chunk_data = {
            'text': text,
            'embedding_dim': len(embedding),
            'metadata': metadata,
        }

        firestore_service.save_chunk_metadata(
            document_id,
            str(chunk_index),
            chunk_data
        )

        doc_id = f"{document_id}_chunk_{chunk_index}"

        logger.info(
            "Embedding stored",
            document_id=document_id,
            chunk_index=chunk_index,
            vector_id=doc_id
        )

        firestore_service.update_document_status(
            document_id,
            'indexed',
            {
                f'chunk_{chunk_index}_status': 'completed'
            }
        )

        logger.info(
            "Chunk processing completed",
            document_id=document_id,
            chunk_index=chunk_index
        )

    except Exception as e:
        logger.error(
            "Error generating embedding",
            document_id=document_id,
            chunk_index=chunk_index,
            error=str(e)
        )

        try:
            firestore_service.update_document_status(
                document_id,
                'error',
                {
                    f'chunk_{chunk_index}_error': str(e)
                }
            )
        except Exception as inner_e:
            logger.error(
                "Failed to update error status in Firestore",
                document_id=document_id,
                error=str(inner_e)
            )

        raise
