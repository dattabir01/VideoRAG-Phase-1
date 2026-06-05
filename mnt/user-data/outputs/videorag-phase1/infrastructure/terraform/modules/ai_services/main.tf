# AI Services Module - Vertex AI Search and Configuration

# Vertex AI Search Engine
resource "google_discovery_engine_data_store" "videorag_datastore" {
  provider                  = google-beta
  location                  = var.vertex_search_location
  data_store_id             = "videorag-datastore-${var.environment}"
  display_name              = "VideoRAG Text DataStore - ${upper(var.environment)}"
  industry_vertical         = "GENERIC"
  content_config            = "CONTENT_REQUIRED"
  solution_types            = ["SOLUTION_TYPE_SEARCH"]
  create_advanced_site_search = false
  project                   = var.project_id
}

resource "google_discovery_engine_search_engine" "videorag_search" {
  provider      = google-beta
  engine_id     = "videorag-search-${var.environment}"
  collection_id = "default_collection"
  location      = google_discovery_engine_data_store.videorag_datastore.location
  display_name  = "VideoRAG Search Engine - ${upper(var.environment)}"
  
  data_store_ids = [google_discovery_engine_data_store.videorag_datastore.data_store_id]
  
  search_engine_config {
    search_tier = "SEARCH_TIER_STANDARD"
    search_add_ons = ["SEARCH_ADD_ON_LLM"]
  }
  
  project = var.project_id
}

# Service Account for AI Services
resource "google_service_account" "ai_service_account" {
  account_id   = "videorag-ai-sa-${var.environment}"
  display_name = "VideoRAG AI Services Account"
  project      = var.project_id
}

# IAM Bindings for AI Service Account
resource "google_project_iam_member" "ai_vertex_user" {
  project = var.project_id
  role    = "roles/aiplatform.user"
  member  = "serviceAccount:${google_service_account.ai_service_account.email}"
}

resource "google_project_iam_member" "ai_storage_viewer" {
  project = var.project_id
  role    = "roles/storage.objectViewer"
  member  = "serviceAccount:${google_service_account.ai_service_account.email}"
}

resource "google_project_iam_member" "ai_discovery_user" {
  project = var.project_id
  role    = "roles/discoveryengine.editor"
  member  = "serviceAccount:${google_service_account.ai_service_account.email}"
}

# Secret Manager Secrets for API Keys (if needed)
resource "google_secret_manager_secret" "gemini_config" {
  secret_id = "gemini-config-${var.environment}"
  project   = var.project_id
  
  replication {
    auto {}
  }
  
  labels = var.labels
}

resource "google_secret_manager_secret_version" "gemini_config_version" {
  secret = google_secret_manager_secret.gemini_config.id
  
  secret_data = jsonencode({
    model       = var.gemini_model
    temperature = var.gemini_temperature
    max_tokens  = var.gemini_max_tokens
    top_p       = var.gemini_top_p
  })
}

resource "google_secret_manager_secret_iam_member" "gemini_config_access" {
  secret_id = google_secret_manager_secret.gemini_config.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.ai_service_account.email}"
  project   = var.project_id
}

# Outputs
output "vertex_endpoint" {
  description = "Vertex AI endpoint"
  value       = "${var.region}-aiplatform.googleapis.com"
}

output "search_engine_id" {
  description = "Vertex AI Search engine ID"
  value       = google_discovery_engine_search_engine.videorag_search.engine_id
}

output "data_store_id" {
  description = "Vertex AI Search data store ID"
  value       = google_discovery_engine_data_store.videorag_datastore.data_store_id
}

output "ai_service_account_email" {
  description = "AI services service account email"
  value       = google_service_account.ai_service_account.email
}

output "gemini_config_secret_id" {
  description = "Gemini configuration secret ID"
  value       = google_secret_manager_secret.gemini_config.secret_id
}
