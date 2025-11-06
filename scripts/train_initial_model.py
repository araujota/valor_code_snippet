#!/usr/bin/env python3
"""
Script to train an initial BigQuery ML model.
Automatically reads configuration from Terraform outputs for single source of truth.

Usage:
    python train_initial_model.py --target-column TARGET_COLUMN
    
    Or override defaults:
    python train_initial_model.py \
        --project-id PROJECT_ID \
        --dataset-id DATASET_ID \
        --model-name MODEL_NAME \
        --training-table-id TRAINING_TABLE_ID \
        --target-column TARGET_COLUMN \
        --model-type linear_reg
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
                config["training_table_id"] = table_path.split("/")[-1]
            else:
                config["training_table_id"] = table_path
        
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
                config["training_table_id"] = table_match.group(1)
            
            # Try to get model_name and model_type from tfvars if they exist
            model_name_match = re.search(r'model_name\s*=\s*"([^"]+)"', content)
            if model_name_match:
                config["model_name"] = model_name_match.group(1)
            
            model_type_match = re.search(r'model_type\s*=\s*"([^"]+)"', content)
            if model_type_match:
                config["model_type"] = model_type_match.group(1)
                
            target_column_match = re.search(r'target_column\s*=\s*"([^"]+)"', content)
            if target_column_match:
                config["target_column"] = target_column_match.group(1)
                
        except Exception:
            pass
    
    return config


def train_bigquery_ml_model(
    project_id: str,
    dataset_id: str,
    model_name: str,
    training_table_id: str,
    target_column: str,
    model_type: str = "linear_reg",
    feature_columns: list = None,
):
    """
    Train a BigQuery ML model.
    
    Args:
        project_id: GCP project ID
        dataset_id: BigQuery dataset ID
        model_name: Name for the model
        training_table_id: Table containing training data
        target_column: Name of the target/label column
        model_type: Type of model (linear_reg, logistic_reg, boosted_tree_classifier, etc.)
        feature_columns: List of feature column names (if None, uses all columns except target)
    """
    client = bigquery.Client(project=project_id)
    
    # Get table schema
    table_ref = f"{project_id}.{dataset_id}.{training_table_id}"
    try:
        table = client.get_table(table_ref)
    except Exception as e:
        raise ValueError(f"Could not access table {table_ref}: {str(e)}")
    
    # Get all available column names
    available_columns = [field.name for field in table.schema]
    
    # Validate target column exists
    if target_column not in available_columns:
        print(f"\nError: Target column '{target_column}' not found in table.")
        print(f"\nAvailable columns in {table_ref}:")
        for col in available_columns:
            print(f"  - {col}")
        raise ValueError(
            f"Target column '{target_column}' not found. "
            f"Available columns: {', '.join(available_columns)}"
        )
    
    # Get feature columns if not specified
    if feature_columns is None:
        feature_columns = [
            field.name for field in table.schema if field.name != target_column
        ]
    else:
        # Validate that all specified feature columns exist
        missing_columns = [col for col in feature_columns if col not in available_columns]
        if missing_columns:
            raise ValueError(
                f"Feature columns not found in table: {', '.join(missing_columns)}\n"
                f"Available columns: {', '.join(available_columns)}"
            )
    
    feature_columns_str = ", ".join(feature_columns)
    
    # Build CREATE MODEL query
    create_model_query = f"""
    CREATE OR REPLACE MODEL `{project_id}.{dataset_id}.{model_name}`
    OPTIONS(
      model_type='{model_type}',
      input_label_cols=['{target_column}']
    ) AS
    SELECT
      {feature_columns_str},
      {target_column}
    FROM `{project_id}.{dataset_id}.{training_table_id}`
    """
    
    print(f"Training {model_type} model: {project_id}.{dataset_id}.{model_name}")
    print(f"Using features: {', '.join(feature_columns)}")
    print(f"Target column: {target_column}")
    
    # Execute query
    job = client.query(create_model_query)
    job.result()  # Wait for completion
    
    print(f"Model training completed successfully!")
    
    # Evaluate model
    eval_query = f"""
    SELECT *
    FROM ML.EVALUATE(MODEL `{project_id}.{dataset_id}.{model_name}`)
    """
    
    try:
        eval_results = client.query(eval_query).to_dataframe()
        print("\nModel Evaluation Results:")
        print(eval_results.to_string())
    except ValueError as e:
        # pandas not installed, use simple iteration instead
        if "pandas" in str(e).lower():
            print("\nModel Evaluation Results:")
            print("(Install pandas for formatted output: pip install pandas)")
            eval_job = client.query(eval_query)
            for row in eval_job:
                print(f"  {dict(row)}")
        else:
            raise


def main():
    # Get defaults from Terraform
    terraform_config = get_terraform_outputs()
    
    parser = argparse.ArgumentParser(
        description="Train BigQuery ML model",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Use Terraform configuration (single source of truth):
  python train_initial_model.py --target-column price
  
  # Override specific values:
  python train_initial_model.py \\
    --target-column price \\
    --model-name custom_model \\
    --model-type logistic_reg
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
        "--model-name",
        default=terraform_config.get("model_name", "ml_model"),
        help=f"Model name (default: from Terraform or 'ml_model')",
    )
    parser.add_argument(
        "--training-table-id",
        default=terraform_config.get("training_table_id"),
        help=f"Training data table ID (default: from Terraform: {terraform_config.get('training_table_id', 'N/A')})",
    )
    parser.add_argument(
        "--target-column",
        default=terraform_config.get("target_column"),
        help=f"Target/label column name (default: from Terraform if set)",
    )
    parser.add_argument(
        "--model-type",
        default=terraform_config.get("model_type", "linear_reg"),
        choices=[
            "linear_reg",
            "logistic_reg",
            "boosted_tree_classifier",
            "boosted_tree_regressor",
            "dnn_classifier",
            "dnn_regressor",
            "random_forest_classifier",
            "random_forest_regressor",
        ],
        help="Model type (default: from Terraform or 'linear_reg')",
    )
    parser.add_argument(
        "--terraform-dir",
        default=None,
        help="Path to Terraform directory (default: ../terraform)",
    )
    parser.add_argument(
        "--feature-columns",
        nargs="+",
        help="Feature column names (if not provided, uses all columns except target)",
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
        if args.training_table_id == terraform_config.get("training_table_id"):
            args.training_table_id = terraform_config.get("training_table_id", args.training_table_id)
        if args.model_name == terraform_config.get("model_name", "ml_model"):
            args.model_name = terraform_config.get("model_name", "ml_model")
        if args.model_type == terraform_config.get("model_type", "linear_reg"):
            args.model_type = terraform_config.get("model_type", "linear_reg")
        if not args.target_column:
            args.target_column = terraform_config.get("target_column")
    
    # Validate required arguments
    if not args.project_id:
        parser.error("--project-id is required (or set in Terraform)")
    if not args.dataset_id:
        parser.error("--dataset-id is required (or set in Terraform)")
    if not args.training_table_id:
        parser.error("--training-table-id is required (or set in Terraform)")
    if not args.target_column:
        parser.error("--target-column is required (or set in Terraform tfvars)")
    
    print(f"Using configuration from Terraform:")
    print(f"  Project ID: {args.project_id}")
    print(f"  Dataset ID: {args.dataset_id}")
    print(f"  Training Table ID: {args.training_table_id}")
    print(f"  Model Name: {args.model_name}")
    print(f"  Model Type: {args.model_type}")
    print(f"  Target Column: {args.target_column}")
    print()
    
    train_bigquery_ml_model(
        project_id=args.project_id,
        dataset_id=args.dataset_id,
        model_name=args.model_name,
        training_table_id=args.training_table_id,
        target_column=args.target_column,
        model_type=args.model_type,
        feature_columns=args.feature_columns,
    )


if __name__ == "__main__":
    main()

