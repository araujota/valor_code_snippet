#!/usr/bin/env python3
"""
Script to make predictions using the trained BigQuery ML model.
Automatically reads configuration from Terraform outputs.

Usage:
    # Predict on existing data from table
    python predict.py --limit 10
    
    # Predict on specific data (provide feature values)
    python predict.py --row-data person_id=123,age=35,bmi=25.5
"""

import argparse
import json
import subprocess
import re
from pathlib import Path
from google.cloud import bigquery
import pandas as pd
try:
    from tabulate import tabulate
    HAS_TABULATE = True
except ImportError:
    HAS_TABULATE = False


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
        if "bigquery_dataset_id" in outputs:
            config["dataset_id"] = outputs["bigquery_dataset_id"]["value"]
        if "training_table_id" in outputs:
            table_path = outputs["training_table_id"]["value"]
            if "/" in table_path:
                config["training_table_id"] = table_path.split("/")[-1]
            else:
                config["training_table_id"] = table_path
        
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
            
            dataset_match = re.search(r'bigquery_dataset_id\s*=\s*"([^"]+)"', content)
            if dataset_match:
                config["dataset_id"] = dataset_match.group(1)
            
            table_match = re.search(r'training_table_id\s*=\s*"([^"]+)"', content)
            if table_match:
                config["training_table_id"] = table_match.group(1)
            
            model_name_match = re.search(r'model_name\s*=\s*"([^"]+)"', content)
            if model_name_match:
                config["model_name"] = model_name_match.group(1)
            
            target_column_match = re.search(r'target_column\s*=\s*"([^"]+)"', content)
            if target_column_match:
                config["target_column"] = target_column_match.group(1)
        except Exception:
            pass
    
    return config


def predict_from_table(
    client: bigquery.Client,
    project_id: str,
    dataset_id: str,
    model_name: str,
    table_id: str,
    limit: int = 10,
    exclude_target: bool = True,
):
    """
    Make predictions on data from a BigQuery table.
    
    Args:
        client: BigQuery client
        project_id: GCP project ID
        dataset_id: BigQuery dataset ID
        model_name: Model name
        table_id: Table containing prediction data
        limit: Number of rows to predict
        exclude_target: Whether to exclude target column from input
    """
    # Get table schema to build SELECT query
    table_ref = f"{project_id}.{dataset_id}.{table_id}"
    table = client.get_table(table_ref)
    
    # Get all columns
    all_columns = [field.name for field in table.schema]
    
    # For prediction, we typically want all columns except the target
    # But ML.PREDICT can handle it, so we'll use all columns
    columns_str = ", ".join(all_columns)
    
    query = f"""
    SELECT *
    FROM ML.PREDICT(
      MODEL `{project_id}.{dataset_id}.{model_name}`,
      (SELECT *
       FROM `{project_id}.{dataset_id}.{table_id}`
       LIMIT {limit})
    )
    """
    
    print(f"Making predictions on {limit} rows from {table_ref}...")
    print(f"Query: {query[:200]}...\n")
    
    try:
        results = client.query(query).to_dataframe()
        return results
    except Exception as e:
        print(f"Error making predictions: {str(e)}")
        raise


def predict_from_values(
    client: bigquery.Client,
    project_id: str,
    dataset_id: str,
    model_name: str,
    training_table_id: str,
    row_data: dict,
):
    """
    Make a prediction on custom input values.
    
    Args:
        client: BigQuery client
        project_id: GCP project ID
        dataset_id: BigQuery dataset ID
        model_name: Model name
        training_table_id: Training table to get schema from
        row_data: Dictionary of feature values
    """
    # Get table schema to know column types
    table_ref = f"{project_id}.{dataset_id}.{training_table_id}"
    table = client.get_table(table_ref)
    
    # Build SELECT query with provided values
    # Use SELECT with literal values
    select_clauses = []
    
    for field in table.schema:
        col_name = field.name
        if col_name in row_data:
            value = row_data[col_name]
            # Handle different data types
            if field.field_type in ['STRING']:
                select_clauses.append(f"'{value}' AS {col_name}")
            elif field.field_type in ['INTEGER', 'INT64']:
                select_clauses.append(f"{int(value)} AS {col_name}")
            elif field.field_type in ['FLOAT', 'FLOAT64', 'NUMERIC']:
                select_clauses.append(f"{float(value)} AS {col_name}")
            elif field.field_type in ['BOOLEAN', 'BOOL']:
                select_clauses.append(f"{str(bool(value)).upper()} AS {col_name}")
            else:
                select_clauses.append(f"'{value}' AS {col_name}")
        else:
            # Use NULL for missing columns
            select_clauses.append(f"NULL AS {col_name}")
    
    query = f"""
    SELECT *
    FROM ML.PREDICT(
      MODEL `{project_id}.{dataset_id}.{model_name}`,
      (SELECT {", ".join(select_clauses)})
    )
    """
    
    print(f"Making prediction with custom values...")
    print(f"Features: {', '.join([f'{k}={v}' for k, v in row_data.items()])}\n")
    
    try:
        results = client.query(query).to_dataframe()
        return results
    except Exception as e:
        print(f"Error making prediction: {str(e)}")
        print(f"Query was: {query}")
        raise


