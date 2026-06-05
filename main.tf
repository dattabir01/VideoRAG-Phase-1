terraform {
  backend "gcs" {
    bucket = "REPLACE_WITH_YOUR_PROJECT_ID-terraform-state"
    prefix = "videorag/dev"
  }
}

module "videorag" {
  source = "../../"
  
  project_id  = var.project_id
  region      = var.region
  environment = "dev"
  
  labels = {
    project     = "videorag"
    environment = "dev"
    managed_by  = "terraform"
  }
}

output "api_gateway_url" {
  description = "Dev API Gateway URL"
  value       = module.videorag.api_gateway_url
}

output "document_bucket" {
  description = "Dev documents bucket"
  value       = module.videorag.document_bucket_name
}
