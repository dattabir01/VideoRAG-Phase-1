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

variable "vertex_search_location" {
  description = "Vertex AI Search location"
  type        = string
  default     = "global"
}

variable "gemini_model" {
  description = "Gemini model name"
  type        = string
  default     = "gemini-pro"
}

variable "gemini_temperature" {
  description = "Gemini temperature setting"
  type        = number
  default     = 0.2
}

variable "gemini_max_tokens" {
  description = "Gemini max output tokens"
  type        = number
  default     = 2048
}

variable "gemini_top_p" {
  description = "Gemini top-p setting"
  type        = number
  default     = 0.95
}

variable "labels" {
  description = "Labels to apply to resources"
  type        = map(string)
  default = {
    project    = "videorag"
    managed_by = "terraform"
  }
}
