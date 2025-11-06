.PHONY: help setup setup-terraform init plan apply destroy prepare-destroy \
	load-data train-model compile-pipeline upload-pipeline run-pipeline \
	setup-infra full-setup workflow

# Default target
help:
	@echo "======================================================================"
	@echo "GCP MLOps & IaC Project - Makefile Commands"
	@echo "======================================================================"
	@echo ""
	@echo "SETUP & CONFIGURATION:"
	@echo "  make setup              - Run initial project setup (checks prerequisites, sets up venvs)"
	@echo "  make setup-terraform    - Copy terraform.tfvars.example to terraform.tfvars"
	@echo ""
	@echo "TERRAFORM OPERATIONS:"
	@echo "  make init               - Initialize Terraform"
	@echo "  make plan               - Plan Terraform changes"
	@echo "  make apply              - Apply Terraform changes (creates infrastructure)"
	@echo "  make prepare-destroy    - Prepare resources for destruction (enables force_destroy)"
	@echo "  make destroy            - Destroy all Terraform resources (includes prepare-destroy)"
	@echo "  make setup-infra        - Initialize and apply Terraform (setup + init + plan + apply)"
	@echo ""
	@echo "DATA & MODEL OPERATIONS:"
	@echo "  make load-data SOURCE_URI=gs://bucket/file.csv"
	@echo "                           - Load CSV data to BigQuery (uses Terraform config)"
	@echo "  make train-model TARGET_COLUMN=your_target"
	@echo "                           - Train initial BigQuery ML model (uses Terraform config)"
	@echo ""
	@echo "PIPELINE OPERATIONS:"
	@echo "  make compile-pipeline   - Compile Vertex AI pipeline (uses setup_pipeline.sh)"
	@echo "  make upload-pipeline    - Upload compiled pipeline to Cloud Storage"
	@echo "  make run-pipeline       - Run Vertex AI pipeline manually"
	@echo "                           Requires: PROJECT_ID, REGION, PIPELINE_TEMPLATE, PIPELINE_ROOT"
	@echo ""
	@echo "WORKFLOW TARGETS (End-to-End):"
	@echo "  make full-setup         - Complete setup: setup + terraform init/apply"
	@echo "  make workflow           - Full workflow: setup + infra + load-data + train + compile"
	@echo "                           Requires: SOURCE_URI, TARGET_COLUMN"
	@echo ""
	@echo "EXAMPLES:"
	@echo "  # Complete end-to-end workflow"
	@echo "  make workflow SOURCE_URI=gs://bucket/data.csv TARGET_COLUMN=price"
	@echo ""
	@echo "  # Step-by-step approach"
	@echo "  make setup"
	@echo "  make setup-infra"
	@echo "  make load-data SOURCE_URI=gs://bucket/data.csv"
	@echo "  make train-model TARGET_COLUMN=price"
	@echo "  make compile-pipeline"
	@echo "  make upload-pipeline"
	@echo ""

# ============================================================================
# SETUP & CONFIGURATION
# ============================================================================

setup:
	@echo "======================================================================"
	@echo "Running initial project setup..."
	@echo "======================================================================"
	@chmod +x scripts/setup.sh 2>/dev/null || true
	@chmod +x scripts/run_with_venv.sh 2>/dev/null || true
	@chmod +x pipelines/setup_pipeline.sh 2>/dev/null || true
	@./scripts/setup.sh
	@echo ""
	@echo "✓ Setup complete! Next: Edit terraform/terraform.tfvars then run 'make setup-infra'"

setup-terraform:
	@echo "Setting up Terraform configuration..."
	@if [ ! -f terraform/terraform.tfvars ]; then \
		cp terraform/terraform.tfvars.example terraform/terraform.tfvars; \
		echo "✓ Created terraform/terraform.tfvars from example"; \
		echo "⚠ Please edit terraform/terraform.tfvars with your configuration"; \
	else \
		echo "✓ terraform/terraform.tfvars already exists"; \
	fi

# ============================================================================
# TERRAFORM OPERATIONS
# ============================================================================

init:
	@echo "Initializing Terraform..."
	cd terraform && terraform init

plan: setup-terraform
	@echo "Planning Terraform changes..."
	cd terraform && terraform plan

apply: setup-terraform
	@echo "Applying Terraform configuration..."
	cd terraform && terraform apply

