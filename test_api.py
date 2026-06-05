"""
Unit tests for API Gateway service
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import Mock, patch, MagicMock
import sys
import os

# Resolve project source roots
_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC_ROOT = os.path.join(_HERE, "mnt", "user-data", "outputs", "videorag-phase1")
_API_DIR = os.path.join(_SRC_ROOT, "src", "services", "api_gateway")

sys.path.insert(0, _SRC_ROOT)   # makes `src.shared.*` importable
sys.path.insert(0, _API_DIR)    # makes `from main import app` work

# Set minimal env vars so Config.from_env() and config.validate() succeed
os.environ.setdefault("PROJECT_ID", "test-project")
os.environ.setdefault("REGION", "us-central1")
os.environ.setdefault("DOCUMENT_BUCKET", "test-docs")
os.environ.setdefault("EMBEDDINGS_BUCKET", "test-embeddings")
os.environ.setdefault("PROCESSED_BUCKET", "test-processed")

# Mock GCP clients before any imports touch them
mock_vertex = MagicMock()
mock_search = MagicMock()
mock_firestore = MagicMock()

with patch('src.shared.utils.vertex_ai.VertexAIService', return_value=mock_vertex), \
     patch('src.shared.utils.vertex_ai.VertexAISearchService', return_value=mock_search), \
     patch('src.shared.utils.firestore.FirestoreService', return_value=mock_firestore):
    from main import app


client = TestClient(app)


class TestHealthEndpoint:
    """Tests for health check endpoint"""
    
    def test_health_check_returns_200(self):
        """Test that health endpoint returns 200 OK"""
        response = client.get("/health")
        assert response.status_code == 200
    
    def test_health_check_response_structure(self):
        """Test health check response has correct structure"""
        response = client.get("/health")
        data = response.json()
        
        assert "status" in data
        assert "environment" in data
        assert "project_id" in data
        assert "timestamp" in data
        assert data["status"] == "healthy"


class TestQueryEndpoint:
    """Tests for query processing endpoint"""
    
    @patch('main.search_service')
    @patch('main.vertex_service')
    @patch('main.firestore_service')
    def test_query_with_valid_input(
        self,
        mock_fs,
        mock_vertex,
        mock_search
    ):
        """Test query endpoint with valid input"""
        # Setup mocks
        mock_search.search.return_value = [
            {
                'id': 'doc_1',
                'content': 'Sample content',
                'score': 0.85,
                'metadata': {}
            }
        ]
        
        mock_vertex.generate_rag_response.return_value = {
            'answer': 'This is a sample answer',
            'context_used': 1
        }
        
        mock_fs.save_query_history.return_value = True
        
        # Make request
        response = client.post(
            "/query",
            json={"query": "What is AI?", "max_results": 5}
        )
        
        # Assertions
        assert response.status_code == 200
        data = response.json()
        assert "answer" in data
        assert "sources" in data
        assert "latency_ms" in data
        assert "request_id" in data
    
    def test_query_with_invalid_input(self):
        """Test query endpoint with invalid input"""
        response = client.post(
            "/query",
            json={"query": ""}  # Empty query
        )
        assert response.status_code == 422  # Validation error
    
    def test_query_with_missing_field(self):
        """Test query endpoint with missing required field"""
        response = client.post(
            "/query",
            json={"max_results": 5}  # Missing query
        )
        assert response.status_code == 422
    
    @patch('main.search_service')
    @patch('main.firestore_service')
    def test_query_with_no_results(self, mock_fs, mock_search):
        """Test query when no documents are found"""
        mock_search.search.return_value = []
        mock_fs.save_query_history.return_value = True
        
        response = client.post(
            "/query",
            json={"query": "What is AI?"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data["sources"]) == 0
        assert "couldn't find any relevant information" in data["answer"].lower()


class TestQueryHistoryEndpoint:
    """Tests for query history endpoint"""
    
    @patch('main.firestore_service')
    def test_get_history_without_user_id(self, mock_fs):
        """Test getting query history without user filter"""
        mock_fs.get_query_history.return_value = [
            {
                'query': 'test query',
                'response': 'test response',
                'timestamp': '2025-11-03T00:00:00Z'
            }
        ]
        
        response = client.get("/history")
        
        assert response.status_code == 200
        data = response.json()
        assert "history" in data
        assert "count" in data
    
    @patch('main.firestore_service')
    def test_get_history_with_user_id(self, mock_fs):
        """Test getting query history with user filter"""
        mock_fs.get_query_history.return_value = []
        
        response = client.get("/history?user_id=user-123&limit=5")
        
        assert response.status_code == 200
        data = response.json()
        assert data["count"] == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
