#!/bin/bash
set -e

# VideoRAG Phase-1 Initial Setup Script
# This script sets up the infrastructure using Terraform

ENVIRONMENT=${1:-dev}
PROJECT_ID=${GCP_PROJECT_ID:-$(gcloud config get-value project)}
REGION=${GCP_REGION:-us-central1}

echo "====================================="
echo "VideoRAG Phase-1 Infrastructure Setup"
echo "====================================="
echo "Environment: $ENVIRONMENT"
echo "Project ID: $PROJECT_ID"
echo "Region: $REGION"
echo "====================================="

# Validate inputs
if [ -z "$PROJECT_ID" ]; then
    echo "Error: GCP_PROJECT_ID environment variable is not set"
    echo "Set it with: export GCP_PROJECT_ID=your-project-id"
    exit 1
fi

# Check if gcloud is installed
if ! command -v gcloud &> /dev/null; then
    echo "Error: gcloud CLI is not installed"
    echo "Install from: https://cloud.google.com/sdk/docs/install"
    exit 1
fi

# Check if terraform is installed
if ! command -v terraform &> /dev/null; then
    echo "Error: Terraform is not installed"
    echo "Install from: https://www.terraform.io/downloads.html"
    exit 1
fi

# Authenticate
echo ""
echo "Step 1: Verifying authentication..."
echo "====================================="
if ! gcloud auth list --filter=status:ACTIVE --format="value(account)" &> /dev/null; then
    echo "Not authenticated. Please authenticate:"
    gcloud auth login
    gcloud auth application-default login
fi

# Set project
echo ""
echo "Step 2: Setting GCP project..."
echo "====================================="
gcloud config set project $PROJECT_ID

# Enable required APIs
echo ""
echo "Step 3: Enabling required GCP APIs..."
echo "====================================="
echo "This may take a few minutes..."

gcloud services enable \
    cloudresourcemanager.googleapis.com \
    serviceusage.googleapis.com \
    iam.googleapis.com \
    --project=$PROJECT_ID

# Create Terraform state bucket
echo ""
echo "Step 4: Creating Terraform state bucket..."
echo "====================================="
STATE_BUCKET="${PROJECT_ID}-terraform-state"
if ! gsutil ls gs://${STATE_BUCKET} &> /dev/null; then
    gsutil mb -p $PROJECT_ID -l $REGION gs://${STATE_BUCKET}/
    gsutil versioning set on gs://${STATE_BUCKET}/
    echo "Created state bucket: gs://${STATE_BUCKET}"
else
    echo "State bucket already exists: gs://${STATE_BUCKET}"
fi

# Create function deployment bucket
echo ""
echo "Step 5: Creating function deployment bucket..."
echo "====================================="
DEPLOY_BUCKET="${PROJECT_ID}-function-deployments"
if ! gsutil ls gs://${DEPLOY_BUCKET} &> /dev/null; then
    gsutil mb -p $PROJECT_ID -l $REGION gs://${DEPLOY_BUCKET}/
    echo "Created deployment bucket: gs://${DEPLOY_BUCKET}"
else
    echo "Deployment bucket already exists: gs://${DEPLOY_BUCKET}"
fi

# Initialize Terraform
echo ""
echo "Step 6: Initializing Terraform..."
echo "====================================="
cd infrastructure/terraform/environments/${ENVIRONMENT}

# Update backend configuration
cat > backend.tf <<EOF
terraform {
  backend "gcs" {
    bucket = "${STATE_BUCKET}"
    prefix = "videorag/${ENVIRONMENT}"
  }
}
EOF

# Create terraform.tfvars if it doesn't exist
if [ ! -f "terraform.tfvars" ]; then
    echo "Creating terraform.tfvars..."
    cat > terraform.tfvars <<EOF
project_id = "${PROJECT_ID}"
region     = "${REGION}"
EOF
fi

# Initialize Terraform
terraform init

# Validate Terraform configuration
echo ""
echo "Step 7: Validating Terraform configuration..."
echo "====================================="
terraform validate

# Plan infrastructure
echo ""
echo "Step 8: Planning infrastructure..."
echo "====================================="
terraform plan -out=tfplan

# Prompt for approval
echo ""
echo "====================================="
read -p "Do you want to apply this infrastructure? (yes/no): " APPLY_INFRA

if [ "$APPLY_INFRA" == "yes" ]; then
    echo ""
    echo "Step 9: Applying infrastructure..."
    echo "====================================="
    terraform apply tfplan
    
    echo ""
    echo "====================================="
    echo "Infrastructure setup completed!"
    echo "====================================="
    
    # Get outputs
    echo ""
    echo "Getting infrastructure outputs..."
    terraform output
    
    echo ""
    echo "Next steps:"
    echo "1. Return to project root: cd ../../../../"
    echo "2. Deploy application: ./scripts/deploy.sh $ENVIRONMENT"
    echo "====================================="
else
    echo "Infrastructure setup cancelled."
    rm -f tfplan
fi

cd ../../../../
