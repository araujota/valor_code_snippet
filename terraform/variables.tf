variable "project_id" {
  description = "GCP Project ID"
  type        = string
}

variable "region" {
  description = "GCP Region for resources"
  type        = string
  default     = "us-central1"
}

variable "project_prefix" {
  description = "Prefix for resource names (e.g., 'mlops', 'valor')"
  type        = string
  default     = "valor-mlops"
}

variable "bigquery_dataset_id" {
  description = "BigQuery dataset ID for ML models and data"
  type        = string
  default     = "ml_dataset"
}

variable "bigquery_location" {
  description = "Location for BigQuery dataset (US, EU, etc.)"
  type        = string
  default     = "US"
}

variable "bigquery_table_expiration_ms" {
  description = "Default table expiration time in milliseconds"
  type        = number
  default     = null
}

variable "training_table_id" {
  description = "BigQuery table ID for training data"
  type        = string
  default     = "training_data"
}

variable "recent_data_table_id" {
  description = "BigQuery table ID for recent data (drift detection)"
  type        = string
  default     = "recent_data"
}

variable "model_metrics_table_id" {
  description = "BigQuery table ID for storing model metrics"
  type        = string
  default     = "model_metrics"
}

variable "pipeline_template_path" {
  description = "Local path to compiled Vertex AI pipeline template JSON file (leave empty to skip upload)"
  type        = string
  default     = ""  # Empty by default - user can compile and upload later
}

variable "workflow_schedule" {
  description = "Cron schedule for workflow execution (e.g., '0 */6 * * *' for every 6 hours)"
  type        = string
  default     = "0 */6 * * *"
}

variable "timezone" {
  description = "Timezone for Cloud Scheduler (e.g., 'America/New_York')"
  type        = string
  default     = "UTC"
}

variable "drift_threshold" {
  description = "Threshold for detecting data drift (0.0 to 1.0)"
  type        = number
  default     = 0.15
}

variable "performance_threshold" {
  description = "Minimum performance threshold for model retraining (e.g., 0.85 for 85% accuracy)"
  type        = number
  default     = 0.80
}

variable "lookback_days" {
  description = "Number of days to look back for recent data analysis"
  type        = number
  default     = 7
}

variable "model_name" {
  description = "Name of the BigQuery ML model"
  type        = string
  default     = "ml_model"
}

variable "model_type" {
  description = "Type of BigQuery ML model (linear_reg, logistic_reg, etc.)"
  type        = string
  default     = "linear_reg"
}

variable "target_column" {
  description = "Name of the target/label column"
  type        = string
  default     = "target"
}

variable "force_destroy_resources" {
  description = "Allow destruction of resources even if they contain data"
  type        = bool
  default     = false
}

variable "labels" {
  description = "Labels to apply to all resources"
  type        = map(string)
  default = {
    managed_by = "terraform"
    project    = "mlops"
  }
}

