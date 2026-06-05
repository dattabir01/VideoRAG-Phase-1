# Monitoring Module - Cloud Monitoring, Logging, and Alerting

# Notification Channel for Alerts
resource "google_monitoring_notification_channel" "email" {
  display_name = "VideoRAG Alert Email - ${upper(var.environment)}"
  type         = "email"
  project      = var.project_id
  
  labels = {
    email_address = var.alert_email
  }
  
  enabled = true
}

# Uptime Check for API Gateway
resource "google_monitoring_uptime_check_config" "api_gateway" {
  count        = var.api_gateway_service_name != "" ? 1 : 0
  display_name = "VideoRAG API Gateway - ${upper(var.environment)}"
  timeout      = "10s"
  period       = "60s"
  project      = var.project_id
  
  http_check {
    path         = "/health"
    port         = "443"
    use_ssl      = true
    validate_ssl = true
  }
  
  monitored_resource {
    type = "uptime_url"
    labels = {
      project_id = var.project_id
      host       = "${var.api_gateway_service_name}-${var.region}.run.app"
    }
  }
}

# Alert Policy - High Error Rate
resource "google_monitoring_alert_policy" "high_error_rate" {
  display_name = "VideoRAG High Error Rate - ${upper(var.environment)}"
  project      = var.project_id
  combiner     = "OR"
  
  conditions {
    display_name = "Error rate above 5%"
    
    condition_threshold {
      filter          = "resource.type=\"cloud_run_revision\" AND metric.type=\"run.googleapis.com/request_count\" AND metric.labels.response_code_class=\"5xx\""
      duration        = "300s"
      comparison      = "COMPARISON_GT"
      threshold_value = 0.05
      
      aggregations {
        alignment_period   = "60s"
        per_series_aligner = "ALIGN_RATE"
      }
    }
  }
  
  notification_channels = [google_monitoring_notification_channel.email.id]
  
  alert_strategy {
    auto_close = "1800s"
  }
  
  enabled = true
}

# Alert Policy - High Latency
resource "google_monitoring_alert_policy" "high_latency" {
  display_name = "VideoRAG High Latency - ${upper(var.environment)}"
  project      = var.project_id
  combiner     = "OR"
  
  conditions {
    display_name = "P95 latency above 10 seconds"
    
    condition_threshold {
      filter          = "resource.type=\"cloud_run_revision\" AND metric.type=\"run.googleapis.com/request_latencies\""
      duration        = "300s"
      comparison      = "COMPARISON_GT"
      threshold_value = 10000
      
      aggregations {
        alignment_period     = "60s"
        per_series_aligner   = "ALIGN_DELTA"
        cross_series_reducer = "REDUCE_PERCENTILE_95"
      }
    }
  }
  
  notification_channels = [google_monitoring_notification_channel.email.id]
  
  alert_strategy {
    auto_close = "1800s"
  }
  
  enabled = true
}

# Alert Policy - API Uptime
resource "google_monitoring_alert_policy" "api_down" {
  count        = var.api_gateway_service_name != "" ? 1 : 0
  display_name = "VideoRAG API Down - ${upper(var.environment)}"
  project      = var.project_id
  combiner     = "OR"
  
  conditions {
    display_name = "API endpoint is down"
    
    condition_threshold {
      filter          = "resource.type=\"uptime_url\" AND metric.type=\"monitoring.googleapis.com/uptime_check/check_passed\""
      duration        = "300s"
      comparison      = "COMPARISON_LT"
      threshold_value = 1
      
      aggregations {
        alignment_period   = "60s"
        per_series_aligner = "ALIGN_NEXT_OLDER"
      }
    }
  }
  
  notification_channels = [google_monitoring_notification_channel.email.id]
  
  alert_strategy {
    auto_close = "1800s"
  }
  
  enabled = true
}

# Log-based Metric - Critical Errors
resource "google_logging_metric" "critical_errors" {
  name    = "videorag_critical_errors_${var.environment}"
  project = var.project_id
  filter  = "severity>=ERROR AND resource.type=\"cloud_run_revision\" AND resource.labels.service_name=~\"videorag-.*\""
  
  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
    unit        = "1"
    
    labels {
      key         = "service"
      value_type  = "STRING"
      description = "Service name"
    }
  }
  
  label_extractors = {
    "service" = "EXTRACT(resource.labels.service_name)"
  }
}

# Dashboard for VideoRAG Metrics
resource "google_monitoring_dashboard" "videorag_dashboard" {
  project        = var.project_id
  dashboard_json = jsonencode({
    displayName = "VideoRAG System Dashboard - ${upper(var.environment)}"
    
    gridLayout = {
      widgets = [
        {
          title = "API Request Rate"
          xyChart = {
            dataSets = [{
              timeSeriesQuery = {
                timeSeriesFilter = {
                  filter = "resource.type=\"cloud_run_revision\" AND metric.type=\"run.googleapis.com/request_count\""
                  aggregation = {
                    alignmentPeriod  = "60s"
                    perSeriesAligner = "ALIGN_RATE"
                  }
                }
              }
            }]
          }
        },
        {
          title = "API Latency (P95)"
          xyChart = {
            dataSets = [{
              timeSeriesQuery = {
                timeSeriesFilter = {
                  filter = "resource.type=\"cloud_run_revision\" AND metric.type=\"run.googleapis.com/request_latencies\""
                  aggregation = {
                    alignmentPeriod    = "60s"
                    perSeriesAligner   = "ALIGN_DELTA"
                    crossSeriesReducer = "REDUCE_PERCENTILE_95"
                  }
                }
              }
            }]
          }
        },
        {
          title = "Error Rate"
          xyChart = {
            dataSets = [{
              timeSeriesQuery = {
                timeSeriesFilter = {
                  filter = "resource.type=\"cloud_run_revision\" AND metric.type=\"run.googleapis.com/request_count\" AND metric.labels.response_code_class=\"5xx\""
                  aggregation = {
                    alignmentPeriod  = "60s"
                    perSeriesAligner = "ALIGN_RATE"
                  }
                }
              }
            }]
          }
        },
        {
          title = "Function Executions"
          xyChart = {
            dataSets = [{
              timeSeriesQuery = {
                timeSeriesFilter = {
                  filter = "resource.type=\"cloud_function\" AND metric.type=\"cloudfunctions.googleapis.com/function/execution_count\""
                  aggregation = {
                    alignmentPeriod  = "60s"
                    perSeriesAligner = "ALIGN_RATE"
                  }
                }
              }
            }]
          }
        }
      ]
    }
  })
}

# Log Sink for BigQuery (optional analytics)
resource "google_logging_project_sink" "bigquery_sink" {
  name        = "videorag-logs-${var.environment}"
  project     = var.project_id
  destination = "bigquery.googleapis.com/projects/${var.project_id}/datasets/videorag_logs_${var.environment}"
  
  filter = "resource.type=\"cloud_run_revision\" OR resource.type=\"cloud_function\""
  
  unique_writer_identity = true
}

# Outputs
output "notification_channel_id" {
  description = "Notification channel ID"
  value       = google_monitoring_notification_channel.email.id
}

output "dashboard_url" {
  description = "Dashboard URL"
  value       = "https://console.cloud.google.com/monitoring/dashboards/custom/${google_monitoring_dashboard.videorag_dashboard.id}"
}
