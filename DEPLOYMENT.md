# VideoRAG Phase-1 Deployment Guide

## Overview

This guide provides detailed instructions for deploying the VideoRAG Phase-1 system to Google Cloud Platform. The deployment process is automated through Terraform and shell scripts.

## Architecture Summary

### Components Deployed

1. **Infrastructure Layer** (Terraform)
   - VPC Network with Cloud NAT
   - Cloud Storage Buckets (documents, embeddings, processed data)
   - Firestore Database
   - Artifact Registry
   - Vertex AI Search Engine and Data Store
   - IAM Service Accounts and Permissions
   - Cloud Monitoring (dashboards, alerts)

2. **Application Layer** (Cloud Build/Scripts)
   - Cloud Functions (text processor, embedding generator)
   - Cloud Run (API Gateway)
   - Pub/Sub Topics for pipeline orchestration

## Prerequisites Checklist

- [ ] GCP Project with billing enabled
- [ ] Project Owner or Editor permissions
- [ ] gcloud CLI installed and configured
- [ ] Terraform >= 1.5.0 installed
- [ ] Docker installed (optional, for local testing)
- [ ] Git installed

## Deployment Steps

### Phase 1: Pre-Deployment Setup

#### 1.1 Configure GCP Project

```bash
# Set project ID
export GCP_PROJECT_ID="your-project-id"
export GCP_REGION="us-central1"

# Authenticate
gcloud auth login
gcloud auth application-default login

# Set default project
gcloud config set project $GCP_PROJECT_ID
gcloud config set compute/region $GCP_REGION
```

#### 1.2 Enable Required APIs

The setup script will enable these automatically, but you can do it manually:

```bash
gcloud services enable \
  cloudresourcemanager.googleapis.com \
  serviceusage.googleapis.com \
  iam.googleapis.com \
  compute.googleapis.com \
  storage.googleapis.com \
  run.googleapis.com \
  cloudfunctions.googleapis.com \
  cloudbuild.googleapis.com \
  aiplatform.googleapis.com \
  discoveryengine.googleapis.com \
  firestore.googleapis.com \
  pubsub.googleapis.com \
  secretmanager.googleapis.com \
  monitoring.googleapis.com \
  logging.googleapis.com \
  artifactregistry.googleapis.com
```

#### 1.3 Clone Repository

```bash
git clone <repository-url>
cd videorag-phase1
```

### Phase 2: Infrastructure Deployment

#### 2.1 Run Setup Script

```bash
./scripts/setup.sh dev
```

This script will:
1. Verify authentication
2. Enable required APIs
3. Create Terraform state bucket
4. Initialize Terraform
5. Plan infrastructure changes
6. Apply infrastructure (with confirmation)

**Expected Duration:** 10-15 minutes

#### 2.2 Verify Infrastructure

After deployment, verify resources:

```bash
# Check Cloud Storage buckets
gsutil ls

# Check Firestore database
gcloud firestore databases list

# Check Vertex AI Search
gcloud alpha discovery-engine data-stores list --location=global
```

### Phase 3: Application Deployment

#### 3.1 Deploy Application Components

```bash
./scripts/deploy.sh dev
```

This script will:
1. Build and push Docker images to Artifact Registry
2. Deploy Cloud Functions (text processor, embedding generator)
3. Deploy Cloud Run service (API Gateway)
4. Configure environment variables
5. Set up triggers and permissions

**Expected Duration:** 5-10 minutes

#### 3.2 Verify Deployment

```bash
# Get API URL
export API_URL=$(gcloud run services describe videorag-api-dev \
  --region=$GCP_REGION \
  --format='value(status.url)')

# Test health endpoint
curl $API_URL/health

# Check function deployment
gcloud functions list --region=$GCP_REGION
```

### Phase 4: Post-Deployment Configuration

#### 4.1 Configure Monitoring Alerts

Update alert email in Terraform:

