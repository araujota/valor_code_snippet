# GCP MLOps & IaC Project

A production-ready MLOps project demonstrating Infrastructure as Code (Terraform) and automated model monitoring, drift detection, and retraining on Google Cloud Platform.

## Architecture

This project provisions:
- **BigQuery** datasets and tables for ML models and data
- **Cloud Storage** buckets for pipeline artifacts
- **Vertex AI Pipelines** for automated drift detection and model retraining
- **Cloud Scheduler** for periodic workflow execution
- **IAM** service accounts and permissions

## Prerequisites

Before starting, ensure you have:

- Google Cloud Project with billing enabled
- Terraform >= 1.5.0 (install from [terraform.io](https://www.terraform.io/downloads))
- Python 3.10+ (check with `python3 --version`)
- pip3 (install with `sudo apt install python3-pip` if needed)
- Google Cloud SDK (`gcloud`) installed and configured
  - Install: https://cloud.google.com/sdk/docs/install
  - Authenticate: `gcloud auth login`
  - Set project: `gcloud config set project YOUR_PROJECT_ID`
- Service account with appropriate permissions (or use your user account with Editor role)

## End-to-End Setup Guide

### Step 1: Initial Project Setup

The project includes a convenience script that checks prerequisites and sets up the initial environment:

```bash
# Make the script executable (if needed)
chmod +x scripts/setup.sh

# Run the setup script
./scripts/setup.sh
```

What `scripts/setup.sh` does:
- Checks for required tools (terraform, gcloud, python3)
- Prompts for your GCP Project ID (or uses `$GCP_PROJECT_ID` if set)
- Creates `terraform/terraform.tfvars` from the example file if it doesn't exist
- Installs Python dependencies for scripts (google-cloud-bigquery, google-cloud-bigquery-storage)
- Sets up a Python virtual environment for pipelines (`pipelines/venv`)
- Provides next steps

**Note:** After running `setup.sh`, you must edit `terraform/terraform.tfvars` with your project configuration before proceeding.

### Step 2: Configure Terraform Variables

Edit the Terraform configuration file with your project details:

```bash
# Copy the example file if setup.sh didn't create it
cp terraform/terraform.tfvars.example terraform/terraform.tfvars

# Edit with your preferred editor
nano terraform/terraform.tfvars
# or
vim terraform/terraform.tfvars
```

Key values to configure in `terraform/terraform.tfvars`:
- `project_id`: Your GCP Project ID
- `region`: GCP region (e.g., `us-central1`)
- `dataset_id`: BigQuery dataset name
- `drift_threshold`: Threshold for drift detection (default: 0.15)
- `performance_threshold`: Minimum model performance (default: 0.80)
- `lookback_days`: Days to analyze for drift (default: 7)
- `workflow_schedule`: Cron schedule for pipeline execution

### Step 3: Provision Infrastructure with Terraform

Initialize and apply Terraform to create all GCP resources:

```bash
cd terraform

# Initialize Terraform (downloads providers)
terraform init

# Review what will be created
terraform plan

# Apply the configuration (creates resources)
terraform apply
```

This will create:
- BigQuery datasets and tables
- Cloud Storage buckets
- IAM service accounts
- Cloud Scheduler jobs (if configured)

**Important:** Save the Terraform outputs - the scripts use them automatically. You can view them with:
```bash
terraform output
```

### Step 4: Prepare Your Data

Before loading data to BigQuery, upload your CSV file to Google Cloud Storage:

```bash
# Create a bucket (if not already created by Terraform)
gsutil mb gs://your-bucket-name

# Upload your CSV file
gsutil cp your-data.csv gs://your-bucket-name/your-data.csv
```

### Step 5: Load Training Data to BigQuery

Use the provided script to load your CSV data into BigQuery. The script automatically reads configuration from Terraform outputs.

**Option A: Using the wrapper script (recommended)**

The `scripts/run_with_venv.sh` script automatically:
- Creates a virtual environment if it doesn't exist (`scripts/venv`)
- Installs required dependencies from `scripts/requirements.txt`
- Activates the virtual environment
- Runs the Python script with all arguments

```bash
# From project root
./scripts/run_with_venv.sh scripts/load_data_to_bigquery.py \
  --source-uri gs://your-bucket-name/your-data.csv
```

**Option B: Manual activation**

```bash
# Create and activate virtual environment (if not already done)
python3 -m venv scripts/venv
source scripts/venv/bin/activate

# Install dependencies
pip install --upgrade pip
pip install -r scripts/requirements.txt

# Run the script
python scripts/load_data_to_bigquery.py \
  --source-uri gs://your-bucket-name/your-data.csv
```

The script automatically reads `project_id`, `dataset_id`, and `table_id` from Terraform outputs. You can override any value if needed:

```bash
./scripts/run_with_venv.sh scripts/load_data_to_bigquery.py \
  --source-uri gs://your-bucket-name/your-data.csv \
  --table-id custom_table \
  --project-id custom-project
```

### Step 6: Train Initial Model

Train your initial BigQuery ML model. The script automatically uses Terraform configuration.

**Using the wrapper script:**

```bash
./scripts/run_with_venv.sh scripts/train_initial_model.py \
  --target-column YOUR_TARGET_COLUMN
```

**Manual activation:**

```bash
source scripts/venv/bin/activate
python scripts/train_initial_model.py --target-column YOUR_TARGET_COLUMN
```

The script automatically reads:
- `project_id` from Terraform
- `dataset_id` from Terraform
- `training_table_id` from Terraform
- `model_name` from Terraform
- `model_type` from Terraform (default: `linear_reg`)

You can override any value:

```bash
./scripts/run_with_venv.sh scripts/train_initial_model.py \
  --target-column price \
  --model-name custom_model \
  --model-type logistic_reg \
  --project-id custom-project
```

### Step 7: Compile and Deploy Pipeline

The pipeline monitors for drift and automatically retrains models when thresholds are exceeded.

**Option A: Using the setup script (recommended)**

The `pipelines/setup_pipeline.sh` script automatically:
- Creates a virtual environment if it doesn't exist (`pipelines/venv`)
- Installs pipeline dependencies from `pipelines/requirements.txt`
- Compiles the pipeline to JSON format
- Provides next steps for deployment

```bash
# Make executable if needed
chmod +x pipelines/setup_pipeline.sh

# Run the setup script
./pipelines/setup_pipeline.sh
```

**Option B: Manual compilation**

```bash
cd pipelines

# Create virtual environment (if not already done)
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install --upgrade pip
pip install -r requirements.txt

# Compile the pipeline
python compile_pipeline.py
```

This creates `pipelines/drift_detection_pipeline.json`.

### Step 8: Upload Pipeline to Cloud Storage

Upload the compiled pipeline JSON to your GCS bucket:

```bash
# Get your storage bucket name from Terraform
cd terraform
terraform output storage_bucket_name

# Upload the pipeline (replace YOUR-BUCKET-NAME with the output above)
cd ../pipelines
gsutil cp drift_detection_pipeline.json gs://YOUR-BUCKET-NAME/pipelines/
```

### Step 9: Run the Pipeline

**Option A: Automatic execution via Cloud Scheduler**

If you configured Cloud Scheduler in Terraform, the pipeline will run automatically on the schedule. You can view scheduled jobs in the [Cloud Scheduler Console](https://console.cloud.google.com/cloudscheduler).

**Option B: Manual execution**

Run the pipeline manually using the provided script:

```bash
# Using the wrapper script
./scripts/run_with_venv.sh scripts/run_pipeline.py \
  --project-id YOUR_PROJECT_ID \
  --region us-central1 \
  --pipeline-template gs://YOUR-BUCKET-NAME/pipelines/drift_detection_pipeline.json \
  --pipeline-root gs://YOUR-BUCKET-NAME/pipeline-runs
```

Or manually:

```bash
source scripts/venv/bin/activate
python scripts/run_pipeline.py \
  --project-id YOUR_PROJECT_ID \
  --region us-central1 \
  --pipeline-template gs://YOUR-BUCKET-NAME/pipelines/drift_detection_pipeline.json \
  --pipeline-root gs://YOUR-BUCKET-NAME/pipeline-runs
```

## Shell Scripts Overview

This project includes several convenience shell scripts to simplify setup and execution:

### `scripts/setup.sh`

Initial project setup script that:
- Validates prerequisites (terraform, gcloud, python3)
- Prompts for GCP Project ID
- Creates `terraform.tfvars` from example
- Installs Python dependencies
- Sets up pipeline virtual environment

**Usage:**
```bash
./scripts/setup.sh
```

### `scripts/run_with_venv.sh`

Wrapper script that automatically manages the Python virtual environment for scripts:
- Creates `scripts/venv` if it doesn't exist
- Installs/updates dependencies from `scripts/requirements.txt`
- Activates the virtual environment
- Executes the Python script with all provided arguments

**Usage:**
```bash
./scripts/run_with_venv.sh scripts/SCRIPT_NAME.py [arguments]
```

**Examples:**
```bash
# Load data
./scripts/run_with_venv.sh scripts/load_data_to_bigquery.py --source-uri gs://bucket/file.csv

# Train model
./scripts/run_with_venv.sh scripts/train_initial_model.py --target-column price

# Run pipeline
./scripts/run_with_venv.sh scripts/run_pipeline.py --project-id my-project --region us-central1 ...
```

### `pipelines/setup_pipeline.sh`

Pipeline setup and compilation script that:
- Creates `pipelines/venv` if it doesn't exist
- Installs/updates pipeline dependencies
- Compiles the pipeline to JSON format
- Provides deployment instructions

**Usage:**
```bash
./pipelines/setup_pipeline.sh
```

## Configuration

### Terraform Configuration

Key configuration parameters in `terraform/terraform.tfvars`:

- `project_id`: Your GCP Project ID (required)
- `region`: GCP region for resources (default: `us-central1`)
- `dataset_id`: BigQuery dataset name (default: `ml_dataset`)
- `drift_threshold`: Threshold for drift detection (default: `0.15`)
- `performance_threshold`: Minimum model performance (default: `0.80`)
- `lookback_days`: Days to analyze for drift (default: `7`)
- `workflow_schedule`: Cron schedule for pipeline execution (default: `0 */6 * * *`)

### Optional Configuration File

You can also use `config/config.yaml` for script configuration. Copy the example:

```bash
cp config/config.yaml.example config/config.yaml
```

Then edit with your values. Some scripts can read from this file as an alternative to Terraform outputs.

## Project Structure

```
.
├── terraform/              # Terraform IaC definitions
│   ├── main.tf            # Main infrastructure definitions
│   ├── variables.tf        # Variable declarations
│   ├── outputs.tf          # Output definitions
│   ├── terraform.tfvars    # Your configuration (create from example)
│   └── terraform.tfvars.example  # Example configuration
├── pipelines/              # Vertex AI pipeline code
│   ├── drift_detection_pipeline.py  # Pipeline definition
│   ├── compile_pipeline.py         # Compilation script
│   ├── setup_pipeline.sh           # Setup and compile script
│   ├── requirements.txt            # Python dependencies
│   └── venv/                       # Virtual environment (created by setup)
├── scripts/                # Utility scripts
│   ├── load_data_to_bigquery.py    # Load CSV to BigQuery
│   ├── train_initial_model.py      # Train initial ML model
│   ├── run_pipeline.py             # Execute Vertex AI pipeline
│   ├── predict.py                  # Make predictions
│   ├── list_table_columns.py      # List BigQuery table columns
│   ├── setup.sh                    # Initial project setup
│   ├── run_with_venv.sh            # Virtual environment wrapper
│   ├── requirements.txt            # Python dependencies
│   └── venv/                       # Virtual environment (created by scripts)
├── config/                 # Configuration files
│   └── config.yaml.example  # Example configuration
├── Makefile                # Make targets for common tasks
└── README.md               # This file
```

## Monitoring

After deployment, monitor your MLOps pipeline:

- **Vertex AI Pipelines**: View pipeline runs in the [Vertex AI Pipelines Console](https://console.cloud.google.com/vertex-ai/pipelines)
- **Model Metrics**: Check metrics in BigQuery:
  ```sql
  SELECT * FROM ml_dataset.model_metrics ORDER BY timestamp DESC
  ```
- **Cloud Scheduler**: Monitor scheduled jobs in the [Cloud Scheduler Console](https://console.cloud.google.com/cloudscheduler)
- **BigQuery**: View your models:
  ```sql
  SELECT * FROM ml_dataset.INFORMATION_SCHEMA.MODELS
  ```

## Cleanup

To remove all provisioned resources:

**Using Make (recommended):**
```bash
make destroy
```

**Or manually:**
```bash
cd terraform
terraform apply -var="force_destroy_resources=true"
terraform destroy -var="force_destroy_resources=true"
```

This will remove:
- BigQuery datasets and tables (including all data)
- Cloud Storage buckets (including all objects)
- Vertex AI pipelines and configurations
- Cloud Scheduler jobs
- IAM service accounts and bindings

**Warning:** This operation cannot be undone. Make sure you have backups of any important data.

The `make destroy` command automatically:
1. Prepares resources for destruction (enables `force_destroy` on buckets)
2. Disables deletion protection on tables
3. Destroys all resources

## Troubleshooting

### Virtual Environment Issues

If you encounter issues with virtual environments:

1. **Permission errors**: Ensure scripts are executable:
   ```bash
   chmod +x scripts/*.sh pipelines/*.sh
   ```

2. **Python not found**: Ensure Python 3 is installed:
   ```bash
   python3 --version
   ```

3. **Dependencies not installing**: Try upgrading pip first:
   ```bash
   python3 -m pip install --upgrade pip
   ```

### Terraform Issues

1. **Provider authentication**: Ensure you're authenticated:
   ```bash
   gcloud auth application-default login
   ```

2. **Project not found**: Verify your project ID:
   ```bash
   gcloud projects list
   gcloud config set project YOUR_PROJECT_ID
   ```

### BigQuery Issues

1. **Permission denied**: Ensure your service account has BigQuery Admin or Editor role
2. **Table not found**: Verify Terraform outputs match your expectations:
   ```bash
   cd terraform && terraform output
   ```

### Pipeline Issues

1. **Compilation fails**: Ensure all dependencies are installed:
   ```bash
   cd pipelines
   source venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Pipeline job fails**: Check logs in the Vertex AI Console or use:
   ```bash
   gcloud ai pipeline-jobs list --region=us-central1
   ```

## Notes

- **CSV Data**: Ensure your CSV data is uploaded to Cloud Storage before running `load_data_to_bigquery.py`
- **Terraform Outputs**: Scripts automatically read from Terraform outputs for single source of truth
- **Virtual Environments**: Each directory (`scripts/`, `pipelines/`) has its own virtual environment
- **Automation**: The pipeline automatically detects drift and retrains models when thresholds are exceeded
- **Metrics**: All metrics are logged to BigQuery for historical tracking
- **Service Accounts**: Terraform creates service accounts with minimal required permissions

## Additional Resources

- [Terraform Google Provider Documentation](https://registry.terraform.io/providers/hashicorp/google/latest/docs)
- [Vertex AI Pipelines Documentation](https://cloud.google.com/vertex-ai/docs/pipelines)
- [BigQuery ML Documentation](https://cloud.google.com/bigquery-ml/docs)
- [Cloud Scheduler Documentation](https://cloud.google.com/scheduler/docs)