prepare-destroy:
	@echo "======================================================================"
	@echo "Preparing resources for destruction..."
	@echo "======================================================================"
	@echo "This will:"
	@echo "  1. Delete all BigQuery ML models from the dataset"
	@echo "  2. Enable force_destroy on storage bucket (to allow deletion with objects)"
	@echo "  3. Ensure deletion_protection is disabled on all tables"
	@echo ""
	@echo "Step 1: Deleting BigQuery ML models..."
	@PROJECT_ID=$$(cd terraform && terraform output -raw project_id 2>/dev/null || echo ""); \
	DATASET_ID=$$(cd terraform && terraform output -raw bigquery_dataset_id 2>/dev/null || echo ""); \
	if [ -n "$$PROJECT_ID" ] && [ -n "$$DATASET_ID" ]; then \
		echo "Deleting all ML models from dataset $$PROJECT_ID:$$DATASET_ID..."; \
		bq query --use_legacy_sql=false --format=json \
			"SELECT model_id FROM \`$$PROJECT_ID.$$DATASET_ID.INFORMATION_SCHEMA.MODELS\`" 2>/dev/null | \
			jq -r '.[] | .model_id' 2>/dev/null | \
			while read model_id; do \
				if [ -n "$$model_id" ]; then \
					echo "  Deleting model: $$model_id"; \
					bq rm -f -m $$PROJECT_ID:$$DATASET_ID.$$model_id 2>/dev/null || true; \
				fi; \
			done || echo "  ⚠ Could not list/delete models (may not have any, bq/jq not available, or already deleted)"; \
	else \
		echo "  ⚠ Could not get project_id or dataset_id from Terraform outputs"; \
	fi
	@echo ""
	@echo "Step 2: Applying Terraform changes to enable destruction..."
	@cd terraform && terraform apply -var="force_destroy_resources=true" -auto-approve || \
		(echo "⚠ Warning: Some resources may not be ready for destruction. Continuing anyway..." && true)
	@echo ""
	@echo "✓ Resources prepared for destruction"

destroy: prepare-destroy
	@echo "======================================================================"
	@echo "⚠ WARNING: This will destroy ALL Terraform resources!"
	@echo "======================================================================"
	@echo "This includes:"
	@echo "  - BigQuery datasets and tables (including all data)"
	@echo "  - Cloud Storage buckets (including all objects)"
	@echo "  - Vertex AI pipelines and configurations"
	@echo "  - Cloud Scheduler jobs"
	@echo "  - Service accounts and IAM bindings"
	@echo ""
	@read -p "Are you sure you want to destroy everything? (type 'yes' to continue): " confirm && [ "$$confirm" = "yes" ] || exit 1
	@echo ""
	@echo "Destroying resources..."
	@cd terraform && terraform destroy -var="force_destroy_resources=true" -auto-approve || \
		(echo "" && echo "⚠ If destruction failed, you may need to:" && \
		 echo "  1. Manually delete all BigQuery ML models:" && \
		 echo "     bq ls -d PROJECT_ID:DATASET_ID (list models)" && \
		 echo "     bq rm -f -m PROJECT_ID:DATASET_ID.MODEL_NAME (delete each model)" && \
		 echo "  2. Manually delete objects from Cloud Storage buckets" && \
		 echo "  3. Ensure deletion_protection is false on all BigQuery tables" && \
		 echo "  4. Run: make prepare-destroy" && \
		 echo "  5. Then run: make destroy" && exit 1)
	@echo ""
	@echo "✓ All resources destroyed successfully!"

setup-infra: setup-terraform init apply
	@echo ""
	@echo "✓ Infrastructure setup complete!"
	@echo "Next steps:"
	@echo "  1. Load data: make load-data SOURCE_URI=gs://bucket/file.csv"
	@echo "  2. Train model: make train-model TARGET_COLUMN=your_target"
	@echo "  3. Compile pipeline: make compile-pipeline"

# ============================================================================
# DATA & MODEL OPERATIONS
# ============================================================================

