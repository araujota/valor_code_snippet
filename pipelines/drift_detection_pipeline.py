"""
Vertex AI Pipeline for Drift Detection and Model Retraining

This pipeline:
1. Analyzes recent BigQuery entries
2. Detects data drift using statistical methods
3. Evaluates current model performance
4. Retrains the model if drift exceeds thresholds
5. Logs metrics and results to BigQuery
"""

from typing import NamedTuple
from kfp import dsl
from kfp.v2 import compiler
from kfp.v2.dsl import (
    component,
    Input,
    Output,
    Dataset,
    Model,
    Metrics,
    Artifact,
    pipeline,
    Condition,
)
from google.cloud import bigquery
from google.cloud import aiplatform
import json
import os


@component(
    base_image="python:3.10-slim",
    packages_to_install=[
        "google-cloud-bigquery==3.15.0",
        "google-cloud-aiplatform==1.42.0",
        "pandas==2.1.4",
        "numpy==1.26.2",
        "scipy==1.11.4",
        "scikit-learn==1.3.2",
    ],
)
def extract_recent_data(
    project_id: str,
    dataset_id: str,
    recent_data_table_id: str,
    training_table_id: str,
    lookback_days: int,
    output_data: Output[Dataset],
) -> NamedTuple("Outputs", [("record_count", int), ("columns", str)]):
    """
    Extract recent data from BigQuery for drift analysis.
    
    Args:
        project_id: GCP project ID
        dataset_id: BigQuery dataset ID
        recent_data_table_id: Table containing recent data
        training_table_id: Table containing training data (for schema reference)
        lookback_days: Number of days to look back
        output_data: Output dataset artifact
        
    Returns:
        Tuple of record count and column names
    """
    from google.cloud import bigquery
    import pandas as pd
    import json
    import os
    from collections import namedtuple
    
    client = bigquery.Client(project=project_id)
    
    # Get schema from training table
    training_table_ref = f"{project_id}.{dataset_id}.{training_table_id}"
    training_table = client.get_table(training_table_ref)
    columns = [field.name for field in training_table.schema]
    columns_str = ",".join(columns)
    
    # Query recent data
    query = f"""
    SELECT *
    FROM `{project_id}.{dataset_id}.{recent_data_table_id}`
    WHERE DATE(_PARTITIONTIME) >= DATE_SUB(CURRENT_DATE(), INTERVAL {lookback_days} DAY)
       OR DATE(created_at) >= DATE_SUB(CURRENT_DATE(), INTERVAL {lookback_days} DAY)
       OR DATE(timestamp) >= DATE_SUB(CURRENT_DATE(), INTERVAL {lookback_days} DAY)
    LIMIT 10000
    """
    
    df = client.query(query).to_dataframe()
    record_count = len(df)
    
    # Save to output dataset
    output_path = os.path.join(output_data.path, "recent_data.csv")
    os.makedirs(output_data.path, exist_ok=True)
    df.to_csv(output_path, index=False)
    
    Outputs = namedtuple("Outputs", ["record_count", "columns"])
    return Outputs(record_count=record_count, columns=columns_str)


