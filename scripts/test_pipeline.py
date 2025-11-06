#!/usr/bin/env python3
"""
Quick script to test Vertex AI pipeline with all Terraform defaults.

Usage:
    python test_pipeline.py
    # Or with wrapper:
    ./run_with_venv.sh scripts/test_pipeline.py
"""

import json
import subprocess
import re
from pathlib import Path
from google.cloud import aiplatform
from datetime import datetime


def get_terraform_outputs(terraform_dir: str = None):
    """Get Terraform outputs as a dictionary."""
    if terraform_dir is None:
        script_dir = Path(__file__).parent
        terraform_dir = script_dir.parent / "terraform"
    else:
        terraform_dir = Path(terraform_dir)
    
    config = {}
    
    try:
        result = subprocess.run(
            ["terraform", "output", "-json"],
            cwd=terraform_dir,
            capture_output=True,
            text=True,
            check=True,
            timeout=10
        )
        outputs = json.loads(result.stdout)
        
        if "project_id" in outputs:
            config["project_id"] = outputs["project_id"]["value"]
        if "region" in outputs:
            config["region"] = outputs["region"]["value"]
        if "storage_bucket_name" in outputs:
            config["bucket_name"] = outputs["storage_bucket_name"]["value"]
        if "bigquery_dataset_id" in outputs:
            config["dataset_id"] = outputs["bigquery_dataset_id"]["value"]
        
        return config
    except Exception:
        pass
    
    # Fallback: Read from terraform.tfvars
    tfvars_path = terraform_dir / "terraform.tfvars"
    if tfvars_path.exists():
        try:
            with open(tfvars_path, 'r') as f:
                content = f.read()
            
            project_match = re.search(r'project_id\s*=\s*"([^"]+)"', content)
            if project_match:
                config["project_id"] = project_match.group(1)
            
            region_match = re.search(r'region\s*=\s*"([^"]+)"', content)
            if region_match:
                config["region"] = region_match.group(1)
            
            dataset_match = re.search(r'bigquery_dataset_id\s*=\s*"([^"]+)"', content)
            if dataset_match:
                config["dataset_id"] = dataset_match.group(1)
        except Exception:
            pass
    
    return config


def get_terraform_vars(terraform_dir: str = None):
    """Get additional variables from terraform.tfvars."""
    if terraform_dir is None:
        script_dir = Path(__file__).parent
        terraform_dir = script_dir.parent / "terraform"
    else:
        terraform_dir = Path(terraform_dir)
    
    config = {}
    tfvars_path = terraform_dir / "terraform.tfvars"
    
    if tfvars_path.exists():
        try:
            with open(tfvars_path, 'r') as f:
                content = f.read()
            
            # Extract model configuration
            model_name_match = re.search(r'model_name\s*=\s*"([^"]+)"', content)
            if model_name_match:
                config["model_name"] = model_name_match.group(1)
            
            model_type_match = re.search(r'model_type\s*=\s*"([^"]+)"', content)
            if model_type_match:
                config["model_type"] = model_type_match.group(1)
            
            target_column_match = re.search(r'target_column\s*=\s*"([^"]+)"', content)
            if target_column_match:
                config["target_column"] = target_column_match.group(1)
            
            training_table_match = re.search(r'training_table_id\s*=\s*"([^"]+)"', content)
            if training_table_match:
                config["training_table_id"] = training_table_match.group(1)
            
            recent_data_match = re.search(r'recent_data_table_id\s*=\s*"([^"]+)"', content)
            if recent_data_match:
                config["recent_data_table_id"] = recent_data_match.group(1)
            
            metrics_table_match = re.search(r'model_metrics_table_id\s*=\s*"([^"]+)"', content)
            if metrics_table_match:
                config["model_metrics_table_id"] = metrics_table_match.group(1)
            
            drift_threshold_match = re.search(r'drift_threshold\s*=\s*([0-9.]+)', content)
            if drift_threshold_match:
                config["drift_threshold"] = float(drift_threshold_match.group(1))
            
            perf_threshold_match = re.search(r'performance_threshold\s*=\s*([0-9.]+)', content)
            if perf_threshold_match:
                config["performance_threshold"] = float(perf_threshold_match.group(1))
            
            lookback_match = re.search(r'lookback_days\s*=\s*(\d+)', content)
            if lookback_match:
                config["lookback_days"] = int(lookback_match.group(1))
        except Exception:
            pass
    
    return config


