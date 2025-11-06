#!/usr/bin/env python3
"""
Script to load CSV data from Cloud Storage to BigQuery.
Automatically reads configuration from Terraform outputs for single source of truth.

Usage:
    python load_data_to_bigquery.py --source-uri gs://bucket/path/to/data.csv
    
    Or override defaults:
    python load_data_to_bigquery.py \
        --project-id PROJECT_ID \
        --dataset-id DATASET_ID \
        --table-id TABLE_ID \
        --source-uri gs://bucket/path/to/data.csv
"""

import argparse
import json
import subprocess
import re
from pathlib import Path
from google.cloud import bigquery


def get_terraform_outputs(terraform_dir: str = None):
    """
    Get Terraform outputs as a dictionary.
    Tries to read from terraform output command, falls back to parsing tfvars.
    
    Args:
        terraform_dir: Path to terraform directory (default: ../terraform)
        
    Returns:
        Dictionary of terraform outputs/values
    """
    if terraform_dir is None:
        # Default to terraform directory relative to scripts directory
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
        
        # Extract values from terraform output structure
        if "project_id" in outputs:
            config["project_id"] = outputs["project_id"]["value"]
        if "bigquery_dataset_id" in outputs:
            config["dataset_id"] = outputs["bigquery_dataset_id"]["value"]
        if "training_table_id" in outputs:
            # Extract table_id from full table path
            # Format: projects/PROJECT/datasets/DATASET/tables/TABLE
            table_path = outputs["training_table_id"]["value"]
            if "/" in table_path:
                config["table_id"] = table_path.split("/")[-1]
            else:
                config["table_id"] = table_path
        
        return config
    except (subprocess.CalledProcessError, FileNotFoundError, json.JSONDecodeError, KeyError):
        # Fall back to reading terraform.tfvars
        pass
    
    # Fallback: Read from terraform.tfvars
    tfvars_path = terraform_dir / "terraform.tfvars"
    if tfvars_path.exists():
        try:
            with open(tfvars_path, 'r') as f:
                content = f.read()
                
            # Simple regex parsing for basic values
            project_match = re.search(r'project_id\s*=\s*"([^"]+)"', content)
            if project_match:
                config["project_id"] = project_match.group(1)
            
            dataset_match = re.search(r'bigquery_dataset_id\s*=\s*"([^"]+)"', content)
            if dataset_match:
                config["dataset_id"] = dataset_match.group(1)
            
            table_match = re.search(r'training_table_id\s*=\s*"([^"]+)"', content)
            if table_match:
                config["table_id"] = table_match.group(1)
                
        except Exception:
            pass
    
    return config


def load_csv_to_bigquery(
    project_id: str,
    dataset_id: str,
    table_id: str,
    source_uri: str,
    write_disposition: str = "WRITE_TRUNCATE",
    autodetect: bool = True,
):
    """
    Load CSV data from Cloud Storage to BigQuery.
    
    Args:
        project_id: GCP project ID
        dataset_id: BigQuery dataset ID
        table_id: Target table ID
        source_uri: GCS URI of the CSV file (gs://bucket/path/to/file.csv)
        write_disposition: WRITE_TRUNCATE, WRITE_APPEND, or WRITE_EMPTY
        autodetect: Whether to auto-detect schema from CSV
    """
    client = bigquery.Client(project=project_id)
    
    # Construct table reference
    table_ref = client.dataset(dataset_id).table(table_id)
    
    # Configure load job
    job_config = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.CSV,
        skip_leading_rows=1,  # Skip header row
        autodetect=autodetect,
        write_disposition=write_disposition,
        create_disposition=bigquery.CreateDisposition.CREATE_IF_NEEDED,
    )
    
    # Start load job
    load_job = client.load_table_from_uri(
        source_uri,
        table_ref,
        job_config=job_config,
    )
    
    print(f"Loading data from {source_uri} to {project_id}.{dataset_id}.{table_id}")
    print(f"Job ID: {load_job.job_id}")
    
    # Wait for job to complete
    load_job.result()
    
    # Get table info
    table = client.get_table(table_ref)
    print(f"Loaded {table.num_rows} rows to {table.project}.{table.dataset_id}.{table.table_id}")


def main():
    # Get defaults from Terraform
    terraform_config = get_terraform_outputs()
    
    parser = argparse.ArgumentParser(
        description="Load CSV data to BigQuery",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Use Terraform configuration (single source of truth):
  python load_data_to_bigquery.py --source-uri gs://bucket/data.csv
  
  # Override specific values:
  python load_data_to_bigquery.py \\
    --source-uri gs://bucket/data.csv \\
    --table-id custom_table
        """
    )
    
    parser.add_argument(
        "--project-id",
        default=terraform_config.get("project_id"),
        help=f"GCP Project ID (default: from Terraform: {terraform_config.get('project_id', 'N/A')})",
    )
    parser.add_argument(
        "--dataset-id",
        default=terraform_config.get("dataset_id"),
        help=f"BigQuery Dataset ID (default: from Terraform: {terraform_config.get('dataset_id', 'N/A')})",
    )
    parser.add_argument(
        "--table-id",
        default=terraform_config.get("table_id"),
        help=f"Target Table ID (default: from Terraform: {terraform_config.get('table_id', 'N/A')})",
    )
    parser.add_argument(
        "--source-uri",
        required=True,
        help="GCS URI of CSV file (gs://bucket/path/to/file.csv)",
    )
    parser.add_argument(
        "--terraform-dir",
        default=None,
        help="Path to Terraform directory (default: ../terraform)",
    )
    parser.add_argument(
        "--write-disposition",
        default="WRITE_TRUNCATE",
        choices=["WRITE_TRUNCATE", "WRITE_APPEND", "WRITE_EMPTY"],
        help="Write disposition for the load job",
    )
    parser.add_argument(
        "--no-autodetect",
        action="store_true",
        help="Disable schema auto-detection",
    )
    
    args = parser.parse_args()
    
    # Re-read terraform config if custom terraform-dir provided
    if args.terraform_dir:
        terraform_config = get_terraform_outputs(args.terraform_dir)
        # Update defaults if not explicitly provided
        if args.project_id == terraform_config.get("project_id"):
            args.project_id = terraform_config.get("project_id", args.project_id)
        if args.dataset_id == terraform_config.get("dataset_id"):
            args.dataset_id = terraform_config.get("dataset_id", args.dataset_id)
        if args.table_id == terraform_config.get("table_id"):
            args.table_id = terraform_config.get("table_id", args.table_id)
    
    # Validate required arguments
    if not args.project_id:
        parser.error("--project-id is required (or set in Terraform)")
    if not args.dataset_id:
        parser.error("--dataset-id is required (or set in Terraform)")
    if not args.table_id:
        parser.error("--table-id is required (or set in Terraform)")
    
    print(f"Using configuration from Terraform:")
    print(f"  Project ID: {args.project_id}")
    print(f"  Dataset ID: {args.dataset_id}")
    print(f"  Table ID: {args.table_id}")
    print()
    
    load_csv_to_bigquery(
        project_id=args.project_id,
        dataset_id=args.dataset_id,
        table_id=args.table_id,
        source_uri=args.source_uri,
        write_disposition=args.write_disposition,
        autodetect=not args.no_autodetect,
    )


if __name__ == "__main__":
    main()