load-data:
	@if [ -z "$(SOURCE_URI)" ]; then \
		echo "❌ Error: SOURCE_URI is required"; \
		echo "Usage: make load-data SOURCE_URI=gs://bucket/file.csv"; \
		exit 1; \
	fi
	@echo "======================================================================"
	@echo "Loading data to BigQuery..."
	@echo "Source: $(SOURCE_URI)"
	@echo "======================================================================"
	@chmod +x scripts/run_with_venv.sh 2>/dev/null || true
	@./scripts/run_with_venv.sh scripts/load_data_to_bigquery.py --source-uri $(SOURCE_URI)
	@echo ""
	@echo "✓ Data loaded successfully!"

train-model:
	@if [ -z "$(TARGET_COLUMN)" ]; then \
		echo "❌ Error: TARGET_COLUMN is required"; \
		echo "Usage: make train-model TARGET_COLUMN=your_target_column"; \
		exit 1; \
	fi
	@echo "======================================================================"
	@echo "Training BigQuery ML model..."
	@echo "Target column: $(TARGET_COLUMN)"
	@echo "======================================================================"
	@chmod +x scripts/run_with_venv.sh 2>/dev/null || true
	@./scripts/run_with_venv.sh scripts/train_initial_model.py --target-column $(TARGET_COLUMN)
	@echo ""
	@echo "✓ Model training complete!"

# ============================================================================
# PIPELINE OPERATIONS
# ============================================================================

compile-pipeline:
	@echo "======================================================================"
	@echo "Compiling Vertex AI pipeline..."
	@echo "======================================================================"
	@chmod +x pipelines/setup_pipeline.sh 2>/dev/null || true
	@./pipelines/setup_pipeline.sh
	@echo ""
	@echo "✓ Pipeline compiled: pipelines/drift_detection_pipeline.json"

