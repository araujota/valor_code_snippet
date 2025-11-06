#!/usr/bin/env python3
"""
Script to submit a Vertex AI Pipeline job.

Usage:
    python run_pipeline.py \
        --project-id PROJECT_ID \
        --region REGION \
        --pipeline-template gs://bucket/pipelines/drift_detection_pipeline.json \
        --pipeline-root gs://bucket/pipeline-runs
"""

import argparse
from google.cloud import aiplatform
from datetime import datetime


def run_vertex_ai_pipeline(
    project_id: str,
    region: str,
    pipeline_template_path: str,
    pipeline_root: str,
    service_account: str = None,
    parameters: dict = None,
    enable_caching: bool = False,
):
    """
    Submit a Vertex AI Pipeline job.
    
    Args:
        project_id: GCP project ID
        region: GCP region
        pipeline_template_path: GCS path to compiled pipeline JSON
        pipeline_root: GCS path for pipeline run artifacts
        service_account: Service account email (optional)
        parameters: Pipeline parameter values (optional)
        enable_caching: Whether to enable pipeline step caching
    """
    aiplatform.init(project=project_id, location=region)
    
    # Create PipelineJob
    pipeline_job = aiplatform.PipelineJob(
        display_name=f"drift-detection-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
        template_path=pipeline_template_path,
        pipeline_root=pipeline_root,
        parameter_values=parameters or {},
        enable_caching=enable_caching,
    )
    
    print(f"Submitting pipeline job: {pipeline_job.display_name}")
    print(f"Pipeline template: {pipeline_template_path}")
    print(f"Pipeline root: {pipeline_root}")
    
    # Submit pipeline
    pipeline_job.submit(service_account=service_account)
    
    print(f"Pipeline job submitted: {pipeline_job.resource_name}")
    print(f"View pipeline in console: https://console.cloud.google.com/vertex-ai/pipelines/runs/{pipeline_job.resource_name.split('/')[-1]}?project={project_id}")
    
    return pipeline_job


def main():
    parser = argparse.ArgumentParser(description="Run Vertex AI Pipeline")
    parser.add_argument("--project-id", required=True, help="GCP Project ID")
    parser.add_argument("--region", required=True, help="GCP Region")
    parser.add_argument(
        "--pipeline-template",
        required=True,
        help="GCS path to pipeline template JSON",
    )
    parser.add_argument(
        "--pipeline-root",
        required=True,
        help="GCS path for pipeline run artifacts",
    )
    parser.add_argument(
        "--service-account",
        help="Service account email for pipeline execution",
    )
    parser.add_argument(
        "--enable-caching",
        action="store_true",
        help="Enable pipeline step caching",
    )
    parser.add_argument(
        "--dataset-id",
        help="BigQuery dataset ID",
    )
    parser.add_argument(
        "--training-table-id",
        help="Training data table ID",
    )
    parser.add_argument(
        "--recent-data-table-id",
        help="Recent data table ID",
    )
    parser.add_argument(
        "--model-metrics-table-id",
        help="Model metrics table ID",
    )
    parser.add_argument(
        "--model-name",
        default="ml_model",
        help="BigQuery ML model name",
    )
    parser.add_argument(
        "--model-type",
        default="linear_reg",
        help="Model type",
    )
    parser.add_argument(
        "--target-column",
        default="target",
        help="Target column name",
    )
    parser.add_argument(
        "--drift-threshold",
        type=float,
        default=0.15,
        help="Drift detection threshold",
    )
    parser.add_argument(
        "--performance-threshold",
        type=float,
        default=0.80,
        help="Performance threshold",
    )
    parser.add_argument(
        "--lookback-days",
        type=int,
        default=7,
        help="Number of days to look back",
    )
    
    args = parser.parse_args()
    
    # Build parameters dict
    parameters = {}
    if args.dataset_id:
        parameters.update(
            {
                "project_id": args.project_id,
                "region": args.region,
                "dataset_id": args.dataset_id,
                "training_table_id": args.training_table_id or "training_data",
                "recent_data_table_id": args.recent_data_table_id or "recent_data",
                "model_metrics_table_id": args.model_metrics_table_id or "model_metrics",
                "model_name": args.model_name,
                "model_type": args.model_type,
                "target_column": args.target_column,
                "drift_threshold": args.drift_threshold,
                "performance_threshold": args.performance_threshold,
                "lookback_days": args.lookback_days,
            }
        )
    
    run_vertex_ai_pipeline(
        project_id=args.project_id,
        region=args.region,
        pipeline_template_path=args.pipeline_template,
        pipeline_root=args.pipeline_root,
        service_account=args.service_account,
        parameters=parameters,
        enable_caching=args.enable_caching,
    )


if __name__ == "__main__":
    main()