```bash
cd infrastructure/terraform/environments/dev

# Edit terraform.tfvars
echo 'alert_email = "your-email@example.com"' >> terraform.tfvars

# Apply changes
terraform apply
```

#### 4.2 Upload Test Document

```bash
# Upload a sample document
echo "This is a test document about artificial intelligence." > test.txt
gsutil cp test.txt gs://${GCP_PROJECT_ID}-videorag-documents-dev/

# Monitor processing
gcloud logging read \
  "resource.type=cloud_function AND logName:text-processor" \
  --limit=20 \
  --format=json
```

#### 4.3 Test Query Endpoint

```bash
# Wait 2-3 minutes for processing, then query
curl -X POST $API_URL/query \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What is this document about?",
    "max_results": 5
  }' | jq
```

## Environment-Specific Deployments

### Development Environment

```bash
./scripts/setup.sh dev
./scripts/deploy.sh dev
```

**Configuration:**
- Min instances: 0 (cost savings)
- Public access: Enabled
- Monitoring: Basic

### Staging Environment

```bash
./scripts/setup.sh staging
./scripts/deploy.sh staging
```

**Configuration:**
- Min instances: 1 (faster response)
- Public access: Enabled (with logging)
- Monitoring: Enhanced

### Production Environment

```bash
./scripts/setup.sh prod
./scripts/deploy.sh prod
```

**Configuration:**
- Min instances: 2 (high availability)
- Public access: Disabled (IAM required)
- Monitoring: Full (alerts, dashboards)
- Backup: Enabled

## CI/CD Pipeline Setup

### Option 1: Cloud Build

1. Connect repository to Cloud Build:
```bash
gcloud builds submit --config=cloudbuild.yaml
```

2. Create trigger:
```bash
gcloud builds triggers create github \
  --repo-name=videorag \
  --repo-owner=your-org \
  --branch-pattern="^main$" \
  --build-config=cloudbuild.yaml
```

### Option 2: GitHub Actions

1. Create service account:
```bash
gcloud iam service-accounts create github-actions \
  --display-name="GitHub Actions"

# Grant permissions
gcloud projects add-iam-policy-binding $GCP_PROJECT_ID \
  --member="serviceAccount:github-actions@${GCP_PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/editor"

# Create key
gcloud iam service-accounts keys create github-sa-key.json \
  --iam-account=github-actions@${GCP_PROJECT_ID}.iam.gserviceaccount.com
```

2. Add secrets to GitHub:
   - `GCP_PROJECT_ID`: Your project ID
   - `GCP_SA_KEY`: Contents of github-sa-key.json

3. Push to trigger workflow

## Monitoring and Operations

### Access Dashboards

```bash
# Get dashboard URL
terraform output -state=infrastructure/terraform/environments/dev/terraform.tfstate
```

Or navigate to:
- Cloud Console: https://console.cloud.google.com
- Monitoring: Cloud Console > Monitoring
- Logs: Cloud Console > Logging

### View Logs

```bash
# API Gateway logs
gcloud logging read "resource.type=cloud_run_revision" --limit=50

# Function logs
gcloud logging read "resource.type=cloud_function" --limit=50

# Errors only
gcloud logging read "severity>=ERROR" --limit=50
```

### Monitor Costs

```bash
# View current costs
gcloud billing accounts list

# Set up budget alert
gcloud billing budgets create \
  --billing-account=BILLING_ACCOUNT_ID \
  --display-name="VideoRAG Budget" \
  --budget-amount=1000USD
```

## Troubleshooting

### Issue: Terraform Apply Fails

**Symptom:** Error during infrastructure deployment

**Solutions:**
```bash
# Check API enablement
gcloud services list --enabled

# Verify permissions
gcloud projects get-iam-policy $GCP_PROJECT_ID

# Check quota limits
gcloud compute project-info describe --project=$GCP_PROJECT_ID

# Clean up and retry
cd infrastructure/terraform/environments/dev
terraform destroy
terraform apply
```

