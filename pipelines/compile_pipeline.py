#!/usr/bin/env python3
"""
Script to compile the Vertex AI pipeline to JSON format.

Usage:
    python compile_pipeline.py
"""

from drift_detection_pipeline import drift_detection_pipeline
from kfp.v2 import compiler

if __name__ == "__main__":
    compiler.Compiler().compile(
        pipeline_func=drift_detection_pipeline,
        package_path="drift_detection_pipeline.json",
    )
    print("Pipeline compiled successfully to drift_detection_pipeline.json")

