variable "project_id" {
  description = "The GCP project ID"
  type        = string
}

variable "region" {
  description = "The GCP region"
  type        = string
}

variable "environment" {
  description = "Environment name"
  type        = string
}

variable "document_bucket_name" {
  description = "Name of the document storage bucket"
  type        = string
}

variable "artifact_registry_id" {
  description = "Artifact Registry repository ID"
  type        = string
}

variable "deployment_bucket" {
  description = "Bucket for function deployment artifacts"
  type        = string
  default     = ""
}

variable "api_max_instances" {
  description = "Maximum instances for API Gateway"
  type        = number
  default     = 100
}

variable "function_max_instances" {
  description = "Maximum instances for Cloud Functions"
  type        = number
  default     = 50
}

variable "labels" {
  description = "Labels to apply to resources"
  type        = map(string)
  default = {
    project    = "videorag"
    managed_by = "terraform"
  }
}
