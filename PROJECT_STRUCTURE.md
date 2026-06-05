# VideoRAG Phase-1 Project Structure

## Directory Overview

```
videorag-phase1/
├── infrastructure/          # Infrastructure as Code
│   └── terraform/
│       ├── modules/        # Reusable Terraform modules
│       └── environments/   # Environment-specific configs
├── src/                    # Application source code
│   ├── functions/          # Cloud Functions
│   ├── services/           # Cloud Run services
│   └── shared/             # Shared libraries
├── config/                 # Configuration files
├── scripts/                # Automation scripts
├── tests/                  # Test suite
├── docs/                   # Documentation
└── .github/                # CI/CD workflows
```

## Detailed Structure

### Infrastructure (`infrastructure/`)

Infrastructure is defined using Terraform with a modular approach:

```
infrastructure/terraform/
├── main.tf                 # Root module
├── variables.tf            # Root variables
├── modules/
│   ├── networking/         # VPC, subnets, NAT
│   │   ├── main.tf
│   │   └── variables.tf
│   ├── storage/            # Cloud Storage, Firestore, Artifact Registry
│   │   ├── main.tf
│   │   └── variables.tf
│   ├── ai_services/        # Vertex AI configuration
│   │   ├── main.tf
│   │   └── variables.tf
│   ├── compute/            # Cloud Run, Cloud Functions
│   │   ├── main.tf
│   │   └── variables.tf
│   └── monitoring/         # Monitoring, alerts, dashboards
│       ├── main.tf
│       └── variables.tf
└── environments/
    ├── dev/
    │   ├── main.tf
    │   ├── variables.tf
    │   └── terraform.tfvars.example
    ├── staging/
    └── prod/
```

**Key Files:**
- `main.tf`: Defines resources and module connections
- `variables.tf`: Input variables for modules
- `terraform.tfvars`: Environment-specific values (gitignored)

### Application Source (`src/`)

#### Cloud Functions (`src/functions/`)

```
src/functions/
├── text_processor/         # Document text extraction and chunking
│   ├── main.py            # Entry point: process_text_document()
│   └── requirements.txt
└── embedding_generator/    # Embedding generation and indexing
    ├── main.py            # Entry point: generate_embeddings()
    └── requirements.txt
```

**text_processor/main.py:**
- Triggered by: Cloud Storage object creation
- Input: Document file (PDF, DOCX, TXT, HTML)
- Process: Extract → Clean → Chunk → Publish to Pub/Sub
- Output: Pub/Sub messages with chunks

**embedding_generator/main.py:**
- Triggered by: Pub/Sub messages
- Input: Text chunks from Pub/Sub
- Process: Generate embeddings → Store in Firestore → Index in Vertex AI Search
- Output: Indexed vectors

#### Cloud Run Services (`src/services/`)

```
src/services/
└── api_gateway/            # REST API service
    ├── main.py            # FastAPI application
    ├── Dockerfile         # Container image definition
    └── requirements.txt
```

**api_gateway/main.py:**
- Framework: FastAPI
- Endpoints:
  - `GET /health`: Health check
  - `POST /query`: Process queries
  - `GET /history`: Query history
- Features:
  - Automatic OpenAPI docs at `/docs`
  - CORS support
  - Request correlation IDs
  - Structured logging

#### Shared Libraries (`src/shared/`)

```
src/shared/
├── config/
│   └── settings.py         # Configuration management
├── models/                 # Data models (future use)
└── utils/
    ├── logger.py          # Structured logging
    ├── text_processor.py  # Text extraction and chunking
    ├── vertex_ai.py       # Vertex AI client wrappers
    ├── storage.py         # Cloud Storage operations
    └── firestore.py       # Firestore operations
```

**Key Components:**

1. **settings.py**: Centralized configuration
   ```python
   config = Config.from_env()  # Load from environment
   config.validate()           # Validate required fields
   ```

2. **logger.py**: Structured JSON logging
   ```python
   logger = get_logger(__name__)
   logger.info("Message", key="value")  # Outputs JSON
   ```

3. **text_processor.py**: Document processing
   ```python
   processor = TextProcessor(chunk_size=1000)
   text = processor.extract_text(file_path, "pdf")
   chunks = processor.chunk_text(text)
   ```

4. **vertex_ai.py**: AI service wrappers
   ```python
   service = VertexAIService(project_id, region)
   embeddings = service.generate_embeddings(texts)
   response = service.generate_rag_response(query, context)
   ```

### Scripts (`scripts/`)

```
scripts/
├── setup.sh               # Initial infrastructure setup
├── deploy.sh              # Application deployment
└── (future additions)
```

**setup.sh:**
- One-time infrastructure setup
- Enables APIs, creates state bucket
- Runs Terraform init and apply

**deploy.sh:**
- Application deployment
- Builds containers, deploys functions
- Updates Cloud Run services

### Tests (`tests/`)

```
tests/
├── test_api.py            # API endpoint tests
├── test_text_processor.py # Text processing tests (future)
├── test_embeddings.py     # Embedding tests (future)
└── conftest.py           # pytest fixtures (future)
```

Test structure follows pytest conventions:
- Test files: `test_*.py`
- Test classes: `Test*`
- Test methods: `test_*`

### Documentation (`docs/`)

```
docs/
├── QUICKSTART.md          # Quick start guide
├── DEPLOYMENT.md          # Detailed deployment guide
├── API.md                 # API documentation
└── (future additions)
```

### Configuration Files (root)

