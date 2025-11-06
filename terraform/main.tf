# Terraform configuration for GCP MLOps infrastructure
# This module provisions BigQuery, Cloud Storage, Vertex AI, and related resources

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
    "bigquery.googleapis.com",
    "bigquerymigration.googleapis.com",
    "storage.googleapis.com",
    "aiplatform.googleapis.com",
    "ml.googleapis.com",
    "cloudscheduler.googleapis.com",
    "cloudfunctions.googleapis.com",
    "run.googleapis.com",
    "artifactregistry.googleapis.com",
    "logging.googleapis.com",
    "monitoring.googleapis.com"
  ])

  service = each.value
  disable_on_destroy = false
}

# Service Account for Vertex AI workflows
resource "google_service_account" "vertex_ai_workflow" {
  account_id   = "${var.project_prefix}-vertex-ai-workflow"
  display_name = "Vertex AI Workflow Service Account"
  description  = "Service account for Vertex AI pipeline execution and model operations"
}

# Service Account for BigQuery operations
resource "google_service_account" "bigquery_ml" {
  account_id   = "${var.project_prefix}-bigquery-ml"
  display_name = "BigQuery ML Service Account"
  description  = "Service account for BigQuery ML operations"
}

# Grant permissions to Vertex AI workflow service account
resource "google_project_iam_member" "vertex_ai_workflow_permissions" {
  for_each = toset([
    "roles/aiplatform.user",
    "roles/bigquery.dataEditor",
    "roles/bigquery.jobUser",
    "roles/bigquery.admin",  # Changed from modelAdmin - this role doesn't exist at project level
    "roles/storage.objectAdmin",
    "roles/logging.logWriter",
    "roles/monitoring.metricWriter"
  ])

  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.vertex_ai_workflow.email}"
}

# Grant permissions to BigQuery ML service account
resource "google_project_iam_member" "bigquery_ml_permissions" {
  for_each = toset([
    "roles/bigquery.dataEditor",
    "roles/bigquery.jobUser",
    "roles/bigquery.admin",  # Changed from modelAdmin - this role doesn't exist at project level
    "roles/storage.objectViewer"
  ])

  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.bigquery_ml.email}"
}

# Cloud Storage bucket for pipeline artifacts and model storage
resource "google_storage_bucket" "mlops_artifacts" {
  name          = "${var.project_prefix}-mlops-artifacts-${random_id.bucket_suffix.hex}"
  location      = var.region
  force_destroy = var.force_destroy_resources

  uniform_bucket_level_access = true

  versioning {
    enabled = true
  }

  lifecycle_rule {
    condition {
      age = 90
    }
    action {
      type = "Delete"
    }
  }

  labels = var.labels
}

# Random ID for bucket name uniqueness
resource "random_id" "bucket_suffix" {
  byte_length = 4
}

# Get current authenticated user/client identity
data "google_client_openid_userinfo" "me" {}

# BigQuery Dataset for ML models and data
resource "google_bigquery_dataset" "ml_dataset" {
  dataset_id                  = var.bigquery_dataset_id
  friendly_name               = "ML Dataset"
  description                 = "Dataset for BigQuery ML models and training data"
  location                    = var.bigquery_location
  default_table_expiration_ms = var.bigquery_table_expiration_ms

  labels = var.labels

  # Grant OWNER access to service accounts (gives full permissions including table creation)
  access {
    role          = "OWNER"
    user_by_email = google_service_account.bigquery_ml.email
  }

  access {
    role          = "OWNER"
    user_by_email = google_service_account.vertex_ai_workflow.email
  }
  
  # Grant OWNER access to the authenticated user running Terraform
  # This allows Terraform to create tables in this dataset
  access {
    role   = "OWNER"
    user_by_email = data.google_client_openid_userinfo.me.email
  }
}

# BigQuery table for training data
resource "google_bigquery_table" "training_data" {
  dataset_id = google_bigquery_dataset.ml_dataset.dataset_id
  table_id   = var.training_table_id

  description = "Table containing training data for ML models"
  deletion_protection = false

  labels = var.labels

  # Schema will be auto-detected from CSV, but can be explicitly defined
  # dynamic "schema" {
  #   for_each = var.training_table_schema != null ? [1] : []
  #   content {
  #     fields = var.training_table_schema
  #   }
  # }
}

