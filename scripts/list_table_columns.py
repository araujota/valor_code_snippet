#!/usr/bin/env python3
"""
Script to list columns in a BigQuery table.
Automatically reads configuration from Terraform outputs.

Usage:
    python list_table_columns.py [--table-id TABLE_ID]
"""

import argparse
import json
import subprocess
import re
from pathlib import Path
from google.cloud import bigquery


def get_terraform_outputs(terraform_dir: str = None):
    """Get Terraform outputs as a dictionary."""
    if terraform_dir is None:
        script_dir = Path(__file__).parent
        terraform_dir = script_dir.parent / "terraform"
    else:
        terraform_dir = Path(terraform_dir)
    
    config = {}
    
    # Try to get terraform outputs (JSON format)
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
        if "bigquery_dataset_id" in outputs:
            config["dataset_id"] = outputs["bigquery_dataset_id"]["value"]
        if "training_table_id" in outputs:
            table_path = outputs["training_table_id"]["value"]
            if "/" in table_path:
                config["training_table_id"] = table_path.split("/")[-1]
            else:
                config["training_table_id"] = table_path
        
        return config
    except (subprocess.CalledProcessError, FileNotFoundError, json.JSONDecodeError, KeyError):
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
            
            dataset_match = re.search(r'bigquery_dataset_id\s*=\s*"([^"]+)"', content)
            if dataset_match:
                config["dataset_id"] = dataset_match.group(1)
            
            table_match = re.search(r'training_table_id\s*=\s*"([^"]+)"', content)
            if table_match:
                config["training_table_id"] = table_match.group(1)
        except Exception:
            pass
    
    return config


def list_table_columns(project_id: str, dataset_id: str, table_id: str):
    """List all columns in a BigQuery table."""
    client = bigquery.Client(project=project_id)
    
    table_ref = f"{project_id}.{dataset_id}.{table_id}"
    try:
        table = client.get_table(table_ref)
    except Exception as e:
        print(f"Error accessing table {table_ref}: {str(e)}")
        return
    
    print(f"\nColumns in {table_ref}:")
    print(f"{'=' * 60}")
    print(f"{'Column Name':<40} {'Type':<20}")
    print(f"{'-' * 60}")
    
    for field in table.schema:
        print(f"{field.name:<40} {field.field_type:<20}")
    
    print(f"\nTotal columns: {len(table.schema)}")


def main():
    terraform_config = get_terraform_outputs()
    
    parser = argparse.ArgumentParser(
        description="List columns in a BigQuery table",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    
    parser.add_argument(
        "--project-id",
        default=terraform_config.get("project_id"),
        help="GCP Project ID (default: from Terraform)",
    )
    parser.add_argument(
        "--dataset-id",
        default=terraform_config.get("dataset_id"),
        help="BigQuery Dataset ID (default: from Terraform)",
    )
    parser.add_argument(
        "--table-id",
        default=terraform_config.get("training_table_id"),
        help="Table ID (default: training_data from Terraform)",
    )
    
    args = parser.parse_args()
    
    if not args.project_id or not args.dataset_id or not args.table_id:
        parser.error("Missing required arguments. Use --help for details.")
    
    list_table_columns(args.project_id, args.dataset_id, args.table_id)


if __name__ == "__main__":
    main()

