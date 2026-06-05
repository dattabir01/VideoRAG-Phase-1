#!/bin/bash
set -e

# VideoRAG Phase-1 Deployment Script
# Usage: ./deploy.sh [environment]

ENVIRONMENT=${1:-dev}
PROJECT_ID=${GCP_PROJECT_ID:-$(gcloud config get-value project)}
REGION=${GCP_REGION:-us-central1}

echo "====================================="
echo "VideoRAG Phase-1 Deployment"
echo "====================================="
echo "Environment: $ENVIRONMENT"
echo "Project ID: $PROJECT_ID"
echo "Region: $REGION"
echo "====================================="

# Validate environment
if [[ ! "$ENVIRONMENT" =~ ^(dev|staging|prod)$ ]]; then
    echo "Error: Invalid environment. Must be dev, staging, or prod"
    exit 1
fi

# Check if gcloud is installed
if ! command -v gcloud &> /dev/null; then
    echo "Error: gcloud CLI is not installed"
    exit 1
fi

# Check if authenticated
if ! gcloud auth list --filter=status:ACTIVE --format="value(account)" &> /dev/null; then
    echo "Error: Not authenticated with gcloud. Run 'gcloud auth login'"
    exit 1
fi

echo ""
echo "Step 1: Building Docker images..."
echo "====================================="

# Build API Gateway image
cd src/services/api_gateway
IMAGE_NAME="${REGION}-docker.pkg.dev/${PROJECT_ID}/videorag-containers-${ENVIRONMENT}/api-gateway:latest"

echo "Building API Gateway image: $IMAGE_NAME"
gcloud builds submit --tag "$IMAGE_NAME" .

cd ../../..

echo ""
echo "Step 2: Deploying Cloud Functions..."
echo "====================================="

# Deploy Text Processor Function
echo "Deploying text-processor function..."
cd src/functions/text_processor

# Create deployment package
zip -r /tmp/text_processor.zip . -x "*.pyc" -x "__pycache__/*"

# Upload to deployment bucket (create if doesn't exist)
DEPLOY_BUCKET="${PROJECT_ID}-function-deployments"
gsutil mb -p $PROJECT_ID -l $REGION gs://${DEPLOY_BUCKET}/ 2>/dev/null || true
gsutil cp /tmp/text_processor.zip gs://${DEPLOY_BUCKET}/functions/text_processor/source.zip

gcloud functions deploy videorag-text-processor-${ENVIRONMENT} \
    --gen2 \
    --runtime=python311 \
    --region=$REGION \
    --source=gs://${DEPLOY_BUCKET}/functions/text_processor/source.zip \
    --entry-point=process_text_document \
    --trigger-event-filters="type=google.cloud.storage.object.v1.finalized" \
    --trigger-event-filters="bucket=${PROJECT_ID}-videorag-documents-${ENVIRONMENT}" \
    --memory=2Gi \
    --timeout=540s \
    --set-env-vars="PROJECT_ID=${PROJECT_ID},REGION=${REGION},ENVIRONMENT=${ENVIRONMENT}" \
    --max-instances=50

cd ../../..

# Deploy Embedding Generator Function
echo "Deploying embedding-generator function..."
cd src/functions/embedding_generator

zip -r /tmp/embedding_generator.zip . -x "*.pyc" -x "__pycache__/*"
gsutil cp /tmp/embedding_generator.zip gs://${DEPLOY_BUCKET}/functions/embedding_generator/source.zip

# Get Pub/Sub topic
PUBSUB_TOPIC="projects/${PROJECT_ID}/topics/videorag-embedding-generation-${ENVIRONMENT}"

gcloud functions deploy videorag-embedding-generator-${ENVIRONMENT} \
    --gen2 \
    --runtime=python311 \
    --region=$REGION \
    --source=gs://${DEPLOY_BUCKET}/functions/embedding_generator/source.zip \
    --entry-point=generate_embeddings \
    --trigger-topic=videorag-embedding-generation-${ENVIRONMENT} \
    --memory=4Gi \
    --timeout=540s \
    --set-env-vars="PROJECT_ID=${PROJECT_ID},REGION=${REGION},ENVIRONMENT=${ENVIRONMENT}" \
    --max-instances=50

cd ../../..

echo ""
echo "Step 3: Deploying Cloud Run services..."
echo "====================================="

# Deploy API Gateway
echo "Deploying API Gateway..."

gcloud run deploy videorag-api-${ENVIRONMENT} \
    --image=$IMAGE_NAME \
    --platform=managed \
    --region=$REGION \
    --allow-unauthenticated \
    --memory=8Gi \
    --cpu=4 \
    --min-instances=0 \
    --max-instances=100 \
    --timeout=300s \
    --set-env-vars="PROJECT_ID=${PROJECT_ID},REGION=${REGION},ENVIRONMENT=${ENVIRONMENT},DOCUMENT_BUCKET=${PROJECT_ID}-videorag-documents-${ENVIRONMENT}"

# Get the service URL
SERVICE_URL=$(gcloud run services describe videorag-api-${ENVIRONMENT} --region=$REGION --format='value(status.url)')

echo ""
echo "====================================="
echo "Deployment completed successfully!"
echo "====================================="
echo "API Gateway URL: $SERVICE_URL"
echo ""
echo "Test the health endpoint:"
echo "curl $SERVICE_URL/health"
echo ""
echo "Test a query:"
echo "curl -X POST $SERVICE_URL/query \\"
echo "  -H 'Content-Type: application/json' \\"
echo "  -d '{\"query\": \"What is the main topic?\"}'"
echo ""
echo "Upload a document:"
echo "gsutil cp your-document.txt gs://${PROJECT_ID}-videorag-documents-${ENVIRONMENT}/"
echo "====================================="