# BigQuery table for recent data (for drift detection)
resource "google_bigquery_table" "recent_data" {
  dataset_id = google_bigquery_dataset.ml_dataset.dataset_id
  table_id   = var.recent_data_table_id

  description = "Table containing recent data entries for drift detection"
  deletion_protection = false

  labels = var.labels
}

# BigQuery table for model evaluation metrics
resource "google_bigquery_table" "model_metrics" {
  dataset_id = google_bigquery_dataset.ml_dataset.dataset_id
  table_id   = var.model_metrics_table_id

  description = "Table storing model evaluation metrics and drift detection results"
  deletion_protection = false

  schema = jsonencode([
    {
      name = "timestamp"
      type = "TIMESTAMP"
      mode = "REQUIRED"
    },
    {
      name = "model_name"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "metric_name"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "metric_value"
      type = "FLOAT64"
      mode = "REQUIRED"
    },
    {
      name = "drift_detected"
      type = "BOOLEAN"
      mode = "NULLABLE"
    },
    {
      name = "drift_threshold"
      type = "FLOAT64"
      mode = "NULLABLE"
    },
    {
      name = "retraining_triggered"
      type = "BOOLEAN"
      mode = "NULLABLE"
    }
  ])

  labels = var.labels
}

# Vertex AI Pipeline (workflow definition)
# Note: The actual pipeline definition is in Python/KFP format
# This resource references the compiled pipeline template
# Make this optional - only create if the path is provided and non-empty
resource "google_storage_bucket_object" "pipeline_template" {
  count  = var.pipeline_template_path != "" && var.pipeline_template_path != null ? 1 : 0
  name   = "pipelines/drift-detection-pipeline.json"
  bucket = google_storage_bucket.mlops_artifacts.name
  source = var.pipeline_template_path

  depends_on = [google_storage_bucket.mlops_artifacts]
  
  lifecycle {
    ignore_changes = [source]
  }
}

# Cloud Scheduler job to trigger Vertex AI workflow periodically
# Note: For production, consider using Cloud Functions or Cloud Run to trigger pipelines
# This example uses HTTP target with OIDC authentication
resource "google_cloud_scheduler_job" "drift_detection_trigger" {
  name             = "${var.project_prefix}-drift-detection-trigger"
  description      = "Triggers Vertex AI workflow for drift detection and model retraining"
  schedule         = var.workflow_schedule
  time_zone        = var.timezone
  attempt_deadline = "1800s"
  paused           = false

  http_target {
    http_method = "POST"
    uri         = "https://${var.region}-aiplatform.googleapis.com/v1/projects/${var.project_id}/locations/${var.region}/pipelineJobs"
    
    headers = {
      "Content-Type" = "application/json"
    }

    body = base64encode(jsonencode({
      display_name = "${var.project_prefix}-drift-detection-${formatdate("YYYYMMDD-HHmmss", timestamp())}"
      pipeline_spec = {
        pipeline_root = "gs://${google_storage_bucket.mlops_artifacts.name}/pipeline-runs"
      }
      runtime_config = {
        parameters = {
          project_id           = var.project_id
          region               = var.region
          dataset_id           = google_bigquery_dataset.ml_dataset.dataset_id
          training_table_id    = google_bigquery_table.training_data.table_id
          recent_data_table_id = google_bigquery_table.recent_data.table_id
          model_metrics_table_id = google_bigquery_table.model_metrics.table_id
          model_name           = var.model_name
          model_type           = var.model_type
          target_column        = var.target_column
          drift_threshold      = var.drift_threshold
          performance_threshold = var.performance_threshold
          lookback_days        = var.lookback_days
        }
      }
      service_account = google_service_account.vertex_ai_workflow.email
    }))

    oidc_token {
      service_account_email = google_service_account.vertex_ai_workflow.email
      audience              = "https://${var.region}-aiplatform.googleapis.com/v1/projects/${var.project_id}/locations/${var.region}/pipelineJobs"
    }
  }

  depends_on = [
    google_project_service.required_apis,
    google_service_account.vertex_ai_workflow
  ]
}

