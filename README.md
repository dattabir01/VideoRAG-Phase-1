# VideoRAG Phase-1 — Text RAG on Google Cloud Platform

A production-ready **Retrieval-Augmented Generation (RAG)** pipeline built on GCP.  
Phase 1 covers the full text ingestion, embedding, and query path. Image and video modalities are planned for Phase 2.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Data Flow](#data-flow)
- [Project Structure](#project-structure)
- [Supported Document Formats](#supported-document-formats)
- [API Reference](#api-reference)
- [Configuration](#configuration)
- [Local Development](#local-development)
- [Running Tests](#running-tests)
- [Infrastructure & Deployment](#infrastructure--deployment)
- [GCP Resource Reference](#gcp-resource-reference)
- [IAM Roles](#iam-roles)
- [Monitoring & Logging](#monitoring--logging)
- [Known Limitations & Next Steps](#known-limitations--next-steps)

---

## Overview

VideoRAG Phase-1 ingests text documents from Cloud Storage, chunks and embeds them with Vertex AI, indexes them in Vertex AI Search (Discovery Engine), and exposes a FastAPI query endpoint that retrieves relevant context and generates answers with Gemini 1.5 Flash.

| Capability | Detail |
|---|---|
| Document formats | TXT, PDF, DOCX/DOC, HTML |
| Embedding model | `text-embedding-004` (768 dimensions) |
| Generative model | `gemini-1.5-flash` |
| Vector store | Vertex AI Search (Discovery Engine) |
| Metadata store | Firestore (Native mode) |
| Serving layer | Cloud Run (FastAPI / uvicorn) |
| Processing | Cloud Functions (Gen 2) + Pub/Sub |
| IaC | Terraform >= 1.5 |

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                      Client / App                        │
└───────────────────────────┬─────────────────────────────┘
                            │ HTTPS
                            ▼
┌─────────────────────────────────────────────────────────┐
│              Cloud Run — API Gateway (FastAPI)           │
│  POST /query   GET /health   GET /history               │
└──────┬────────────────────────┬────────────────────────-┘
       │ Vertex AI Search       │ Gemini 1.5 Flash
       ▼                        ▼
┌─────────────┐        ┌────────────────┐
│ Vertex AI   │        │  Vertex AI     │
│ Search      │        │  (Generative)  │
│ (retrieval) │        │  (generation)  │
└─────────────┘        └────────────────┘

                   INGESTION PIPELINE
┌───────────────┐    GCS event    ┌────────────────────────┐
│ Cloud Storage │ ──────────────► │ Cloud Function         │
│ (documents)   │                 │ text_processor         │
└───────────────┘                 │ • extract text         │
                                  │ • clean & chunk        │
                                  │ • save metadata →      │
                                  │   Firestore            │
                                  └──────────┬─────────────┘
                                             │ Pub/Sub
                                             ▼
                                  ┌──────────────────────────┐
                                  │ Cloud Function           │
                                  │ embedding_generator      │
                                  │ • generate embeddings    │
                                  │ • save chunk metadata →  │
                                  │   Firestore              │
                                  │ • index in Vertex AI     │
                                  │   Search                 │
                                  └──────────────────────────┘
```

---

## Data Flow

### Ingestion (async)

1. A document is uploaded to the `{project}-videorag-documents-{env}` Cloud Storage bucket.
2. The `text_processor` Cloud Function fires on the `object.finalized` event.
3. The function downloads the file, extracts raw text, cleans whitespace, and splits it into overlapping chunks (default 1000 chars, 200-char overlap).
4. Initial document metadata (`filename`, `bucket`, `file_type`, status = `processing`) is written to the Firestore `documents` collection.
5. Each chunk is published as a JSON message to the `videorag-embedding-generation-{env}` Pub/Sub topic. Status is updated to `embedding_pending`.
6. The `embedding_generator` Cloud Function fires for each Pub/Sub message.
7. It generates a 768-dimensional embedding via `text-embedding-004`.
8. Chunk metadata (text, embedding dimension, original document metadata) is written to the Firestore `chunks` collection.
9. The embedding is stored in Vertex AI Search. The chunk status is updated to `indexed`.

### Query (synchronous)

1. Client sends `POST /query` with a natural-language question.
2. The API Gateway searches Vertex AI Search for the top-K most relevant chunks.
3. Retrieved chunks are assembled into a prompt and sent to Gemini 1.5 Flash via `generate_rag_response`.
4. The answer, sources, latency, and a request ID are returned to the client.
5. The query + answer are saved to the Firestore `query_history` collection.

---

## Project Structure

```
videorag-phase1/
├── mnt/user-data/outputs/videorag-phase1/      # Primary source tree
│   ├── src/
│   │   ├── functions/
│   │   │   ├── text_processor/
│   │   │   │   ├── main.py                     # Cloud Function entry point
│   │   │   │   └── requirements.txt
│   │   │   └── embedding_generator/
│   │   │       ├── main.py                     # Cloud Function entry point
│   │   │       └── requirements.txt
│   │   ├── services/
│   │   │   └── api_gateway/
│   │   │       ├── main.py                     # FastAPI app (Cloud Run)
│   │   │       └── requirements.txt
│   │   └── shared/
│   │       ├── config/
│   │       │   └── settings.py                 # Config dataclass (env vars)
│   │       └── utils/
│   │           ├── logger.py                   # Structured JSON logger + PII redaction
│   │           ├── firestore.py                # Firestore service wrapper
│   │           ├── storage.py                  # Cloud Storage service wrapper
│   │           ├── text_processor.py           # Text extraction + chunking
│   │           └── vertex_ai.py                # Vertex AI + Discovery Engine wrappers
│   └── infrastructure/
│       └── terraform/
│           ├── main.tf                         # Root module (APIs, networking, storage, compute, monitoring)
│           ├── variables.tf                    # project_id, region, environment
│           └── modules/
│               ├── storage/                    # GCS buckets, Firestore, Artifact Registry
│               ├── compute/                    # Cloud Run, Cloud Functions, Pub/Sub, IAM
│               ├── ai_services/                # Vertex AI Search datastore + engine
│               ├── networking/                 # VPC, serverless connector
│               └── monitoring/                 # Dashboards, alert policies
├── Dockerfile                                  # API Gateway container image
├── requirements.txt                            # Development dependencies
├── test_api.py                                 # Unit tests (8 tests, all mocked)
├── functional_test.py                          # Functional tests (62 checks)
└── README.md
```

---

## Supported Document Formats

| Extension | Parser |
|---|---|
| `.txt` | Built-in `open()` with UTF-8 |
| `.pdf` | PyPDF2 |
| `.docx` / `.doc` | python-docx |
| `.html` | BeautifulSoup4 (lxml parser) |

Files with any other extension uploaded to the documents bucket are silently skipped by the text processor.

---

## API Reference

Base URL (after deployment): `https://videorag-api-{env}-{hash}-uc.a.run.app`

All responses include an `X-Request-ID` header containing a UUID that correlates with Cloud Logging entries.

---

### `GET /health`

Health check used by Cloud Run startup and liveness probes.

**Response `200`**
```json
{
  "status": "healthy",
  "environment": "dev",
  "project_id": "my-gcp-project",
  "timestamp": "2026-06-05T18:00:00.000000+00:00"
}
```

---

### `POST /query`

Submit a natural-language query. Retrieves relevant document chunks and generates a grounded answer.

**Request body**
```json
{
  "query": "What is retrieval-augmented generation?",
  "max_results": 5,
  "user_id": "alice"
}
```

| Field | Type | Required | Constraints | Default |
|---|---|---|---|---|
| `query` | string | Yes | 1–1000 characters | — |
| `max_results` | integer | No | 1–20 | `5` |
| `user_id` | string | No | — | `null` |

**Response `200`**
```json
{
  "query": "What is retrieval-augmented generation?",
  "answer": "Retrieval-Augmented Generation (RAG) is a technique that combines...",
  "sources": [
    {
      "id": "rag_intro_chunk_0",
      "content": "RAG combines a retrieval step with a generative language model...",
      "score": 0.92,
      "metadata": { "filename": "rag_intro.txt" }
    }
  ],
  "latency_ms": 1843.2,
  "request_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

Source `content` is truncated to 500 characters in the response. `score` is the Vertex AI Search relevance score.

**Response `422`** — validation error (empty query, `max_results` out of range, etc.)

**Response `200` — no documents indexed**
```json
{
  "answer": "I couldn't find any relevant information to answer your question.",
  "sources": [],
  ...
}
```

---

### `GET /history`

Retrieve past queries and answers, optionally filtered by user.

**Query parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| `user_id` | string | — | Filter to a specific user |
| `limit` | integer | `10` | Maximum records to return |

**Response `200`**
```json
{
  "history": [
    {
      "query": "What is RAG?",
      "response": "RAG stands for...",
      "timestamp": "2026-06-05T18:00:00+00:00",
      "user_id": "alice",
      "latency_ms": 1843.2
    }
  ],
  "count": 1
}
```

---

## Configuration

All configuration is driven by environment variables. The `Config` dataclass in `src/shared/config/settings.py` reads them at startup.

| Variable | Required | Default | Description |
|---|---|---|---|
| `PROJECT_ID` | Yes | — | GCP project ID |
| `REGION` | No | `us-central1` | GCP region |
| `ENVIRONMENT` | No | `dev` | `dev`, `staging`, or `prod` |
| `DOCUMENT_BUCKET` | Yes | — | GCS bucket for incoming documents |
| `EMBEDDINGS_BUCKET` | No | — | GCS bucket for embedding cache |
| `PROCESSED_BUCKET` | No | — | GCS bucket for processed data |
| `GEMINI_MODEL` | No | `gemini-1.5-flash` | Generative model ID |
| `EMBEDDING_MODEL` | No | `text-embedding-004` | Embedding model ID |
| `EMBEDDING_DIMENSIONS` | No | `768` | Embedding vector dimensions |
| `MAX_RETRIEVAL_RESULTS` | No | `5` | Default search result count |
| `CHUNK_SIZE` | No | `1000` | Max characters per text chunk |
| `CHUNK_OVERLAP` | No | `200` | Overlap characters between chunks |
| `PUBSUB_TOPIC` | Yes (function) | — | Pub/Sub topic ID (text_processor only) |

Secrets (e.g. API keys) are loaded from Secret Manager under the key `gemini-config-{environment}` and merged into the config at startup.

---

## Local Development

### Prerequisites

- Python 3.11+
- GCP credentials (for live GCP calls): `gcloud auth application-default login`

### Setup

```bash
# Clone the repository
git clone <repository-url>
cd videorag-phase1

# Create and activate a virtual environment
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# Install all dependencies
pip install -r requirements.txt
```

### Running the API Gateway Locally

```bash
# Set required environment variables
export PROJECT_ID=my-gcp-project   # Windows: $env:PROJECT_ID="my-gcp-project"
export REGION=us-central1

# Start the server
cd mnt/user-data/outputs/videorag-phase1/src/services/api_gateway
uvicorn main:app --reload --port 8080
```

The interactive API docs will be available at `http://localhost:8080/docs`.

> **Note:** Without GCP credentials, the server will start but requests that hit Vertex AI, Firestore, or Discovery Engine will fail. Use the test suite (below) to exercise all logic locally without credentials.

---

## Running Tests

### Unit Tests (8 tests — fully mocked, no GCP required)

```bash
python -m pytest test_api.py -v
```

Covers all three API endpoints: `/health`, `/query`, `/history`, including validation error paths.

### Functional Tests (62 checks — no GCP required)

```bash
python functional_test.py
```

Exercises every component with real I/O, mocking only the GCP network calls:

| Section | Checks | What is tested |
|---|---|---|
| StructuredLogger | 8 | JSON output, correlation ID, extra fields, ISO timestamps, PII redaction (email + SSN) |
| TextProcessor | 11 | TXT/HTML extraction, `clean_text`, chunking bounds + overlap, metadata, unsupported-type error |
| API Gateway | 18 | All 3 endpoints, happy path, no-results fallback, all validation error cases, header propagation |
| Cloud Function: text_processor | 7 | Full GCS-event pipeline, Pub/Sub publish count, Firestore status updates, non-text skip |
| Cloud Function: embedding_generator | 8 | Pub/Sub message decode, embedder call, Firestore writes, status update, malformed-message error |

---

## Infrastructure & Deployment

### Infrastructure (Terraform)

Terraform manages all GCP resources. The state is stored in a GCS bucket.

```bash
# Authenticate
gcloud auth application-default login
gcloud config set project $PROJECT_ID

# Navigate to Terraform root
cd mnt/user-data/outputs/videorag-phase1/infrastructure/terraform

# Initialise (supply your state bucket)
terraform init -backend-config="bucket=${PROJECT_ID}-tf-state"

# Plan
terraform plan -var="project_id=$PROJECT_ID" -var="environment=dev"

# Apply
terraform apply -var="project_id=$PROJECT_ID" -var="environment=dev"
```

Terraform creates and wires together all resources listed in [GCP Resource Reference](#gcp-resource-reference).

### Deploying the API Gateway (Cloud Run)

```bash
# Build and push the container
docker build -t ${REGION}-docker.pkg.dev/${PROJECT_ID}/videorag-containers-dev/api-gateway:latest .
docker push ${REGION}-docker.pkg.dev/${PROJECT_ID}/videorag-containers-dev/api-gateway:latest

# Deploy to Cloud Run (Terraform manages this in CI; manual deploy below)
gcloud run deploy videorag-api-dev \
  --image ${REGION}-docker.pkg.dev/${PROJECT_ID}/videorag-containers-dev/api-gateway:latest \
  --region $REGION \
  --set-env-vars PROJECT_ID=$PROJECT_ID,REGION=$REGION,ENVIRONMENT=dev
```

### Deploying Cloud Functions

```bash
# Package and deploy text_processor
cd mnt/user-data/outputs/videorag-phase1/src/functions/text_processor
zip -r source.zip .
gsutil cp source.zip gs://${PROJECT_ID}-videorag-documents-dev/functions/text_processor/

# Package and deploy embedding_generator
cd ../embedding_generator
zip -r source.zip .
gsutil cp source.zip gs://${PROJECT_ID}-videorag-documents-dev/functions/embedding_generator/
```

Terraform's `google_cloudfunctions2_function` resources will redeploy on the next `terraform apply`.

### Verify Deployment

```bash
API_URL=$(gcloud run services describe videorag-api-dev \
  --region $REGION --format 'value(status.url)')

# Health check
curl $API_URL/health

# Upload a document and query it
gsutil cp my_document.pdf gs://${PROJECT_ID}-videorag-documents-dev/
# Wait ~30 seconds for processing, then:
curl -X POST $API_URL/query \
  -H "Content-Type: application/json" \
  -d '{"query": "Summarise the document", "max_results": 5}'
```

---

## GCP Resource Reference

### Cloud Storage Buckets

| Bucket | Purpose | Retention |
|---|---|---|
| `{project}-videorag-documents-{env}` | Incoming documents (triggers text_processor) | Moves to NEARLINE after 90 days, COLDLINE after 1 year |
| `{project}-videorag-embeddings-{env}` | Embedding cache | Auto-deleted after 30 days |
| `{project}-videorag-processed-{env}` | Processed output data | Versioned, no auto-delete |

### Firestore Collections

| Collection | Contents |
|---|---|
| `documents` | One document per uploaded file. Fields: `filename`, `bucket`, `file_type`, `status`, `chunk_count`, `created_at`, `updated_at` |
| `chunks` | One document per text chunk. Fields: `document_id`, `chunk_id`, `text`, `embedding_dim`, `metadata`, `created_at` |
| `query_history` | One document per query. Fields: `query`, `response`, `context_docs`, `latency_ms`, `timestamp`, `user_id` |

Document status lifecycle: `processing` → `chunked` → `embedding_pending` → `indexed` (or `error`)

### Pub/Sub Topics

| Topic | Publisher | Subscriber |
|---|---|---|
| `videorag-embedding-generation-{env}` | `text_processor` function | `embedding_generator` function |
| `videorag-document-processing-{env}` | Reserved for Phase 2 | — |

### Cloud Run: API Gateway

| Setting | Value |
|---|---|
| CPU | 4 vCPU |
| Memory | 8 Gi |
| Request timeout | 300 s |
| Min instances | 1 (prod) / 0 (dev, staging) |
| Max instances | Configurable via Terraform |
| Startup probe | `GET /health` — 10s delay, 5s period, 3 failures |
| Liveness probe | `GET /health` — 30s period, 3 failures |

### Cloud Functions

| Function | Trigger | Memory | Timeout | Entry point |
|---|---|---|---|---|
| `videorag-text-processor-{env}` | GCS `object.finalized` on documents bucket | 2 Gi | 540 s | `process_text_document` |
| `videorag-embedding-generator-{env}` | Pub/Sub `videorag-embedding-generation-{env}` | 4 Gi | 540 s | `generate_embeddings` |

### GCP APIs Enabled by Terraform

`run`, `cloudfunctions`, `cloudbuild`, `storage`, `firestore`, `aiplatform`, `secretmanager`, `cloudscheduler`, `pubsub`, `logging`, `monitoring`, `cloudtrace`, `artifactregistry`, `speech`, `vision`

---

## IAM Roles

### API Gateway Service Account (`videorag-api-{env}`)

| Role | Purpose |
|---|---|
| `roles/aiplatform.user` | Call Vertex AI embeddings and Gemini |
| `roles/storage.objectViewer` | Read documents from Cloud Storage |
| `roles/datastore.user` | Read/write Firestore |
| `roles/discoveryengine.editor` | Query Vertex AI Search |
| `roles/secretmanager.secretAccessor` | Read secrets from Secret Manager |

### Cloud Functions Service Account (`videorag-functions-{env}`)

| Role | Purpose |
|---|---|
| `roles/storage.objectAdmin` | Download documents, write processed data |
| `roles/aiplatform.user` | Generate embeddings via Vertex AI |
| `roles/datastore.user` | Write metadata and status to Firestore |
| `roles/pubsub.publisher` | Publish chunk messages to Pub/Sub |

> **Production note:** Cloud Run public access (`allUsers → roles/run.invoker`) is granted only on `dev` and `staging`. Enable Cloud IAP or a custom auth layer for production.

---

## Monitoring & Logging

### Structured Logs

Every component emits JSON-structured logs with the following fields:

```json
{
  "timestamp": "2026-06-05T18:00:00.000000+00:00",
  "severity": "INFO",
  "message": "Query processed successfully",
  "correlation_id": "550e8400-e29b-41d4-a716-446655440000",
  "query": "What is RAG?",
  "latency_ms": 1843.2,
  "sources_used": 3
}
```

The `correlation_id` is a UUID generated per HTTP request (API Gateway) or derived from the document name / chunk index (Cloud Functions). It flows through every log line in a request, enabling end-to-end tracing in Cloud Logging.

### PII Redaction

The logger automatically redacts common PII patterns before writing:

| Pattern | Replacement |
|---|---|
| Email addresses | `[EMAIL]` |
| Social Security Numbers (`NNN-NN-NNNN`) | `[SSN]` |
| 16-digit card numbers | `[CARD]` |

### Querying Logs

```bash
# API Gateway logs
gcloud logging read \
  "resource.type=cloud_run_revision AND resource.labels.service_name=videorag-api-dev" \
  --limit 100 --format json

# text_processor function logs
gcloud logging read \
  "resource.type=cloud_function AND resource.labels.function_name=videorag-text-processor-dev" \
  --limit 50

# All errors across the system
gcloud logging read "severity=ERROR" --limit 50
```

### Terraform Monitoring Module

The monitoring module provisions:
- A Cloud Monitoring dashboard tracking request latency, error rates, and Cloud Function execution counts
- Alert policies for elevated error rates and function timeouts

---

## Known Limitations & Next Steps

### Current Limitations (Phase 1)

- **Text only.** Images, audio, and video are not processed in this phase.
- **No authentication.** The API is publicly accessible on `dev`/`staging`. Add Cloud IAP or a JWT middleware before exposing to users.
- **Vertex AI Search indexing is not instantaneous.** There may be a delay of up to a few minutes between a document being processed and it appearing in search results.
- **Chunk completion tracking is approximate.** The embedding generator marks each chunk as `indexed` individually. There is no atomic "all chunks done" signal; document-level `indexed` status reflects the last chunk processed.
- **CORS is open (`allow_origins=["*"]`).** Restrict to known origins in production.

### Phase 2 Roadmap

- Add image ingestion pipeline (Cloud Vision API → embeddings)
- Add video ingestion pipeline (speech-to-text + frame extraction)
- Multi-modal embeddings and unified vector store
- Authentication layer (Cloud IAP / JWT)
- Streaming query responses (Server-Sent Events)
- Document deduplication and version management
