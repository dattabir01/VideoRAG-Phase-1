terraform {
  required_version = ">= 1.5.0"
  
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.0"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = "~> 5.0"
    }
  }

  backend "gcs" {
    prefix = "terraform/state"
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

provider "google-beta" {
  project = var.project_id
  region  = var.region
}

# Enable required APIs
resource "google_project_service" "required_apis" {
  for_each = toset([
    "run.googleapis.com",
    "cloudfunctions.googleapis.com",
    "cloudbuild.googleapis.com",
    "storage.googleapis.com",
    "firestore.googleapis.com",
    "aiplatform.googleapis.com",
    "secretmanager.googleapis.com",
    "cloudscheduler.googleapis.com",
    "pubsub.googleapis.com",
    "logging.googleapis.com",
    "monitoring.googleapis.com",
    "cloudtrace.googleapis.com",
    "artifactregistry.googleapis.com",
    "speech.googleapis.com",
    "vision.googleapis.com",
  ])
  
  service            = each.value
  disable_on_destroy = false
}

# Networking Module
module "networking" {
  source = "../../modules/networking"
  
  project_id  = var.project_id
  region      = var.region
  environment = var.environment
}

# Storage Module
module "storage" {
  source = "../../modules/storage"
  
  project_id  = var.project_id
  region      = var.region
  environment = var.environment
  
  depends_on = [google_project_service.required_apis]
}

# AI Services Module
module "ai_services" {
  source = "../../modules/ai_services"
  
  project_id  = var.project_id
  region      = var.region
  environment = var.environment
  
  depends_on = [google_project_service.required_apis]
}

# Compute Module
module "compute" {
  source = "../../modules/compute"
  
  project_id      = var.project_id
  region          = var.region
  environment     = var.environment
  
  document_bucket_name = module.storage.document_bucket_name
  artifact_registry_id = module.storage.artifact_registry_id
  
  depends_on = [
    google_project_service.required_apis,
    module.storage,
    module.networking
  ]
}

# Monitoring Module
module "monitoring" {
  source = "../../modules/monitoring"
  
  project_id  = var.project_id
  region      = var.region
  environment = var.environment
  
  api_gateway_service_name = module.compute.api_gateway_service_name
  
  depends_on = [google_project_service.required_apis]
}

# Outputs
output "document_bucket_name" {
  description = "Name of the document storage bucket"
  value       = module.storage.document_bucket_name
}

output "api_gateway_url" {
  description = "URL of the API Gateway service"
  value       = module.compute.api_gateway_url
}

output "artifact_registry_url" {
  description = "URL of the Artifact Registry"
  value       = module.storage.artifact_registry_url
}

output "vertex_ai_endpoint" {
  description = "Vertex AI endpoint location"
  value       = module.ai_services.vertex_endpoint
}
