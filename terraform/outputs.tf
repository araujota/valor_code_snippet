output "project_id" {
  description = "GCP Project ID"
  value       = var.project_id
}

output "region" {
  description = "GCP Region"
  value       = var.region
}

output "bigquery_dataset_id" {
  description = "BigQuery Dataset ID"
  value       = google_bigquery_dataset.ml_dataset.dataset_id
}

output "bigquery_dataset_location" {
  description = "BigQuery Dataset Location"
  value       = google_bigquery_dataset.ml_dataset.location
}

output "training_table_id" {
  description = "Training Data Table ID"
  value       = google_bigquery_table.training_data.id
}

output "recent_data_table_id" {
  description = "Recent Data Table ID for drift detection"
  value       = google_bigquery_table.recent_data.id
}

output "model_metrics_table_id" {
  description = "Model Metrics Table ID"
  value       = google_bigquery_table.model_metrics.id
}

output "storage_bucket_name" {
  description = "Cloud Storage bucket for ML artifacts"
  value       = google_storage_bucket.mlops_artifacts.name
}

output "storage_bucket_url" {
  description = "Cloud Storage bucket URL"
  value       = google_storage_bucket.mlops_artifacts.url
}

output "vertex_ai_workflow_service_account" {
  description = "Service account email for Vertex AI workflows"
  value       = google_service_account.vertex_ai_workflow.email
}

output "bigquery_ml_service_account" {
  description = "Service account email for BigQuery ML operations"
  value       = google_service_account.bigquery_ml.email
}

output "pipeline_template_path" {
  description = "GCS path to pipeline template"
  value       = length(google_storage_bucket_object.pipeline_template) > 0 ? "gs://${google_storage_bucket.mlops_artifacts.name}/${google_storage_bucket_object.pipeline_template[0].name}" : null
}

output "scheduler_job_name" {
  description = "Cloud Scheduler job name for drift detection"
  value       = google_cloud_scheduler_job.drift_detection_trigger.name
}

