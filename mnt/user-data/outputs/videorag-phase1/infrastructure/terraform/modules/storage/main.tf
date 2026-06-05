# Storage Module - Cloud Storage, Firestore, Artifact Registry

# Document Storage Bucket
resource "google_storage_bucket" "documents" {
  name          = "${var.project_id}-videorag-documents-${var.environment}"
  location      = var.region
  project       = var.project_id
  force_destroy = var.environment != "prod"
  
  uniform_bucket_level_access = true
  
  versioning {
    enabled = true
  }
  
  lifecycle_rule {
    condition {
      age = 90
    }
    action {
      type          = "SetStorageClass"
      storage_class = "NEARLINE"
    }
  }
  
  lifecycle_rule {
    condition {
      age = 365
    }
    action {
      type          = "SetStorageClass"
      storage_class = "COLDLINE"
    }
  }
  
  labels = merge(var.labels, {
    type = "documents"
  })
}

# Embeddings Cache Bucket
resource "google_storage_bucket" "embeddings" {
  name          = "${var.project_id}-videorag-embeddings-${var.environment}"
  location      = var.region
  project       = var.project_id
  force_destroy = var.environment != "prod"
  
  uniform_bucket_level_access = true
  
  lifecycle_rule {
    condition {
      age = 30
    }
    action {
      type = "Delete"
    }
  }
  
  labels = merge(var.labels, {
    type = "embeddings-cache"
  })
}

# Processed Data Bucket
resource "google_storage_bucket" "processed" {
  name          = "${var.project_id}-videorag-processed-${var.environment}"
  location      = var.region
  project       = var.project_id
  force_destroy = var.environment != "prod"
  
  uniform_bucket_level_access = true
  
  versioning {
    enabled = true
  }
  
  labels = merge(var.labels, {
    type = "processed-data"
  })
}

# Artifact Registry for Container Images
resource "google_artifact_registry_repository" "containers" {
  location      = var.region
  repository_id = "videorag-containers-${var.environment}"
  description   = "Docker container images for VideoRAG services"
  format        = "DOCKER"
  project       = var.project_id
  
  labels = var.labels
}

# Firestore Database
resource "google_firestore_database" "database" {
  project                     = var.project_id
  name                        = "(default)"
  location_id                 = var.firestore_location
  type                        = "FIRESTORE_NATIVE"
  concurrency_mode            = "OPTIMISTIC"
  app_engine_integration_mode = "DISABLED"
  
  depends_on = [
    google_project_service.firestore
  ]
}

resource "google_project_service" "firestore" {
  project            = var.project_id
  service            = "firestore.googleapis.com"
  disable_on_destroy = false
}

# Firestore Indexes for Query Performance
resource "google_firestore_index" "query_history" {
  project    = var.project_id
  database   = google_firestore_database.database.name
  collection = "query_history"
  
  fields {
    field_path = "user_id"
    order      = "ASCENDING"
  }
  
  fields {
    field_path = "timestamp"
    order      = "DESCENDING"
  }
}

resource "google_firestore_index" "documents" {
  project    = var.project_id
  database   = google_firestore_database.database.name
  collection = "documents"
  
  fields {
    field_path = "status"
    order      = "ASCENDING"
  }
  
  fields {
    field_path = "created_at"
    order      = "DESCENDING"
  }
}

# Outputs
output "document_bucket_name" {
  description = "Name of the documents bucket"
  value       = google_storage_bucket.documents.name
}

output "document_bucket_url" {
  description = "URL of the documents bucket"
  value       = google_storage_bucket.documents.url
}

output "embeddings_bucket_name" {
  description = "Name of the embeddings bucket"
  value       = google_storage_bucket.embeddings.name
}

output "processed_bucket_name" {
  description = "Name of the processed data bucket"
  value       = google_storage_bucket.processed.name
}

output "artifact_registry_id" {
  description = "Artifact Registry repository ID"
  value       = google_artifact_registry_repository.containers.id
}

output "artifact_registry_url" {
  description = "Artifact Registry URL"
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.containers.repository_id}"
}

output "firestore_database" {
  description = "Firestore database name"
  value       = google_firestore_database.database.name
}