@component(
    base_image="python:3.10-slim",
    packages_to_install=[
        "google-cloud-bigquery==3.15.0",
        "pandas==2.1.4",
        "numpy==1.26.2",
        "scipy==1.11.4",
    ],
)
def detect_drift(
    project_id: str,
    dataset_id: str,
    training_table_id: str,
    recent_data: Input[Dataset],
    drift_threshold: float,
    output_metrics: Output[Metrics],
) -> NamedTuple(
    "Outputs",
    [
        ("drift_detected", bool),
        ("drift_score", float),
        ("feature_drifts", str),
    ],
):
    """
    Detect data drift between training data and recent data.
    
    Uses statistical tests (KS test, PSI) to detect drift in feature distributions.
    
    Args:
        project_id: GCP project ID
        dataset_id: BigQuery dataset ID
        training_table_id: Reference training data table
        recent_data: Recent data input artifact
        drift_threshold: Threshold for drift detection
        output_metrics: Output metrics artifact
        
    Returns:
        Tuple of drift detection results
    """
    from google.cloud import bigquery
    import pandas as pd
    import numpy as np
    import os
    from scipy import stats
    from collections import namedtuple
    import json
    
    client = bigquery.Client(project=project_id)
    
    # Load recent data
    recent_df = pd.read_csv(os.path.join(recent_data.path, "recent_data.csv"))
    
    # Load training data (sample)
    query = f"""
    SELECT *
    FROM `{project_id}.{dataset_id}.{training_table_id}`
    TABLESAMPLE SYSTEM (10 PERCENT)
    LIMIT 10000
    """
    training_df = client.query(query).to_dataframe()
    
    # Identify numeric columns for drift detection
    numeric_cols = recent_df.select_dtypes(include=[np.number]).columns.tolist()
    # Remove ID columns and timestamp columns
    numeric_cols = [
        col
        for col in numeric_cols
        if col not in ["id", "timestamp", "created_at", "_PARTITIONTIME"]
    ]
    
    drift_scores = {}
    max_drift_score = 0.0
    
    for col in numeric_cols:
        if col not in training_df.columns:
            continue
            
        # Remove NaN values
        recent_values = recent_df[col].dropna()
        training_values = training_df[col].dropna()
        
        if len(recent_values) < 10 or len(training_values) < 10:
            continue
        
        # Kolmogorov-Smirnov test for distribution drift
        ks_statistic, ks_pvalue = stats.ks_2samp(training_values, recent_values)
        
        # Population Stability Index (PSI)
        # Bin the data
        combined = np.concatenate([training_values, recent_values])
        bins = np.histogram(combined, bins=10)[1]
        
        training_hist, _ = np.histogram(training_values, bins=bins)
        recent_hist, _ = np.histogram(recent_values, bins=bins)
        
        # Normalize to probabilities
        training_prob = training_hist / (training_hist.sum() + 1e-10)
        recent_prob = recent_hist / (recent_hist.sum() + 1e-10)
        
        # Calculate PSI
        psi = np.sum((recent_prob - training_prob) * np.log((recent_prob + 1e-10) / (training_prob + 1e-10)))
        
        # Combine metrics (KS p-value and PSI)
        drift_score = max(ks_statistic, psi / 10.0)  # Normalize PSI
        drift_scores[col] = {
            "ks_statistic": float(ks_statistic),
            "ks_pvalue": float(ks_pvalue),
            "psi": float(psi),
            "drift_score": float(drift_score),
        }
        
        max_drift_score = max(max_drift_score, drift_score)
    
    drift_detected = max_drift_score > drift_threshold
    
    # Log metrics
    output_metrics.log_metric("max_drift_score", max_drift_score)
    output_metrics.log_metric("drift_detected", 1.0 if drift_detected else 0.0)
    output_metrics.log_metric("features_analyzed", len(drift_scores))
    
    for col, metrics in drift_scores.items():
        output_metrics.log_metric(f"drift_score_{col}", metrics["drift_score"])
    
    Outputs = namedtuple("Outputs", ["drift_detected", "drift_score", "feature_drifts"])
    return Outputs(
        drift_detected=drift_detected,
        drift_score=max_drift_score,
        feature_drifts=json.dumps(drift_scores),
    )


