#!/bin/bash
# Setup script for Vertex AI Pipeline

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "Setting up Vertex AI Pipeline..."

# Check if venv exists, create if not
if [ ! -d "venv" ]; then
    echo "Creating Python virtual environment..."
    python3 -m venv venv
    source venv/bin/activate
    pip install --upgrade pip
    pip install -r requirements.txt
    echo "Virtual environment created"
else
    source venv/bin/activate
    echo "Installing/updating dependencies..."
    pip install -q --upgrade pip
    pip install -q -r requirements.txt
fi

echo ""
echo "Compiling pipeline..."
python compile_pipeline.py

if [ -f "drift_detection_pipeline.json" ]; then
    echo ""
    echo "✓ Pipeline compiled successfully: drift_detection_pipeline.json"
    echo ""
    echo "Next steps:"
    echo "1. Get your storage bucket name from Terraform:"
    echo "   cd ../terraform && terraform output storage_bucket_name"
    echo ""
    echo "2. Upload the pipeline to Cloud Storage:"
    echo "   gsutil cp drift_detection_pipeline.json gs://YOUR-BUCKET-NAME/pipelines/"
    echo ""
    echo "3. Update terraform.tfvars with the pipeline path and run terraform apply"
    echo "   Or run the pipeline manually using:"
    echo "   python ../scripts/run_pipeline.py"
else
    echo "✗ Pipeline compilation failed"
    exit 1
fi

