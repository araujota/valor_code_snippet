#!/bin/bash
# Setup script for MLOps project

set -e

echo "Setting up MLOps project..."

# Check prerequisites
command -v terraform >/dev/null 2>&1 || { echo "Terraform is required but not installed. Aborting." >&2; exit 1; }
command -v gcloud >/dev/null 2>&1 || { echo "gcloud is required but not installed. Aborting." >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "Python 3 is required but not installed. Aborting." >&2; exit 1; }

# Get project ID
if [ -z "$GCP_PROJECT_ID" ]; then
    read -p "Enter your GCP Project ID: " GCP_PROJECT_ID
    export GCP_PROJECT_ID
fi

echo "Using GCP Project: $GCP_PROJECT_ID"

# Set up Terraform
echo "Setting up Terraform..."
cd terraform
if [ ! -f terraform.tfvars ]; then
    cp terraform.tfvars.example terraform.tfvars
    echo "Please edit terraform/terraform.tfvars with your configuration"
    echo "Then run: cd terraform && terraform init && terraform plan"
fi

# Install Python dependencies for scripts
echo "Installing Python dependencies for scripts..."
if command -v pip3 &> /dev/null; then
    pip3 install --user -r scripts/requirements.txt 2>/dev/null || {
        echo "Installing scripts dependencies..."
        pip3 install --user google-cloud-bigquery google-cloud-bigquery-storage
    }
    echo "Scripts dependencies installed"
else
    echo "Warning: pip3 not found. Please install Python dependencies manually:"
    echo "  pip3 install --user google-cloud-bigquery google-cloud-bigquery-storage"
fi

# Set up Python environment for pipelines
echo "Setting up Python environment for pipelines..."
cd pipelines
if [ ! -d "venv" ]; then
    if command -v python3 -m venv &> /dev/null; then
        python3 -m venv venv
        source venv/bin/activate
        pip install --upgrade pip
        pip install -r requirements.txt
        echo "Python environment created in pipelines/venv"
    else
        echo "Warning: python3-venv not available. Install with: apt install python3-venv"
        echo "Or install pipeline dependencies manually: pip3 install --user -r pipelines/requirements.txt"
    fi
else
    echo "Python environment already exists"
fi

echo ""
echo "Setup complete!"
echo ""
echo "Next steps:"
echo "1. Edit terraform/terraform.tfvars with your project configuration"
echo "2. Run: cd terraform && terraform init && terraform plan && terraform apply"
echo "3. Load your CSV data using: python scripts/load_data_to_bigquery.py ..."
echo "4. Train initial model using: python scripts/train_initial_model.py ..."
echo "5. Compile pipeline: cd pipelines && source venv/bin/activate && python compile_pipeline.py"

