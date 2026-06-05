"""
API Gateway Service - FastAPI application for query handling.
Orchestrates RAG pipeline: query -> retrieval -> generation -> response.
"""
import os
import time
import uuid
from typing import Dict, Any, List, Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import uvicorn

# Import shared utilities
import sys
sys.path.append('/workspace')
from src.shared.config.settings import config
from src.shared.utils.logger import get_logger, set_correlation_id, get_correlation_id
from src.shared.utils.vertex_ai import VertexAIService, VertexAISearchService
from src.shared.utils.firestore import FirestoreService


# Initialize services at module level
vertex_service = None
search_service = None
firestore_service = None
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize services on startup"""
    global vertex_service, search_service, firestore_service
    
    # Validate configuration
    config.validate()
    
    # Initialize services
    vertex_service = VertexAIService(
        project_id=config.project_id,
        region=config.region,
        embedding_model=config.embedding_model,
        generative_model=config.gemini_model
    )
    
    # Note: search_engine_id and data_store_id should be set in config
    # For now, we'll use placeholder values
    search_service = VertexAISearchService(
        project_id=config.project_id,
        location="global",
        data_store_id=config.data_store_id or "videorag-datastore",
        search_engine_id=config.search_engine_id or "videorag-search"
    )
    
    firestore_service = FirestoreService(config.project_id)
    
    logger.info("API Gateway initialized", environment=config.environment)
    
    yield
    
    logger.info("API Gateway shutdown")


# Initialize FastAPI app
app = FastAPI(
    title="VideoRAG API Gateway",
    description="Multi-Modal RAG System - Phase 1 (Text Only)",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request/Response Models
class QueryRequest(BaseModel):
    """Query request model"""
    query: str = Field(..., description="User query", min_length=1, max_length=1000)
    max_results: int = Field(5, description="Maximum results to retrieve", ge=1, le=20)
    user_id: Optional[str] = Field(None, description="Optional user ID")


class SourceDocument(BaseModel):
    """Source document model"""
    id: str
    content: str
    score: float
    metadata: Dict[str, Any] = {}


class QueryResponse(BaseModel):
    """Query response model"""
    query: str
    answer: str
    sources: List[SourceDocument]
    latency_ms: float
    request_id: str


class HealthResponse(BaseModel):
    """Health check response"""
    status: str
    environment: str
    project_id: str
    timestamp: str


# Middleware for request tracking
@app.middleware("http")
async def add_correlation_id(request: Request, call_next):
    """Add correlation ID to all requests"""
    request_id = str(uuid.uuid4())
    set_correlation_id(request_id)
    
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    
    return response


# Health check endpoint
@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint"""
    from datetime import datetime, timezone

    return HealthResponse(
        status="healthy",
        environment=config.environment,
        project_id=config.project_id,
        timestamp=datetime.now(timezone.utc).isoformat()
    )


# Query endpoint
@app.post("/query", response_model=QueryResponse)
async def process_query(request: QueryRequest):
    """
    Process a user query and return RAG response.
    
    Steps:
    1. Retrieve relevant documents using Vertex AI Search
    2. Generate response using Gemini with retrieved context
    3. Return response with sources and metadata
    """
    start_time = time.time()
    request_id = get_correlation_id()
    
    logger.info(
        "Query received",
        query=request.query,
        max_results=request.max_results,
        user_id=request.user_id
    )
    
    try:
        # Step 1: Retrieve relevant documents
        logger.debug("Retrieving documents", query=request.query)
        
        search_results = search_service.search(
            query=request.query,
            max_results=request.max_results
        )
        
        if not search_results:
            logger.warning("No search results found", query=request.query)
            return QueryResponse(
                query=request.query,
                answer="I couldn't find any relevant information to answer your question.",
                sources=[],
                latency_ms=(time.time() - start_time) * 1000,
                request_id=request_id
            )
        
        logger.info(
            "Documents retrieved",
            count=len(search_results),
            query=request.query
        )
        
        # Step 2: Generate RAG response
        context_texts = [result['content'] for result in search_results]
        
        logger.debug("Generating response", query=request.query)
        
        rag_response = vertex_service.generate_rag_response(
            query=request.query,
            context=context_texts,
            temperature=config.temperature,
            max_output_tokens=config.max_output_tokens
        )
        
        # Step 3: Format sources
        sources = [
            SourceDocument(
                id=result['id'],
                content=result['content'][:500],  # Truncate for response
                score=result['score'],
                metadata=result.get('metadata', {})
            )
            for result in search_results
        ]
        
        latency_ms = (time.time() - start_time) * 1000
        
        # Step 4: Save to query history
        firestore_service.save_query_history(
            query=request.query,
            response=rag_response['answer'],
            context_docs=[s.id for s in sources],
            latency_ms=latency_ms,
            user_id=request.user_id
        )
        
        logger.info(
            "Query processed successfully",
            query=request.query,
            latency_ms=latency_ms,
            sources_used=len(sources)
        )
        
        return QueryResponse(
            query=request.query,
            answer=rag_response['answer'],
            sources=sources,
            latency_ms=latency_ms,
            request_id=request_id
        )
    
    except Exception as e:
        latency_ms = (time.time() - start_time) * 1000
        
        logger.error(
            "Error processing query",
            query=request.query,
            error=str(e),
            latency_ms=latency_ms
        )
        
        raise HTTPException(
            status_code=500,
            detail=f"Error processing query: {str(e)}"
        )


# Query history endpoint
@app.get("/history")
async def get_query_history(user_id: Optional[str] = None, limit: int = 10):
    """Get query history for a user"""
    try:
        history = firestore_service.get_query_history(
            user_id=user_id,
            limit=limit
        )
        
        return {"history": history, "count": len(history)}
    
    except Exception as e:
        logger.error("Error retrieving query history", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Error retrieving history: {str(e)}"
        )


# Exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Global exception handler"""
    logger.error(
        "Unhandled exception",
        path=request.url.path,
        error=str(exc)
    )
    
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "request_id": get_correlation_id()}
    )


if __name__ == "__main__":
    # For local development
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8080")),
        log_level="info"
    )