```
videorag-phase1/
├── README.md              # Main project documentation
├── CHANGELOG.md           # Version history
├── LICENSE                # MIT License
├── .gitignore            # Git exclusions
├── .env.example          # Example environment variables
├── requirements.txt      # Python dependencies (dev)
└── cloudbuild.yaml       # Cloud Build CI/CD config
```

## Component Interactions

### Document Processing Flow

```
1. User uploads file → Cloud Storage
2. Storage trigger → text_processor function
3. text_processor:
   - Downloads file
   - Extracts text
   - Chunks text
   - Publishes to Pub/Sub
4. Pub/Sub trigger → embedding_generator function
5. embedding_generator:
   - Generates embeddings
   - Stores in Firestore
   - Indexes in Vertex AI Search
```

### Query Processing Flow

```
1. User sends query → API Gateway
2. API Gateway:
   - Validates request
   - Generates correlation ID
3. Retrieval:
   - Converts query to embedding
   - Searches Vertex AI Search
   - Returns top-k results
4. Generation:
   - Sends context to Gemini
   - Generates answer
5. Response:
   - Formats response
   - Logs to Firestore
   - Returns to user
```

## Data Flow

### Storage Buckets

```
{project-id}-videorag-documents-{env}/
├── document1.pdf
├── document2.docx
└── folder/
    └── document3.txt

{project-id}-videorag-embeddings-{env}/
└── (cache, automatically managed)

{project-id}-videorag-processed-{env}/
└── (intermediate results)
```

### Firestore Collections

```
/documents/{doc_id}
├── filename: "document.pdf"
├── status: "indexed"
├── chunk_count: 25
├── created_at: Timestamp
└── updated_at: Timestamp

/chunks/{doc_id}_{chunk_id}
├── document_id: "doc_id"
├── chunk_id: "0"
├── text: "..."
├── embedding_dim: 768
└── metadata: {...}

/query_history/{query_id}
├── query: "What is AI?"
├── response: "..."
├── context_docs: ["doc_1", "doc_2"]
├── latency_ms: 3250
└── timestamp: Timestamp
```

## Environment Variables

### Required in Functions

```env
PROJECT_ID          # GCP project ID
REGION              # GCP region
ENVIRONMENT         # dev/staging/prod
PUBSUB_TOPIC        # Topic for pipeline
```

### Required in Cloud Run

```env
PROJECT_ID          # GCP project ID
REGION              # GCP region
ENVIRONMENT         # dev/staging/prod
DOCUMENT_BUCKET     # Documents bucket name
```

## Service Accounts

### api-gateway-sa
- Used by: Cloud Run API Gateway
- Permissions:
  - `roles/aiplatform.user`
  - `roles/storage.objectViewer`
  - `roles/datastore.user`
  - `roles/discoveryengine.editor`

### functions-sa
- Used by: Cloud Functions
- Permissions:
  - `roles/storage.objectAdmin`
  - `roles/aiplatform.user`
  - `roles/datastore.user`
  - `roles/pubsub.publisher`

### ai-services-sa
- Used by: Vertex AI operations
- Permissions:
  - `roles/aiplatform.user`
  - `roles/discoveryengine.editor`

## Development Workflow

### Local Development

1. Clone repository
2. Set up virtual environment
3. Copy `.env.example` to `.env`
4. Install dependencies: `pip install -r requirements.txt`
5. Run API locally: `cd src/services/api_gateway && uvicorn main:app --reload`
6. Access docs: http://localhost:8080/docs

### Adding New Features

1. Create feature branch
2. Add/modify code in appropriate directory
3. Add tests in `tests/`
4. Update documentation
5. Commit and push
6. Create pull request

### Deployment

**Development:**
```bash
git checkout develop
git pull
./scripts/deploy.sh dev
```

**Production:**
```bash
git checkout main
git pull
./scripts/deploy.sh prod
```

## Module Dependencies

### Infrastructure Dependencies

```
main.tf
├── networking (no dependencies)
├── storage (depends on: networking)
├── ai_services (depends on: storage)
├── compute (depends on: storage, networking, ai_services)
└── monitoring (depends on: compute)
```

### Code Dependencies

```
api_gateway/main.py
├── shared/config/settings.py
├── shared/utils/logger.py
├── shared/utils/vertex_ai.py
├── shared/utils/firestore.py
└── FastAPI

text_processor/main.py
├── shared/config/settings.py
├── shared/utils/logger.py
├── shared/utils/text_processor.py
├── shared/utils/storage.py
├── shared/utils/firestore.py
└── functions-framework

embedding_generator/main.py
├── shared/config/settings.py
├── shared/utils/logger.py
├── shared/utils/vertex_ai.py
├── shared/utils/firestore.py
└── functions-framework
```

## Key Design Decisions

1. **Modular Terraform**: Reusable modules for different environments
2. **Serverless First**: Cloud Run and Functions for auto-scaling
3. **Shared Libraries**: Common utilities to reduce code duplication
4. **Event-Driven**: Pub/Sub for decoupled pipeline
5. **Structured Logging**: JSON logs for better observability
6. **Configuration as Code**: Terraform for reproducible infrastructure

## Future Additions (Phase 2+)

```
src/
├── functions/
│   ├── image_processor/
│   └── video_processor/
├── services/
│   ├── agent_orchestrator/
│   └── citation_service/
└── shared/
    └── utils/
        ├── image_processor.py
        └── video_processor.py
```

## Contributing

When adding new components:
1. Follow existing directory structure
2. Add appropriate `__init__.py` files
3. Update this documentation
4. Add tests
5. Update CHANGELOG.md