upload-pipeline:
	@echo "======================================================================"
	@echo "Uploading pipeline to Cloud Storage..."
	@echo "======================================================================"
	@if [ ! -f pipelines/drift_detection_pipeline.json ]; then \
		echo "❌ Error: Pipeline not compiled. Run 'make compile-pipeline' first"; \
		exit 1; \
	fi
	@echo "Getting storage bucket from Terraform..."
	@BUCKET=$$(cd terraform && terraform output -raw storage_bucket_name 2>/dev/null || echo ""); \
	if [ -z "$$BUCKET" ]; then \
		echo "❌ Error: Could not get storage bucket from Terraform"; \
		echo "   Make sure Terraform has been applied and outputs are available"; \
		exit 1; \
	fi; \
	echo "Uploading to gs://$$BUCKET/pipelines/drift_detection_pipeline.json"; \
	gsutil cp pipelines/drift_detection_pipeline.json gs://$$BUCKET/pipelines/ || \
	(echo "Creating pipelines directory..." && gsutil mkdir -p gs://$$BUCKET/pipelines && \
	 gsutil cp pipelines/drift_detection_pipeline.json gs://$$BUCKET/pipelines/); \
	echo ""
	@echo "✓ Pipeline uploaded successfully!"
	@echo "Pipeline location: gs://$$(cd terraform && terraform output -raw storage_bucket_name)/pipelines/drift_detection_pipeline.json"

run-pipeline:
	@if [ -z "$(PROJECT_ID)" ] || [ -z "$(REGION)" ] || [ -z "$(PIPELINE_TEMPLATE)" ] || [ -z "$(PIPELINE_ROOT)" ]; then \
		echo "❌ Error: Missing required parameters"; \
		echo "Usage: make run-pipeline PROJECT_ID=... REGION=... PIPELINE_TEMPLATE=... PIPELINE_ROOT=..."; \
		echo ""; \
		echo "Example (auto-detect from Terraform):"; \
		echo "  make run-pipeline-auto"; \
		exit 1; \
	fi
	@echo "======================================================================"
	@echo "Running Vertex AI pipeline..."
	@echo "Project: $(PROJECT_ID)"
	@echo "Region: $(REGION)"
	@echo "Template: $(PIPELINE_TEMPLATE)"
	@echo "Root: $(PIPELINE_ROOT)"
	@echo "======================================================================"
	@chmod +x scripts/run_with_venv.sh 2>/dev/null || true
	@./scripts/run_with_venv.sh scripts/run_pipeline.py \
		--project-id $(PROJECT_ID) \
		--region $(REGION) \
		--pipeline-template $(PIPELINE_TEMPLATE) \
		--pipeline-root $(PIPELINE_ROOT)
	@echo ""
	@echo "✓ Pipeline job submitted!"

run-pipeline-auto: upload-pipeline
	@echo "======================================================================"
	@echo "Running Vertex AI pipeline (auto-configured from Terraform)..."
	@echo "======================================================================"
	@PROJECT_ID=$$(cd terraform && terraform output -raw project_id 2>/dev/null || echo ""); \
	REGION=$$(cd terraform && terraform output -raw region 2>/dev/null || echo "us-central1"); \
	BUCKET=$$(cd terraform && terraform output -raw storage_bucket_name 2>/dev/null || echo ""); \
	if [ -z "$$PROJECT_ID" ] || [ -z "$$BUCKET" ]; then \
		echo "❌ Error: Could not get configuration from Terraform"; \
		echo "   Make sure Terraform has been applied and outputs are available"; \
		exit 1; \
	fi; \
	PIPELINE_TEMPLATE=gs://$$BUCKET/pipelines/drift_detection_pipeline.json; \
	PIPELINE_ROOT=gs://$$BUCKET/pipeline-runs; \
	echo "Project: $$PROJECT_ID"; \
	echo "Region: $$REGION"; \
	echo "Template: $$PIPELINE_TEMPLATE"; \
	echo "Root: $$PIPELINE_ROOT"; \
	echo ""; \
	chmod +x scripts/run_with_venv.sh 2>/dev/null || true; \
	./scripts/run_with_venv.sh scripts/run_pipeline.py \
		--project-id $$PROJECT_ID \
		--region $$REGION \
		--pipeline-template $$PIPELINE_TEMPLATE \
		--pipeline-root $$PIPELINE_ROOT
	@echo ""
	@echo "✓ Pipeline job submitted!"

# ============================================================================
# WORKFLOW TARGETS (End-to-End)
# ============================================================================

full-setup: setup setup-terraform init apply
	@echo ""
	@echo "======================================================================"
	@echo "✓ Full setup complete!"
	@echo "======================================================================"
	@echo ""
	@echo "Next steps:"
	@echo "  1. Load your data:"
	@echo "     make load-data SOURCE_URI=gs://your-bucket/your-data.csv"
	@echo ""
	@echo "  2. Train your model:"
	@echo "     make train-model TARGET_COLUMN=your_target_column"
	@echo ""
	@echo "  3. Compile and deploy pipeline:"
	@echo "     make compile-pipeline"
	@echo "     make upload-pipeline"
	@echo "     make run-pipeline-auto"

workflow: setup setup-terraform
	@if [ -z "$(SOURCE_URI)" ] || [ -z "$(TARGET_COLUMN)" ]; then \
		echo "❌ Error: SOURCE_URI and TARGET_COLUMN are required"; \
		echo "Usage: make workflow SOURCE_URI=gs://bucket/file.csv TARGET_COLUMN=your_target"; \
		exit 1; \
	fi
	@echo "======================================================================"
	@echo "Running complete workflow..."
	@echo "======================================================================"
	@echo "This will:"
	@echo "  1. Run initial setup"
	@echo "  2. Initialize and apply Terraform"
	@echo "  3. Load data from $(SOURCE_URI)"
	@echo "  4. Train model with target column: $(TARGET_COLUMN)"
	@echo "  5. Compile pipeline"
	@echo "  6. Upload pipeline to Cloud Storage"
	@echo ""
	@read -p "Continue? (y/n): " confirm && [ "$$confirm" = "y" ] || exit 1
	@echo ""
	@$(MAKE) init
	@$(MAKE) apply
	@echo ""
	@$(MAKE) load-data SOURCE_URI=$(SOURCE_URI)
	@echo ""
	@$(MAKE) train-model TARGET_COLUMN=$(TARGET_COLUMN)
	@echo ""
	@$(MAKE) compile-pipeline
	@echo ""
	@$(MAKE) upload-pipeline
	@echo ""
	@echo "======================================================================"
	@echo "✓ Complete workflow finished!"
	@echo "======================================================================"
	@echo ""
	@echo "Next steps:"
	@echo "  - Run pipeline manually: make run-pipeline-auto"
	@echo "  - Or wait for Cloud Scheduler to trigger it automatically"
	@echo "  - View pipeline runs: https://console.cloud.google.com/vertex-ai/pipelines"