def main():
    terraform_config = get_terraform_outputs()
    
    parser = argparse.ArgumentParser(
        description="Make predictions using trained BigQuery ML model",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Predict on existing data from table
  python predict.py --limit 10
  
  # Predict with custom values (comma-separated key=value pairs)
  python predict.py --row-data age=35,bmi=25.5,income=50000
        """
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
        "--model-name",
        default=terraform_config.get("model_name", "ml_model"),
        help="Model name (default: from Terraform or 'ml_model')",
    )
    parser.add_argument(
        "--table-id",
        default=terraform_config.get("training_table_id"),
        help="Table ID for prediction data (default: training_data)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=10,
        help="Number of rows to predict (default: 10)",
    )
    parser.add_argument(
        "--row-data",
        type=str,
        help="Custom feature values as comma-separated key=value pairs (e.g., age=35,bmi=25.5)",
    )
    parser.add_argument(
        "--output-format",
        choices=["table", "json", "csv"],
        default="table",
        help="Output format (default: table)",
    )
    parser.add_argument(
        "--output-file",
        help="Save predictions to file (works with json or csv format)",
    )
    
    args = parser.parse_args()
    
    if not args.project_id or not args.dataset_id:
        parser.error("Missing required arguments. Use --project-id and --dataset-id or set in Terraform.")
    
    if not args.table_id:
        parser.error("Missing table-id. Use --table-id or set in Terraform.")
    
    print("=" * 100)
    print("MODEL PREDICTION".center(100))
    print("=" * 100)
    print(f"  Project ID:     {args.project_id}")
    print(f"  Dataset ID:     {args.dataset_id}")
    print(f"  Model Name:     {args.model_name}")
    print(f"  Table:          {args.table_id}")
    print("=" * 100)
    print()
    
    client = bigquery.Client(project=args.project_id)
    
    # Check if model exists
    model_ref = f"{args.project_id}.{args.dataset_id}.{args.model_name}"
    try:
        model = client.get_model(model_ref)
        print(f"✓ Model verified: {model_ref}")
        print(f"  Model Type: {model.model_type}")
        print(f"  Created: {model.created}")
    except Exception as e:
        print(f"✗ Error: Model not found: {model_ref}")
        print(f"  {str(e)}")
        return
    print()
    
    # Make predictions
    if args.row_data:
        # Parse row data
        row_dict = {}
        for pair in args.row_data.split(','):
            if '=' in pair:
                key, value = pair.split('=', 1)
                row_dict[key.strip()] = value.strip()
        
        if not row_dict:
            parser.error("Invalid --row-data format. Use key=value,key2=value2")
        
        results = predict_from_values(
            client=client,
            project_id=args.project_id,
            dataset_id=args.dataset_id,
            model_name=args.model_name,
            training_table_id=args.table_id,
            row_data=row_dict,
        )
    else:
        results = predict_from_table(
            client=client,
            project_id=args.project_id,
            dataset_id=args.dataset_id,
            model_name=args.model_name,
            table_id=args.table_id,
            limit=args.limit,
        )
    
    # Display results
    print("\n" + "=" * 100)
    print("PREDICTION RESULTS".center(100))
    print("=" * 100)
    
    if args.output_format == "json":
        output = results.to_json(orient="records", indent=2)
        print(output)
        if args.output_file:
            with open(args.output_file, 'w') as f:
                f.write(output)
    elif args.output_format == "csv":
        output = results.to_csv(index=False)
        print(output)
        if args.output_file:
            with open(args.output_file, 'w') as f:
                f.write(output)
    else:
        # Nicely formatted table with grid layout
        if HAS_TABULATE:
            # Identify prediction columns (usually prefixed with 'predicted_' or end with '_predicted')
            prediction_cols = [col for col in results.columns if 'predicted' in col.lower() or col.endswith('_prediction')]
            
            # For display, show key columns: prediction columns first, then a few feature columns
            # If too many columns, show a summary
            display_cols = results.columns.tolist()
            
            # Limit columns for better display if too many
            max_display_cols = 15
            if len(display_cols) > max_display_cols:
                # Prioritize prediction columns and first few feature columns
                priority_cols = prediction_cols + [col for col in display_cols if col not in prediction_cols][:max_display_cols - len(prediction_cols)]
                display_df = results[priority_cols]
                print(f"📊 Showing {len(priority_cols)} of {len(display_cols)} columns (use --output-format csv for all columns)")
            else:
                display_df = results
            
            # Use tabulate for beautiful grid formatting
            print(tabulate(
                display_df,
                headers=[col.replace('_', ' ').title() for col in display_df.columns],
                tablefmt="grid",
                showindex=False,
                floatfmt=".2f",
                maxcolwidths=[25] * len(display_df.columns)
            ))
            
            if len(prediction_cols) > 0:
                print(f"\n✨ Prediction columns: {', '.join(prediction_cols)}")
        else:
            # Fallback to pandas styling
            pd.set_option('display.max_columns', None)
            pd.set_option('display.width', None)
            pd.set_option('display.max_colwidth', 30)
            print(results.to_string(index=False))
            print("\n💡 Tip: Install 'tabulate' for better formatting: pip install tabulate")
        
        if args.output_file:
            results.to_csv(args.output_file, index=False)
            print(f"\n💾 Predictions saved to: {args.output_file}")
    
    print(f"\n{'=' * 100}")
    print(f"✅ Successfully made {len(results)} prediction(s)")
    print("=" * 100)


if __name__ == "__main__":
    main()