def main():
    print("Getting configuration from Terraform...")
    terraform_config = get_terraform_outputs()
    terraform_vars = get_terraform_vars()
    
    # Merge configurations
    config = {**terraform_config, **terraform_vars}
    
    # Set defaults
    project_id = config.get("project_id")
    region = config.get("region", "us-central1")
    bucket_name = config.get("bucket_name")
    dataset_id = config.get("dataset_id", "ml_dataset")
    
    training_table_id = config.get("training_table_id", "training_data")
    recent_data_table_id = config.get("recent_data_table_id", "recent_data")
    model_metrics_table_id = config.get("model_metrics_table_id", "model_metrics")
    model_name = config.get("model_name", "ml_model")
    model_type = config.get("model_type", "linear_reg")
    target_column = config.get("target_column", "monthly_premium")
    drift_threshold = config.get("drift_threshold", 0.15)
    performance_threshold = config.get("performance_threshold", 0.80)
    lookback_days = config.get("lookback_days", 7)
    
    if not project_id:
        print("Error: Could not determine project_id from Terraform")
        return
    
    if not bucket_name:
        print("Error: Could not determine bucket_name from Terraform")
        return
    
    pipeline_template = f"gs://{bucket_name}/pipelines/drift_detection_pipeline.json"
    pipeline_root = f"gs://{bucket_name}/pipeline-runs"
    
    print(f"\nPipeline Configuration:")
    print(f"  Project ID: {project_id}")
    print(f"  Region: {region}")
    print(f"  Pipeline Template: {pipeline_template}")
    print(f"  Pipeline Root: {pipeline_root}")
    print(f"  Dataset ID: {dataset_id}")
    print(f"  Model Name: {model_name}")
    print(f"  Target Column: {target_column}")
    print()
    
    # Initialize Vertex AI
    aiplatform.init(project=project_id, location=region)
    
    # Create PipelineJob
    pipeline_job = aiplatform.PipelineJob(
        display_name=f"drift-detection-test-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
        template_path=pipeline_template,
        pipeline_root=pipeline_root,
        parameter_values={
            "project_id": project_id,
            "region": region,
            "dataset_id": dataset_id,
            "training_table_id": training_table_id,
            "recent_data_table_id": recent_data_table_id,
            "model_metrics_table_id": model_metrics_table_id,
            "model_name": model_name,
            "model_type": model_type,
            "target_column": target_column,
            "drift_threshold": drift_threshold,
            "performance_threshold": performance_threshold,
            "lookback_days": lookback_days,
        },
        enable_caching=False,
    )
    
    print("Submitting pipeline job...")
    pipeline_job.submit()
    
    print(f"\n✓ Pipeline job submitted successfully!")
    print(f"\nPipeline Job ID: {pipeline_job.resource_name}")
    print(f"\nView in console:")
    print(f"https://console.cloud.google.com/vertex-ai/pipelines/runs/{pipeline_job.resource_name.split('/')[-1]}?project={project_id}")
    print(f"\nMonitor progress:")
    print(f"  State: {pipeline_job.state}")
    print(f"\nTo check status, run:")
    print(f"  python -c \"from google.cloud import aiplatform; aiplatform.init(project='{project_id}', location='{region}'); pl = aiplatform.PipelineJob('{pipeline_job.resource_name}'); print(f'State: {{pl.state}}')\"")


if __name__ == "__main__":
    main()

