"""
Configuration management for VideoRAG application.
Loads environment variables and GCP-specific configurations.
"""
import os
from typing import Dict, Any
from dataclasses import dataclass
from google.cloud import secretmanager


@dataclass
class Config:
    """Application configuration"""
    
    # GCP Configuration
    project_id: str
    region: str
    environment: str
    
    # Storage Configuration
    document_bucket: str
    embeddings_bucket: str
    processed_bucket: str
    
    # AI Configuration
    gemini_model: str = "gemini-1.5-flash"
    embedding_model: str = "text-embedding-004"
    embedding_dimensions: int = 768
    
    # Vertex AI Search
    search_engine_id: str = ""
    data_store_id: str = ""
    
    # Query Configuration
    max_retrieval_results: int = 5
    chunk_size: int = 1000
    chunk_overlap: int = 200
    
    # Gemini Configuration
    temperature: float = 0.2
    max_output_tokens: int = 2048
    top_p: float = 0.95
    top_k: int = 40
    
    @classmethod
    def from_env(cls) -> "Config":
        """Create configuration from environment variables"""
        return cls(
            project_id=os.getenv("PROJECT_ID", os.getenv("GCP_PROJECT_ID", "")),
            region=os.getenv("REGION", os.getenv("GCP_REGION", "us-central1")),
            environment=os.getenv("ENVIRONMENT", "dev"),
            document_bucket=os.getenv("DOCUMENT_BUCKET", ""),
            embeddings_bucket=os.getenv("EMBEDDINGS_BUCKET", ""),
            processed_bucket=os.getenv("PROCESSED_BUCKET", ""),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-1.5-flash"),
            embedding_model=os.getenv("EMBEDDING_MODEL", "text-embedding-004"),
            embedding_dimensions=int(os.getenv("EMBEDDING_DIMENSIONS", "768")),
            max_retrieval_results=int(os.getenv("MAX_RETRIEVAL_RESULTS", "5")),
            chunk_size=int(os.getenv("CHUNK_SIZE", "1000")),
            chunk_overlap=int(os.getenv("CHUNK_OVERLAP", "200")),
        )
    
    def load_secrets(self) -> Dict[str, Any]:
        """Load secrets from Secret Manager"""
        if not self.project_id:
            return {}
        
        try:
            client = secretmanager.SecretManagerServiceClient()
            secret_name = f"gemini-config-{self.environment}"
            name = f"projects/{self.project_id}/secrets/{secret_name}/versions/latest"
            
            response = client.access_secret_version(request={"name": name})
            import json
            return json.loads(response.payload.data.decode("UTF-8"))
        except Exception as e:
            print(f"Warning: Could not load secrets: {e}")
            return {}
    
    def validate(self) -> None:
        """Validate required configuration"""
        required_fields = ["project_id", "region"]
        missing = [field for field in required_fields if not getattr(self, field)]
        
        if missing:
            raise ValueError(f"Missing required configuration: {', '.join(missing)}")


# Global configuration instance
config = Config.from_env()
