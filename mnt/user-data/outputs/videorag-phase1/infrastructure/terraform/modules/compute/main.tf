# Compute Module - Cloud Run and Cloud Functions

# Service Account for Cloud Run
resource "google_service_account" "api_gateway_sa" {
  account_id   = "videorag-api-${var.environment}"
  display_name = "VideoRAG API Gateway Service Account"
  project      = var.project_id
}

# IAM Bindings for API Gateway
resource "google_project_iam_member" "api_vertex_user" {
  project = var.project_id
  role    = "roles/aiplatform.user"
  member  = "serviceAccount:${google_service_account.api_gateway_sa.email}"
}

resource "google_project_iam_member" "api_storage_access" {
  project = var.project_id
  role    = "roles/storage.objectViewer"
  member  = "serviceAccount:${google_service_account.api_gateway_sa.email}"
}

resource "google_project_iam_member" "api_firestore_user" {
  project = var.project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.api_gateway_sa.email}"
}

resource "google_project_iam_member" "api_discovery_user" {
  project = var.project_id
  role    = "roles/discoveryengine.editor"
  member  = "serviceAccount:${google_service_account.api_gateway_sa.email}"
}

resource "google_project_iam_member" "api_secret_accessor" {
  project = var.project_id
  role    = "roles/secretmanager.secretAccessor"
  member  = "serviceAccount:${google_service_account.api_gateway_sa.email}"
}

# Cloud Run - API Gateway Service
resource "google_cloud_run_v2_service" "api_gateway" {
  name     = "videorag-api-${var.environment}"
  location = var.region
  project  = var.project_id
  
  template {
    service_account = google_service_account.api_gateway_sa.email
    
    scaling {
      min_instance_count = var.environment == "prod" ? 1 : 0
      max_instance_count = var.api_max_instances
    }
    
    containers {
      image = "${var.artifact_registry_id}/api-gateway:latest"
      
      resources {
        limits = {
          cpu    = "4"
          memory = "8Gi"
        }
        cpu_idle = true
      }
      
      env {
        name  = "PROJECT_ID"
        value = var.project_id
      }
      
      env {
        name  = "REGION"
        value = var.region
      }
      
      env {
        name  = "ENVIRONMENT"
        value = var.environment
      }
      
      env {
        name  = "DOCUMENT_BUCKET"
        value = var.document_bucket_name
      }
      
      startup_probe {
        http_get {
          path = "/health"
          port = 8080
        }
        initial_delay_seconds = 10
        period_seconds        = 5
        timeout_seconds       = 3
        failure_threshold     = 3
      }
      
      liveness_probe {
        http_get {
          path = "/health"
          port = 8080
        }
        period_seconds    = 30
        timeout_seconds   = 5
        failure_threshold = 3
      }
    }
    
    timeout = "300s"
  }
  
  traffic {
    type    = "TRAFFIC_TARGET_ALLOCATION_TYPE_LATEST"
    percent = 100
  }
  
  labels = var.labels
}

# Cloud Run IAM - Allow public access (adjust for production)
resource "google_cloud_run_v2_service_iam_member" "api_public" {
  count    = var.environment != "prod" ? 1 : 0
  location = google_cloud_run_v2_service.api_gateway.location
  name     = google_cloud_run_v2_service.api_gateway.name
  role     = "roles/run.invoker"
  member   = "allUsers"
  project  = var.project_id
}

# Service Account for Cloud Functions
resource "google_service_account" "function_sa" {
  account_id   = "videorag-functions-${var.environment}"
  display_name = "VideoRAG Cloud Functions Service Account"
  project      = var.project_id
}

# IAM Bindings for Functions
resource "google_project_iam_member" "function_storage_admin" {
  project = var.project_id
  role    = "roles/storage.objectAdmin"
  member  = "serviceAccount:${google_service_account.function_sa.email}"
}

resource "google_project_iam_member" "function_vertex_user" {
  project = var.project_id
  role    = "roles/aiplatform.user"
  member  = "serviceAccount:${google_service_account.function_sa.email}"
}

resource "google_project_iam_member" "function_firestore_user" {
  project = var.project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.function_sa.email}"
}

resource "google_project_iam_member" "function_pubsub_publisher" {
  project = var.project_id
  role    = "roles/pubsub.publisher"
  member  = "serviceAccount:${google_service_account.function_sa.email}"
}

# Pub/Sub Topic for Processing Pipeline
resource "google_pubsub_topic" "document_processing" {
  name    = "videorag-document-processing-${var.environment}"
  project = var.project_id
  
  labels = var.labels
}

resource "google_pubsub_topic" "embedding_generation" {
  name    = "videorag-embedding-generation-${var.environment}"
  project = var.project_id
  
  labels = var.labels
}

# Cloud Function - Text Processor
resource "google_cloudfunctions2_function" "text_processor" {
  name     = "videorag-text-processor-${var.environment}"
  location = var.region
  project  = var.project_id
  
  build_config {
    runtime     = "python311"
    entry_point = "process_text_document"
    
    source {
      storage_source {
        bucket = var.deployment_bucket
        object = "functions/text_processor/source.zip"
      }
    }
  }
  
  service_config {
    max_instance_count    = var.function_max_instances
    min_instance_count    = 0
    available_memory      = "2Gi"
    timeout_seconds       = 540
    service_account_email = google_service_account.function_sa.email
    
    environment_variables = {
      PROJECT_ID       = var.project_id
      REGION           = var.region
      ENVIRONMENT      = var.environment
      PUBSUB_TOPIC     = google_pubsub_topic.embedding_generation.id
    }
  }
  
  event_trigger {
    trigger_region = var.region
    event_type     = "google.cloud.storage.object.v1.finalized"
    
    event_filters {
      attribute = "bucket"
      value     = var.document_bucket_name
    }
  }
  
  labels = var.labels
}

# Cloud Function - Embedding Generator
resource "google_cloudfunctions2_function" "embedding_generator" {
  name     = "videorag-embedding-generator-${var.environment}"
  location = var.region
  project  = var.project_id
  
  build_config {
    runtime     = "python311"
    entry_point = "generate_embeddings"
    
    source {
      storage_source {
        bucket = var.deployment_bucket
        object = "functions/embedding_generator/source.zip"
      }
    }
  }
  
  service_config {
    max_instance_count    = var.function_max_instances
    min_instance_count    = 0
    available_memory      = "4Gi"
    timeout_seconds       = 540
    service_account_email = google_service_account.function_sa.email
    
    environment_variables = {
      PROJECT_ID    = var.project_id
      REGION        = var.region
      ENVIRONMENT   = var.environment
    }
  }
  
  event_trigger {
    trigger_region = var.region
    event_type     = "google.cloud.pubsub.topic.v1.messagePublished"
    pubsub_topic   = google_pubsub_topic.embedding_generation.id
  }
  
  labels = var.labels
}

# Outputs
output "api_gateway_url" {
  description = "URL of the API Gateway"
  value       = google_cloud_run_v2_service.api_gateway.uri
}

output "api_gateway_service_name" {
  description = "Name of the API Gateway service"
  value       = google_cloud_run_v2_service.api_gateway.name
}

output "text_processor_function_name" {
  description = "Name of the text processor function"
  value       = google_cloudfunctions2_function.text_processor.name
}

output "embedding_generator_function_name" {
  description = "Name of the embedding generator function"
  value       = google_cloudfunctions2_function.embedding_generator.name
}

output "processing_topic_id" {
  description = "Processing topic ID"
  value       = google_pubsub_topic.document_processing.id
}