@component(
    base_image="python:3.10-slim",
    packages_to_install=[
        "google-cloud-bigquery==3.15.0",
        "google-cloud-bigquery-storage==2.23.0",
    ],
)
def evaluate_model(
    project_id: str,
    dataset_id: str,
    model_name: str,
    recent_data: Input[Dataset],
    performance_threshold: float,
    output_metrics: Output[Metrics],
) -> NamedTuple(
    "Outputs",
    [
        ("performance_metric", float),
        ("below_threshold", bool),
        ("evaluation_results", str),
    ],
):
    """
    Evaluate current model performance on recent data.
    
    Args:
        project_id: GCP project ID
        dataset_id: BigQuery dataset ID
        model_name: Name of the BigQuery ML model
        recent_data: Recent data for evaluation
        performance_threshold: Minimum acceptable performance
        output_metrics: Output metrics artifact
        
    Returns:
        Tuple of evaluation results
    """
    from google.cloud import bigquery
    import pandas as pd
    import json
    from collections import namedtuple
    
    client = bigquery.Client(project=project_id)
    
    # Load recent data
    recent_df = pd.read_csv(os.path.join(recent_data.path, "recent_data.csv"))
    
    # Get model evaluation using ML.EVALUATE
    model_ref = f"{project_id}.{dataset_id}.{model_name}"
    
    # For demonstration, we'll use a simplified evaluation
    # In production, you'd use ML.EVALUATE with proper feature columns
    query = f"""
    SELECT *
    FROM ML.EVALUATE(MODEL `{model_ref}`)
    LIMIT 1
    """
    
    try:
        eval_results = client.query(query).to_dataframe()
        
        # Extract primary metric (adjust based on model type)
        if "accuracy" in eval_results.columns:
            performance_metric = float(eval_results["accuracy"].iloc[0])
            metric_name = "accuracy"
        elif "r2_score" in eval_results.columns:
            performance_metric = float(eval_results["r2_score"].iloc[0])
            metric_name = "r2_score"
        elif "mean_absolute_error" in eval_results.columns:
            # For regression, invert MAE to a score (lower is better)
            mae = float(eval_results["mean_absolute_error"].iloc[0])
            performance_metric = 1.0 / (1.0 + mae)  # Normalize to 0-1
            metric_name = "inverse_mae"
        else:
            # Default to first numeric column
            performance_metric = float(eval_results.select_dtypes(include=["float64", "int64"]).iloc[0, 0])
            metric_name = "default_metric"
        
        below_threshold = performance_metric < performance_threshold
        evaluation_results = eval_results.to_dict(orient="records")[0]
        
    except Exception as e:
        # If evaluation fails, assume poor performance
        print(f"Evaluation error: {str(e)}")
        performance_metric = 0.0
        below_threshold = True
        evaluation_results = {"error": str(e)}
        metric_name = "error"
    
    # Log metrics
    output_metrics.log_metric("performance_metric", performance_metric)
    output_metrics.log_metric("performance_threshold", performance_threshold)
    output_metrics.log_metric("below_threshold", 1.0 if below_threshold else 0.0)
    
    Outputs = namedtuple("Outputs", ["performance_metric", "below_threshold", "evaluation_results"])
    return Outputs(
        performance_metric=performance_metric,
        below_threshold=below_threshold,
        evaluation_results=json.dumps(evaluation_results),
    )


@component(
    base_image="python:3.10-slim",
    packages_to_install=[
        "google-cloud-bigquery==3.15.0",
    ],
)
def retrain_model(
    project_id: str,
    dataset_id: str,
    training_table_id: str,
    model_name: str,
    model_type: str,
    target_column: str,
    output_model: Output[Model],
) -> NamedTuple("Outputs", [("new_model_name", str), ("training_complete", bool)]):
    """
    Retrain BigQuery ML model with latest data.
    
    Args:
        project_id: GCP project ID
        dataset_id: BigQuery dataset ID
        training_table_id: Table containing training data
        model_name: Name for the new model (will append timestamp)
        model_type: Type of model (linear_reg, logistic_reg, boosted_tree, etc.)
        target_column: Name of the target/label column
        output_model: Output model artifact
        
    Returns:
        Tuple of new model name and training status
    """
    from google.cloud import bigquery
    from datetime import datetime
    import os
    import json
    from collections import namedtuple
    
    client = bigquery.Client(project=project_id)
    
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    new_model_name = f"{model_name}_retrained_{timestamp}"
    
    # Get table schema to identify feature columns
    table_ref = f"{project_id}.{dataset_id}.{training_table_id}"
    table = client.get_table(table_ref)
    feature_columns = [field.name for field in table.schema if field.name != target_column]
    feature_columns_str = ", ".join(feature_columns)
    
    # Create model training query
    # Note: This is a simplified example. Adjust based on your model type and requirements
    create_model_query = f"""
    CREATE OR REPLACE MODEL `{project_id}.{dataset_id}.{new_model_name}`
    OPTIONS(
      model_type='{model_type}',
      input_label_cols=['{target_column}']
    ) AS
    SELECT
      {feature_columns_str},
      {target_column}
    FROM `{project_id}.{dataset_id}.{training_table_id}`
    """
    
    try:
        job = client.query(create_model_query)
        job.result()  # Wait for job completion
        
        # Save model metadata
        model_metadata = {
            "model_name": new_model_name,
            "model_path": f"{project_id}.{dataset_id}.{new_model_name}",
            "trained_at": datetime.now().isoformat(),
            "model_type": model_type,
            "target_column": target_column,
        }
        
        os.makedirs(output_model.path, exist_ok=True)
        with open(os.path.join(output_model.path, "model_metadata.json"), "w") as f:
            json.dump(model_metadata, f, indent=2)
        
        training_complete = True
        
    except Exception as e:
        print(f"Training error: {str(e)}")
        new_model_name = model_name  # Keep original model name
        training_complete = False
    
    Outputs = namedtuple("Outputs", ["new_model_name", "training_complete"])
    return Outputs(new_model_name=new_model_name, training_complete=training_complete)