### Issue: Function Not Triggering

**Symptom:** Documents uploaded but not processed

**Solutions:**
```bash
# Check function status
gcloud functions describe videorag-text-processor-dev --region=$GCP_REGION

# Verify bucket trigger
gcloud functions describe videorag-text-processor-dev \
  --region=$GCP_REGION \
  --format="value(eventTrigger)"

# Check function logs
gcloud functions logs read videorag-text-processor-dev --region=$GCP_REGION

# Manually trigger for testing
gcloud functions call videorag-text-processor-dev --region=$GCP_REGION
```

### Issue: API Returns 500 Error

**Symptom:** Query endpoint fails with internal server error

**Solutions:**
```bash
# Check Cloud Run logs
gcloud logging read "resource.type=cloud_run_revision" \
  --limit=50 \
  --format=json

# Verify service account permissions
gcloud projects get-iam-policy $GCP_PROJECT_ID \
  --flatten="bindings[].members" \
  --filter="bindings.members:serviceAccount:videorag-api-dev"

# Check environment variables
gcloud run services describe videorag-api-dev \
  --region=$GCP_REGION \
  --format="value(spec.template.spec.containers[0].env)"
```

### Issue: High Latency

**Symptom:** Queries take > 10 seconds

**Solutions:**
```bash
# Check Cloud Run instance count
gcloud run services describe videorag-api-dev \
  --region=$GCP_REGION \
  --format="value(status.traffic[0].revisionName)"

# Increase min instances (reduce cold starts)
gcloud run services update videorag-api-dev \
  --region=$GCP_REGION \
  --min-instances=1

# Check Vertex AI quotas
gcloud alpha quotas list \
  --service=aiplatform.googleapis.com \
  --filter="metric:aiplatform.googleapis.com/quota"
```

## Rollback Procedures

### Rollback Application Deployment

```bash
# List revisions
gcloud run revisions list \
  --service=videorag-api-dev \
  --region=$GCP_REGION

# Rollback to previous revision
gcloud run services update-traffic videorag-api-dev \
  --region=$GCP_REGION \
  --to-revisions=PREVIOUS_REVISION=100
```

### Rollback Infrastructure Changes

```bash
cd infrastructure/terraform/environments/dev

# Revert to previous state
git log --oneline terraform.tfstate.backup
terraform state pull > rollback.tfstate

# Apply previous configuration
terraform apply
```

## Cleanup and Resource Deletion

### Delete Application Only

```bash
# Delete Cloud Run services
gcloud run services delete videorag-api-dev --region=$GCP_REGION

# Delete Cloud Functions
gcloud functions delete videorag-text-processor-dev --region=$GCP_REGION
gcloud functions delete videorag-embedding-generator-dev --region=$GCP_REGION
```

### Delete All Resources

```bash
cd infrastructure/terraform/environments/dev
terraform destroy
```

**Warning:** This will delete ALL resources including data. Backup important documents first.

## Production Checklist

Before deploying to production:

- [ ] Configure private access (remove --allow-unauthenticated)
- [ ] Set up Cloud Armor for DDoS protection
- [ ] Enable VPC Service Controls
- [ ] Configure custom domain and SSL
- [ ] Set up automated backups
- [ ] Configure disaster recovery
- [ ] Set up monitoring alerts with PagerDuty
- [ ] Perform load testing
- [ ] Conduct security audit
- [ ] Document runbooks
- [ ] Train operations team

## Support

For deployment issues:
- Check logs: `gcloud logging read`
- Review metrics: Cloud Console > Monitoring
- Contact: devops@your-domain.com

## Next Steps

After successful deployment:
1. Upload your document corpus
2. Test with real queries
3. Monitor performance and costs
4. Tune parameters (chunk size, retrieval count)
5. Proceed to Phase 2 (multi-modal support)
