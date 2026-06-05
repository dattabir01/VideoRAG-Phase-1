# VideoRAG Phase-1 Quick Start Guide

## Prerequisites

Before you begin, ensure you have:

1. **Google Cloud Platform Account**
   - Active GCP project with billing enabled
   - Project ID ready

2. **Local Development Tools**
   - gcloud CLI (latest version)
   - Terraform >= 1.5.0
   - Python 3.11+
   - Docker (optional, for local testing)

3. **Permissions**
   - Owner or Editor role on GCP project
   - Ability to enable APIs and create resources

## Step-by-Step Setup

### 1. Clone the Repository

```bash
git clone <repository-url>
cd videorag-phase1
```

### 2. Configure GCP Credentials

```bash
# Authenticate with GCP
gcloud auth login
gcloud auth application-default login

# Set your project
export GCP_PROJECT_ID="your-project-id"
export GCP_REGION="us-central1"

gcloud config set project $GCP_PROJECT_ID
```

### 3. Run Infrastructure Setup

This will create all required GCP resources using Terraform:

```bash
./scripts/setup.sh dev
```

This script will:
- Enable required GCP APIs
- Create Terraform state bucket
- Deploy infrastructure (Cloud Storage, Firestore, Vertex AI, etc.)
- Configure IAM permissions

**Expected time:** 10-15 minutes

### 4. Deploy Application

Once infrastructure is ready, deploy the application:

```bash
./scripts/deploy.sh dev
```

This will:
- Build and push Docker images
- Deploy Cloud Functions
- Deploy Cloud Run services

**Expected time:** 5-10 minutes

### 5. Verify Deployment

After deployment completes, you'll see the API Gateway URL. Test it:

```bash
# Get the API URL from deployment output
API_URL="https://videorag-api-dev-<hash>-uc.a.run.app"

# Test health endpoint
curl $API_URL/health

# Expected response:
# {
#   "status": "healthy",
#   "environment": "dev",
#   "project_id": "your-project-id",
#   "timestamp": "2025-11-03T..."
# }
```

### 6. Upload Your First Document

```bash
# Upload a text document to trigger processing
gsutil cp sample-document.txt gs://${GCP_PROJECT_ID}-videorag-documents-dev/

# Check processing status in Cloud Logging
gcloud logging read "resource.type=cloud_function AND resource.labels.function_name=videorag-text-processor-dev" --limit 50
```

### 7. Query the System

Once your document is processed (check Firestore), query it:

```bash
curl -X POST $API_URL/query \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What is this document about?",
    "max_results": 5
  }'
```

Expected response:
```json
{
  "query": "What is this document about?",
  "answer": "Based on the provided context...",
  "sources": [
    {
      "id": "doc_id_chunk_0",
      "content": "...",
      "score": 0.85,
      "metadata": {}
    }
  ],
  "latency_ms": 3250.5,
  "request_id": "uuid-here"
}
```

## Local Development

### Setting Up Local Environment

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Copy environment variables
cp .env.example .env
# Edit .env with your values
```

### Running API Gateway Locally

```bash
cd src/services/api_gateway
uvicorn main:app --reload --port 8080
```

Access at: http://localhost:8080/docs

### Running Tests

```bash
pytest tests/ -v --cov=src
```

## Monitoring and Debugging

### View Logs

```bash
# API Gateway logs
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=videorag-api-dev" --limit 100

# Function logs
gcloud logging read "resource.type=cloud_function" --limit 100
```

### Access Dashboards

- **Cloud Console**: https://console.cloud.google.com
- **Monitoring Dashboard**: Navigate to Cloud Monitoring in console
- **Firestore**: Check document processing status

### Check Document Processing Status

```bash
# List documents in Firestore
gcloud firestore databases collections documents list documents --limit 10
```

## Common Issues

### Issue: API returns "No search results found"

**Cause:** Documents haven't been indexed yet

**Solution:**
1. Check Cloud Functions logs to verify processing
2. Verify documents are in Firestore with status "indexed"
3. Wait a few minutes for Vertex AI Search to index

### Issue: High latency (>10s)

**Cause:** Cold start or high concurrent load

**Solution:**
1. Set min-instances=1 for Cloud Run in production
2. Implement caching for frequent queries
3. Check Cloud Monitoring for bottlenecks

### Issue: Function timeout errors

**Cause:** Large documents or slow processing

**Solution:**
1. Increase function timeout (up to 540s)
2. Reduce chunk size
3. Process documents in smaller batches

## Next Steps

1. **Upload More Documents**: Add your corpus to Cloud Storage
2. **Tune Parameters**: Adjust chunk size, overlap, and retrieval count
3. **Enable Authentication**: Configure IAM for production use
4. **Set Up Monitoring**: Create custom alerts and dashboards
5. **Proceed to Phase 2**: Add image and video processing capabilities

## Support

- **Documentation**: See `/docs` folder
- **Issues**: Create an issue in the repository
- **GCP Support**: https://cloud.google.com/support

## Clean Up

To avoid charges, delete resources when done:

```bash
cd infrastructure/terraform/environments/dev
terraform destroy
```

**Warning:** This will delete all data. Backup important documents first.