@component(
    base_image="python:3.10-slim",
    packages_to_install=[
        "google-cloud-bigquery==3.15.0",
    ],
)
def log_metrics(
    project_id: str,
    dataset_id: str,
    metrics_table_id: str,
    model_name: str,
    drift_detected: bool,
    drift_score: float,
    performance_metric: float,
    retraining_triggered: bool,
    drift_threshold: float,
) -> str:
    """
    Log drift detection and model evaluation metrics to BigQuery.
    
    Args:
        project_id: GCP project ID
        dataset_id: BigQuery dataset ID
        metrics_table_id: Table for storing metrics
        model_name: Name of the model
        drift_detected: Whether drift was detected
        drift_score: Calculated drift score
        performance_metric: Model performance metric
        retraining_triggered: Whether retraining was triggered
        drift_threshold: Threshold used for drift detection
        
    Returns:
        Status message
    """
    from google.cloud import bigquery
    from datetime import datetime
    import os
    
    client = bigquery.Client(project=project_id)
    
    # Use parameterized queries to prevent SQL injection
    # Escape identifiers (project_id, dataset_id, table_id) by backticking
    # Note: BigQuery doesn't support parameterized table names, so we validate them
    # Model names and other user inputs are parameterized
    from google.cloud.bigquery import ScalarQueryParameter
    
    # Validate identifiers contain only safe characters (alphanumeric, underscore, dash)
    # This prevents SQL injection through table/dataset names
    import re
    safe_pattern = re.compile(r'^[a-zA-Z0-9_-]+$')
    if not all(safe_pattern.match(id) for id in [project_id, dataset_id, metrics_table_id]):
        return "Error: Invalid identifier in table name"
    
    # Use parameterized query for values to prevent SQL injection
    query = f"""
    INSERT INTO `{project_id}.{dataset_id}.{metrics_table_id}`
    (timestamp, model_name, metric_name, metric_value, drift_detected, drift_threshold, retraining_triggered)
    VALUES
    (CURRENT_TIMESTAMP(), @model_name, 'drift_score', @drift_score, @drift_detected, @drift_threshold, @retraining_triggered_1),
    (CURRENT_TIMESTAMP(), @model_name, 'performance_metric', @performance_metric, NULL, NULL, @retraining_triggered_2)
    """
    
    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            ScalarQueryParameter("model_name", "STRING", model_name),
            ScalarQueryParameter("drift_score", "FLOAT64", drift_score),
            ScalarQueryParameter("drift_detected", "BOOL", drift_detected),
            ScalarQueryParameter("drift_threshold", "FLOAT64", drift_threshold),
            ScalarQueryParameter("retraining_triggered_1", "BOOL", retraining_triggered),
            ScalarQueryParameter("performance_metric", "FLOAT64", performance_metric),
            ScalarQueryParameter("retraining_triggered_2", "BOOL", retraining_triggered),
        ]
    )
    
    try:
        client.query(query, job_config=job_config).result()
        return "Metrics logged successfully"
    except Exception as e:
        return f"Error logging metrics: {str(e)}"


