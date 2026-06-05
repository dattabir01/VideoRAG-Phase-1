"""
Vertex AI service wrapper for embeddings and LLM operations.
"""
from typing import List, Dict, Any, Optional
import vertexai
from vertexai.language_models import TextEmbeddingModel
from vertexai.generative_models import GenerativeModel, GenerationConfig
from google.cloud import discoveryengine_v1beta as discoveryengine
from .logger import get_logger


logger = get_logger(__name__)

_DEFAULT_EMBEDDING_DIM = 768


class VertexAIService:
    """Wrapper for Vertex AI operations"""

    def __init__(
        self,
        project_id: str,
        region: str,
        embedding_model: str = "text-embedding-004",
        generative_model: str = "gemini-1.5-flash",
        embedding_dimensions: int = _DEFAULT_EMBEDDING_DIM,
    ):
        self.project_id = project_id
        self.region = region
        self.embedding_model_name = embedding_model
        self.generative_model_name = generative_model
        self.embedding_dimensions = embedding_dimensions

        vertexai.init(project=project_id, location=region)

        self.embedding_model = TextEmbeddingModel.from_pretrained(embedding_model)
        self.generative_model = GenerativeModel(generative_model)

        logger.info(
            "VertexAI service initialized",
            project=project_id,
            region=region,
            embedding_model=embedding_model,
            generative_model=generative_model
        )

    def generate_embeddings(
        self,
        texts: List[str],
        batch_size: int = 5
    ) -> List[List[float]]:
        """
        Generate embeddings for a list of texts.
        Processes in batches to handle rate limits.
        """
        all_embeddings = []

        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]

            try:
                embeddings = self.embedding_model.get_embeddings(batch)
                all_embeddings.extend([emb.values for emb in embeddings])

                logger.debug(
                    f"Generated embeddings for batch {i // batch_size + 1}",
                    batch_size=len(batch)
                )
            except Exception as e:
                logger.error(
                    f"Error generating embeddings for batch {i // batch_size + 1}",
                    error=str(e)
                )
                # Return zero vectors for failed batches using configured dimension
                all_embeddings.extend([[0.0] * self.embedding_dimensions for _ in batch])

        return all_embeddings

    def generate_text(
        self,
        prompt: str,
        temperature: float = 0.2,
        max_output_tokens: int = 2048,
        top_p: float = 0.95,
        top_k: int = 40,
    ) -> str:
        """Generate text using Gemini model"""
        try:
            generation_config = GenerationConfig(
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                top_p=top_p,
                top_k=top_k,
            )

            response = self.generative_model.generate_content(
                prompt,
                generation_config=generation_config
            )

            logger.debug("Generated text response", prompt_length=len(prompt))

            return response.text

        except Exception as e:
            logger.error("Error generating text", error=str(e))
            raise

    def generate_rag_response(
        self,
        query: str,
        context: List[str],
        temperature: float = 0.2,
        max_output_tokens: int = 2048,
    ) -> Dict[str, Any]:
        """
        Generate RAG response with context.
        Returns both the response and metadata.
        """
        context_text = "\n\n".join([
            f"[Source {i + 1}]:\n{ctx}"
            for i, ctx in enumerate(context)
        ])

        prompt = f"""You are a helpful AI assistant. Answer the user's question based on the provided context. If the context doesn't contain enough information, say so clearly.

Context:
{context_text}

Question: {query}

Answer: Provide a clear, concise answer based only on the information in the context. Cite sources by their numbers [Source N]."""

        try:
            response_text = self.generate_text(
                prompt,
                temperature=temperature,
                max_output_tokens=max_output_tokens
            )

            return {
                "answer": response_text,
                "context_used": len(context),
                "query": query,
            }

        except Exception as e:
            logger.error("Error generating RAG response", error=str(e))
            return {
                "answer": "I apologize, but I encountered an error generating a response.",
                "error": str(e),
                "context_used": len(context),
                "query": query,
            }


class VertexAISearchService:
    """Wrapper for Vertex AI Search (Discovery Engine) operations"""

    def __init__(
        self,
        project_id: str,
        location: str,
        data_store_id: str,
        search_engine_id: str,
    ):
        self.project_id = project_id
        self.location = location
        self.data_store_id = data_store_id
        self.search_engine_id = search_engine_id

        self.client = discoveryengine.SearchServiceClient()

        logger.info(
            "Vertex AI Search service initialized",
            project=project_id,
            location=location,
            data_store=data_store_id
        )

    def search(
        self,
        query: str,
        max_results: int = 5,
    ) -> List[Dict[str, Any]]:
        """
        Search the vector store for relevant documents.
        Returns list of search results with scores.
        """
        try:
            serving_config = (
                f"projects/{self.project_id}/locations/{self.location}/"
                f"collections/default_collection/engines/{self.search_engine_id}/"
                f"servingConfigs/default_config"
            )

            request = discoveryengine.SearchRequest(
                serving_config=serving_config,
                query=query,
                page_size=max_results,
            )

            response = self.client.search(request=request)

            results = []
            for result in response.results:
                doc_data = result.document.derived_struct_data
                snippets = doc_data.get("snippets", [])
                content = snippets[0].get("snippet", "") if snippets else ""
                results.append({
                    "id": result.document.id,
                    "content": content,
                    "score": getattr(result, 'relevance_score', 0.0),
                    "metadata": doc_data.get("metadata", {}),
                })

            logger.info(
                "Search completed",
                query=query,
                results_count=len(results)
            )

            return results

        except Exception as e:
            logger.error("Error performing search", error=str(e))
            return []
