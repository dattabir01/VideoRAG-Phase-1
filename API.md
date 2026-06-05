# VideoRAG API Documentation

## Base URL

```
https://videorag-api-{environment}-{hash}.run.app
```

## Authentication

Phase 1 uses no authentication (development only). Production deployments should implement:
- IAM-based authentication
- API keys
- OAuth 2.0

## Endpoints

### 1. Health Check

Check API health status.

**Endpoint:** `GET /health`

**Response:**
```json
{
  "status": "healthy",
  "environment": "dev",
  "project_id": "your-project-id",
  "timestamp": "2025-11-03T10:30:00Z"
}
```

**Status Codes:**
- `200 OK`: Service is healthy
- `503 Service Unavailable`: Service is unhealthy

---

### 2. Process Query

Submit a natural language query and receive an AI-generated answer with sources.

**Endpoint:** `POST /query`

**Request Body:**
```json
{
  "query": "What is the main topic of the document?",
  "max_results": 5,
  "user_id": "optional-user-id"
}
```

**Parameters:**
- `query` (string, required): User's natural language question (1-1000 characters)
- `max_results` (integer, optional): Number of source documents to retrieve (1-20, default: 5)
- `user_id` (string, optional): User identifier for query history

**Response:**
```json
{
  "query": "What is the main topic of the document?",
  "answer": "Based on the provided context, the main topic is...",
  "sources": [
    {
      "id": "document_id_chunk_0",
      "content": "Excerpt from the relevant document...",
      "score": 0.8542,
      "metadata": {
        "filename": "document.pdf",
        "file_type": "pdf",
        "chunk_index": 0
      }
    }
  ],
  "latency_ms": 3250.5,
  "request_id": "uuid-v4-here"
}
```

**Response Fields:**
- `query`: Original user query
- `answer`: AI-generated answer based on retrieved context
- `sources`: Array of source documents used
  - `id`: Unique document chunk identifier
  - `content`: Relevant excerpt (truncated to 500 chars)
  - `score`: Relevance score (0-1, higher is better)
  - `metadata`: Document metadata
- `latency_ms`: Total processing time in milliseconds
- `request_id`: Unique request identifier for tracing

**Status Codes:**
- `200 OK`: Query processed successfully
- `400 Bad Request`: Invalid request parameters
- `500 Internal Server Error`: Server error during processing

**Example cURL:**
```bash
curl -X POST https://your-api-url/query \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What are the key findings?",
    "max_results": 3
  }'
```

---

### 3. Query History

Retrieve query history for a user.

**Endpoint:** `GET /history`

**Query Parameters:**
- `user_id` (string, optional): Filter by user ID
- `limit` (integer, optional): Number of results (default: 10, max: 50)

**Response:**
```json
{
  "history": [
    {
      "query": "What is machine learning?",
      "response": "Machine learning is...",
      "context_docs": ["doc_1", "doc_2"],
      "latency_ms": 2500.0,
      "timestamp": "2025-11-03T10:30:00Z",
      "user_id": "user-123"
    }
  ],
  "count": 1
}
```

**Status Codes:**
- `200 OK`: History retrieved successfully
- `500 Internal Server Error`: Error retrieving history

**Example cURL:**
```bash
curl https://your-api-url/history?user_id=user-123&limit=10
```

---

## Error Responses

All error responses follow this format:

```json
{
  "detail": "Error message describing what went wrong",
  "request_id": "uuid-v4-here"
}
```

### Common Error Codes

| Code | Meaning | Typical Causes |
|------|---------|----------------|
| 400 | Bad Request | Invalid query parameters, missing required fields |
| 404 | Not Found | Endpoint doesn't exist |
| 429 | Too Many Requests | Rate limit exceeded |
| 500 | Internal Server Error | Server-side processing error |
| 503 | Service Unavailable | Service is down or overloaded |

---

## Rate Limits

**Current Limits (Phase 1):**
- 100 requests per minute per IP
- 1000 requests per hour per IP

**Response Headers:**
- `X-RateLimit-Limit`: Maximum requests allowed
- `X-RateLimit-Remaining`: Requests remaining in window
- `X-RateLimit-Reset`: Unix timestamp when limit resets

---

## Response Times

**Target Latency:**
- P50: < 3 seconds
- P95: < 8 seconds
- P99: < 10 seconds

**Factors Affecting Latency:**
- Query complexity
- Number of results requested
- Document corpus size
- Gemini API response time
- Cold start (first request after idle period)

---

## Best Practices

### Query Optimization

1. **Be Specific**: More specific queries yield better results
   ```json
   // Good
   {"query": "What are the three main benefits of renewable energy mentioned?"}
   
   // Less effective
   {"query": "benefits"}
   ```

2. **Adjust max_results**: More results = higher latency
   - Use 3-5 for quick responses
   - Use 10-15 for comprehensive answers

3. **Handle No Results**: Check if sources array is empty
   ```json
   {
     "answer": "I couldn't find any relevant information...",
     "sources": []
   }
   ```

### Error Handling

```javascript
try {
  const response = await fetch('https://api-url/query', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({query: 'your query'})
  });
  
  if (!response.ok) {
    const error = await response.json();
    console.error('Query failed:', error.detail);
    // Handle error appropriately
  }
  
  const data = await response.json();
  // Process successful response
} catch (error) {
  console.error('Network error:', error);
}
```

### Monitoring

Track these metrics for your application:

- Query latency (avg, p95, p99)
- Error rate
- Empty result rate
- Query distribution

---

## Interactive Documentation

The API also provides interactive documentation at:

**Swagger UI:** `https://your-api-url/docs`
**ReDoc:** `https://your-api-url/redoc`

---

## SDKs and Client Libraries

### Python Example

```python
import requests

API_URL = "https://your-api-url"

def query_videorag(query: str, max_results: int = 5):
    response = requests.post(
        f"{API_URL}/query",
        json={
            "query": query,
            "max_results": max_results
        }
    )
    response.raise_for_status()
    return response.json()

# Usage
result = query_videorag("What is AI?")
print(f"Answer: {result['answer']}")
print(f"Sources used: {len(result['sources'])}")
```

### JavaScript Example

```javascript
async function queryVideoRAG(query, maxResults = 5) {
  const response = await fetch('https://your-api-url/query', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      query: query,
      max_results: maxResults
    })
  });
  
  if (!response.ok) {
    throw new Error(`API error: ${response.statusText}`);
  }
  
  return await response.json();
}

// Usage
queryVideoRAG('What is machine learning?')
  .then(result => {
    console.log('Answer:', result.answer);
    console.log('Latency:', result.latency_ms, 'ms');
  })
  .catch(error => console.error('Error:', error));
```

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0.0 | Nov 2025 | Initial Phase-1 release (text-only) |

---

## Support

For API issues or questions:
- Check logs: `gcloud logging read "resource.type=cloud_run_revision"`
- Review metrics in Cloud Monitoring
- Contact: support@your-domain.com
