"""
Firestore service wrapper for metadata and query history.
"""
from typing import Dict, Any, List, Optional
from datetime import datetime
from google.cloud import firestore
from ..utils.logger import get_logger


logger = get_logger(__name__)


class FirestoreService:
    """Wrapper for Firestore operations"""
    
    def __init__(self, project_id: str):
        self.project_id = project_id
        self.db = firestore.Client(project=project_id)
        logger.info("Firestore service initialized", project=project_id)
    
    def save_document_metadata(
        self,
        doc_id: str,
        metadata: Dict[str, Any]
    ) -> bool:
        """Save document metadata to Firestore"""
        try:
            doc_ref = self.db.collection('documents').document(doc_id)
            
            data = {
                **metadata,
                'created_at': datetime.utcnow(),
                'updated_at': datetime.utcnow(),
                'status': 'processing',
            }
            
            doc_ref.set(data)
            
            logger.info("Document metadata saved", doc_id=doc_id)
            return True
        
        except Exception as e:
            logger.error(
                "Error saving document metadata",
                doc_id=doc_id,
                error=str(e)
            )
            return False
    
    def update_document_status(
        self,
        doc_id: str,
        status: str,
        additional_data: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Update document processing status"""
        try:
            doc_ref = self.db.collection('documents').document(doc_id)
            
            update_data = {
                'status': status,
                'updated_at': datetime.utcnow(),
            }
            
            if additional_data:
                update_data.update(additional_data)
            
            doc_ref.update(update_data)
            
            logger.info(
                "Document status updated",
                doc_id=doc_id,
                status=status
            )
            return True
        
        except Exception as e:
            logger.error(
                "Error updating document status",
                doc_id=doc_id,
                error=str(e)
            )
            return False
    
    def get_document_metadata(self, doc_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve document metadata"""
        try:
            doc_ref = self.db.collection('documents').document(doc_id)
            doc = doc_ref.get()
            
            if doc.exists:
                return doc.to_dict()
            return None
        
        except Exception as e:
            logger.error(
                "Error retrieving document metadata",
                doc_id=doc_id,
                error=str(e)
            )
            return None
    
    def save_query_history(
        self,
        query: str,
        response: str,
        context_docs: List[str],
        latency_ms: float,
        user_id: Optional[str] = None
    ) -> bool:
        """Save query and response to history"""
        try:
            query_ref = self.db.collection('query_history').document()
            
            data = {
                'query': query,
                'response': response,
                'context_docs': context_docs,
                'latency_ms': latency_ms,
                'timestamp': datetime.utcnow(),
                'user_id': user_id or 'anonymous',
            }
            
            query_ref.set(data)
            
            logger.info("Query history saved", query_id=query_ref.id)
            return True
        
        except Exception as e:
            logger.error(
                "Error saving query history",
                error=str(e)
            )
            return False
    
    def get_query_history(
        self,
        user_id: Optional[str] = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """Retrieve query history"""
        try:
            query = self.db.collection('query_history')
            
            if user_id:
                query = query.where('user_id', '==', user_id)
            
            query = query.order_by(
                'timestamp',
                direction=firestore.Query.DESCENDING
            ).limit(limit)
            
            docs = query.stream()
            
            return [doc.to_dict() for doc in docs]
        
        except Exception as e:
            logger.error(
                "Error retrieving query history",
                error=str(e)
            )
            return []
    
    def save_chunk_metadata(
        self,
        doc_id: str,
        chunk_id: str,
        chunk_data: Dict[str, Any]
    ) -> bool:
        """Save chunk metadata"""
        try:
            chunk_ref = self.db.collection('chunks').document(f"{doc_id}_{chunk_id}")
            
            data = {
                **chunk_data,
                'document_id': doc_id,
                'chunk_id': chunk_id,
                'created_at': datetime.utcnow(),
            }
            
            chunk_ref.set(data)
            
            logger.debug(
                "Chunk metadata saved",
                doc_id=doc_id,
                chunk_id=chunk_id
            )
            return True
        
        except Exception as e:
            logger.error(
                "Error saving chunk metadata",
                doc_id=doc_id,
                chunk_id=chunk_id,
                error=str(e)
            )
            return False
    
    def get_chunks_by_document(self, doc_id: str) -> List[Dict[str, Any]]:
        """Get all chunks for a document"""
        try:
            query = self.db.collection('chunks').where('document_id', '==', doc_id)
            docs = query.stream()
            
            return [doc.to_dict() for doc in docs]
        
        except Exception as e:
            logger.error(
                "Error retrieving chunks",
                doc_id=doc_id,
                error=str(e)
            )
            return []
