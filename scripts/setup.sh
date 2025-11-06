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
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT/terraform"
if [ ! -f terraform.tfvars ]; then
    cp terraform.tfvars.example terraform.tfvars
    echo "Please edit terraform/terraform.tfvars with your configuration"
    echo "Then run: cd terraform && terraform init && terraform plan"
fi

# Set up Python environment for scripts
echo "Setting up Python environment for scripts..."
cd "$SCRIPT_DIR"
if [ ! -d "venv" ]; then
    if command -v python3 -m venv &> /dev/null; then
        echo "Creating virtual environment for scripts..."
        python3 -m venv venv
        source venv/bin/activate
        pip install --upgrade pip
        pip install -r requirements.txt
        echo "Python environment created in scripts/venv"
        deactivate
    else
        echo "Warning: python3-venv not available. Install with: apt install python3-venv"
        echo "The run_with_venv.sh script will create the venv automatically when needed."
    fi
else
    echo "Python environment already exists for scripts"
fi

# Set up Python environment for pipelines
echo "Setting up Python environment for pipelines..."
cd "$PROJECT_ROOT/pipelines"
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
echo "2. Run: make setup-infra  (or: cd terraform && terraform init && terraform plan && terraform apply)"
echo "3. Load your CSV data using: make load-data SOURCE_URI=gs://bucket/file.csv"
echo "4. Train initial model using: make train-model TARGET_COLUMN=your_target"
echo "5. Compile pipeline: make compile-pipeline"