@dsl.pipeline(
    name="drift-detection-pipeline",
    description="Pipeline for detecting data drift and retraining BigQuery ML models",
)
def drift_detection_pipeline(
    project_id: str,
    region: str,
    dataset_id: str,
    training_table_id: str,
    recent_data_table_id: str,
    model_metrics_table_id: str,
    model_name: str = "ml_model",
    model_type: str = "linear_reg",
    target_column: str = "target",
    drift_threshold: float = 0.15,
    performance_threshold: float = 0.80,
    lookback_days: int = 7,
):
    """
    Main pipeline definition for drift detection and model retraining.
    
    Pipeline steps:
    1. Extract recent data from BigQuery
    2. Detect drift between training and recent data
    3. Evaluate current model performance
    4. Conditionally retrain model if drift detected or performance below threshold
    5. Log metrics to BigQuery
    """
    
    # Step 1: Extract recent data
    extract_task = extract_recent_data(
        project_id=project_id,
        dataset_id=dataset_id,
        recent_data_table_id=recent_data_table_id,
        training_table_id=training_table_id,
        lookback_days=lookback_days,
    )
    
    # Step 2: Detect drift
    drift_task = detect_drift(
        project_id=project_id,
        dataset_id=dataset_id,
        training_table_id=training_table_id,
        recent_data=extract_task.outputs["output_data"],
        drift_threshold=drift_threshold,
    )
    
    # Step 3: Evaluate model performance
    evaluate_task = evaluate_model(
        project_id=project_id,
        dataset_id=dataset_id,
        model_name=model_name,
        recent_data=extract_task.outputs["output_data"],
        performance_threshold=performance_threshold,
    )
    
    # Step 4: Conditional retraining (if drift detected OR performance below threshold)
    # Check if drift detected
    drift_condition = Condition(
        drift_task.outputs["drift_detected"] == True,
        name="check-drift",
    )
    
    with drift_condition:
        retrain_task_drift = retrain_model(
            project_id=project_id,
            dataset_id=dataset_id,
            training_table_id=training_table_id,
            model_name=model_name,
            model_type=model_type,
            target_column=target_column,
        )
        
        # Log metrics after retraining due to drift
        log_metrics_drift = log_metrics(
            project_id=project_id,
            dataset_id=dataset_id,
            metrics_table_id=model_metrics_table_id,
            model_name=model_name,
            drift_detected=True,
            drift_score=drift_task.outputs["drift_score"],
            performance_metric=evaluate_task.outputs["performance_metric"],
            retraining_triggered=True,
            drift_threshold=drift_threshold,
        )
        log_metrics_drift.after(retrain_task_drift)
    
    # Check if performance below threshold
    perf_condition = Condition(
        evaluate_task.outputs["below_threshold"] == True,
        name="check-performance",
    )
    
    with perf_condition:
        retrain_task_perf = retrain_model(
            project_id=project_id,
            dataset_id=dataset_id,
            training_table_id=training_table_id,
            model_name=model_name,
            model_type=model_type,
            target_column=target_column,
        )
        
        # Log metrics after retraining due to performance
        log_metrics_perf = log_metrics(
            project_id=project_id,
            dataset_id=dataset_id,
            metrics_table_id=model_metrics_table_id,
            model_name=model_name,
            drift_detected=False,
            drift_score=drift_task.outputs["drift_score"],
            performance_metric=evaluate_task.outputs["performance_metric"],
            retraining_triggered=True,
            drift_threshold=drift_threshold,
        )
        log_metrics_perf.after(retrain_task_perf)
    
    # Step 5: Always log metrics (even if no retraining)
    log_metrics_task = log_metrics(
        project_id=project_id,
        dataset_id=dataset_id,
        metrics_table_id=model_metrics_table_id,
        model_name=model_name,
        drift_detected=drift_task.outputs["drift_detected"],
        drift_score=drift_task.outputs["drift_score"],
        performance_metric=evaluate_task.outputs["performance_metric"],
        retraining_triggered=False,
        drift_threshold=drift_threshold,
    )
    log_metrics_task.after(drift_task, evaluate_task)


if __name__ == "__main__":
    # Compile the pipeline
    compiler.Compiler().compile(
        pipeline_func=drift_detection_pipeline,
        package_path="drift_detection_pipeline.json",
    )
    print("Pipeline compiled successfully to drift_detection_pipeline.json")

