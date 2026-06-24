#
# Copyright (C) 2023, Inria
# GRAPHDECO research group, https://team.inria.fr/graphdeco
# All rights reserved.
#
# This software is free for non-commercial, research and evaluation use 
# under the terms of the LICENSE.md file.
#
# For inquiries contact  george.drettakis@inria.fr
#

"""
===================================================================================
EXPORT NUMPY QUEUE SCRIPT - 4D Gaussians
===================================================================================

This script allows you to queue multiple numpy export jobs to run sequentially.
Configure your export jobs in the EXPORT_QUEUE list below, then run:

    python export_numpy_queue.py

Each job will complete before the next one starts, with progress tracking and
comprehensive error handling.

All jobs automatically use:
- iteration: -1 (latest iteration)
- source_path: Auto-inferred from model_path if not provided (e.g., "output/exp" → "content/exp")
- Quiet mode can be enabled per job

Config Handling:
- If a config is specified in the job, it will be tried first
- If no config is specified or the specified config fails, the script will automatically
  try default configs from DEFAULT_CONFIGS_TO_TRY list
- This allows the script to automatically find the correct config for each model

Auto-Continue:
- Set AUTO_CONTINUE_ON_ERROR = True to automatically continue to next job on error
- Set AUTO_CONTINUE_ON_ERROR = False to prompt for user input on each error

===================================================================================
"""

import subprocess
import sys
import os
import itertools
from datetime import datetime

# ===================================================================================
# GLOBAL SETTINGS
# ===================================================================================

# If True, automatically continue to next job on error without user input
AUTO_CONTINUE_ON_ERROR = True

# Global defaults (applied to all jobs unless overridden)
GLOBAL_DEFAULTS = {
    "lambda_rigid": 1,
}

# Default configs to try if job doesn't specify one or if specified config fails
# These will be tried in order until one succeeds
DEFAULT_CONFIGS_TO_TRY = [
    "arguments/dnerf/rtx3070ti_full_memory_queued_version.py",
    "arguments/dnerf/rtx3070ti_full_memory.py",
    # Add more default configs here if needed
]

# ===================================================================================
# CONFIGURATION: Define your export jobs here
# ===================================================================================

# Optional: direct list of jobs
EXPORT_QUEUE = [
    {
        "model_path": "output/a1_downsampled_3x",
    },
    # {
    #     "model_path": "output/lattice_strength_0_50",
    # },
    # {
    #     "model_path": "output/lattice_strength_0_75",
    # },
    # {
    #     "model_path": "output/lattice_strength_1_00",
    # },
    # {
    #     "model_path": "output/lattice_strength_1_25",
    # },
    # {
    #     "model_path": "output/e4-ds-2",
    # },
    # {
    #     "model_path": "output/e5-ds-2",
    # },
]

# ===================================================================================
# Hyperparameter search: expand to multiple jobs for export
# ===================================================================================
# Set ENABLE_HYPERPARAMETER_SEARCH = True and configure BASE_JOB and PARAM_GRID below.
# Each combination generates a model_path with the abbreviated naming convention.

ENABLE_HYPERPARAMETER_SEARCH = False

# Skip the explicit EXPORT_QUEUE below (e.g. if you only want to run the hyperparameter search)
SKIP_EXPLICIT_QUEUE = False

# Base job template for hyperparameter exports
# model_path_base is the folder name without the hyperparameter suffix (e.g. "output/synthetic_translate")
BASE_JOB = {
    "model_path_base": "output/2_24_training_sample",
    # "configs": "arguments/dnerf/rtx3070ti_full_memory.py", # Optional override
}

# Param grid: must match the grid used in train_queue_new_loss.py
PARAM_GRID = {
    "lambda_rigid": [1],
}

# Regularization hyperparameter names (ModelHiddenParams) passed to export_numpy.py
REGULARIZATION_PARAMS = [
    "lambda_rigid",
    "k_rigid", "rigid_subset_size",
]

# Mapping for shorter experiment names (must match train_queue_new_loss.py)
PARAM_ABBREVIATIONS = {
    "lambda_rigid": "rgd",
    "k_rigid": "k",
    "rigid_subset_size": "rss",
}

# ===================================================================================
# Script Logic - No need to modify below this line
# ===================================================================================

def expand_hyperparameter_queue():
    """Build a list of jobs from BASE_JOB × PARAM_GRID (Cartesian product)."""
    if not ENABLE_HYPERPARAMETER_SEARCH or not PARAM_GRID:
        return []
    keys = list(PARAM_GRID.keys())
    values = [PARAM_GRID[k] for k in keys]
    jobs = []
    for combo in itertools.product(*values):
        job = dict(BASE_JOB)
        param_part = []
        for k, v in zip(keys, combo):
            # Use abbreviation if available, else use original key name
            abbr = PARAM_ABBREVIATIONS.get(k, k)
            # Shorten float values if they are actually integers (e.g. 0.0 -> 0)
            disp_v = int(v) if isinstance(v, float) and v.is_integer() else v
            param_part.append(f"{abbr}{disp_v}")
        
        suffix = "_".join(param_part)
        base = job["model_path_base"]
        job["model_path"] = f"{base}_{suffix}" if suffix else base
        jobs.append(job)
    return jobs

def infer_source_path(model_path):
    """
    Try to infer source_path from model_path.
    - If model_path is "output/experiment_name", try "content/experiment_name".
    - If that does not exist, try stripping hyperparameter suffixes.
    """
    if not model_path:
        return None

    # Normalize: "output/exp" or "./output/exp"
    model_path = model_path.replace("./", "").replace("\\", "/")

    if not model_path.startswith("output/"):
        return None

    experiment_name = model_path.replace("output/", "", 1)

    # 1) Try content/<full_experiment_name>
    candidate = f"content/{experiment_name}"
    if os.path.exists(candidate):
        return candidate

    # 2) For hyperparameter-style names, try stripping suffixes
    # Old format: _lambda_...
    if "_lambda_" in experiment_name:
        base_name = experiment_name.split("_lambda_")[0]
        if base_name:
            candidate = f"content/{base_name}"
            if os.path.exists(candidate):
                return candidate
                
    # New abbreviated format: search for first occurrence of any abbreviated param
    # First, try to see if there's an underscore followed by an abbreviation
    for abbr in PARAM_ABBREVIATIONS.values():
        search_str = f"_{abbr}"
        if search_str in experiment_name:
            base_name = experiment_name.split(search_str)[0]
            if base_name:
                candidate = f"content/{base_name}"
                if os.path.exists(candidate):
                    return candidate

    return None

def build_export_command(job_config, config_to_use=None):
    """Build the command line arguments for export_numpy.py based on job configuration."""
    cmd = [sys.executable, "export_numpy.py"]
    
    # Required arguments
    cmd.extend(["--model_path", job_config["model_path"]])
    
    # Get source_path - use provided or try to infer from model_path
    source_path = job_config.get("source_path")
    if not source_path:
        source_path = infer_source_path(job_config["model_path"])
        if not source_path:
            raise ValueError(f"source_path not provided and could not be inferred from model_path: {job_config['model_path']}")
    
    cmd.extend(["--source_path", source_path])
    
    # Always use iteration -1 (latest) unless explicitly overridden
    iteration = job_config.get("iteration", -1)
    cmd.extend(["--iteration", str(iteration)])
    
    # Optional configs - use provided config or the one passed in
    config = config_to_use if config_to_use else job_config.get("configs")
    if config:
        cmd.extend(["--configs", config])
    
    # Boolean flags
    if job_config.get("quiet", False):
        cmd.append("--quiet")
    
    # Regularization parameters (ModelHiddenParams in export_numpy.py)
    for param in REGULARIZATION_PARAMS:
        val = job_config.get(param) if param in job_config else GLOBAL_DEFAULTS.get(param)
        if val is not None:
            if isinstance(val, (list, tuple)):
                cmd.extend(["--" + param] + [str(v) for v in val])
            else:
                cmd.extend(["--" + param, str(val)])
    
    return cmd

def run_export_job(job_config, job_idx, total_jobs):
    """Execute a single export job, trying default configs if the specified one fails."""
    # Get source_path for display
    source_path = job_config.get("source_path")
    if not source_path:
        source_path = infer_source_path(job_config["model_path"])
        if source_path:
            source_path_display = f"{source_path} (inferred)"
        else:
            source_path_display = "NOT PROVIDED"
    else:
        source_path_display = source_path
    
    # Determine which configs to try
    configs_to_try = []
    explicit_config = job_config.get("configs")
    
    if explicit_config:
        # If explicit config is provided, try it first
        configs_to_try.append(explicit_config)
        # Then try defaults as fallback
        configs_to_try.extend(DEFAULT_CONFIGS_TO_TRY)
    else:
        # If no explicit config, try defaults first
        configs_to_try.extend(DEFAULT_CONFIGS_TO_TRY)
    
    # Remove duplicates while preserving order
    seen = set()
    unique_configs = []
    for c in configs_to_try:
        if c not in seen:
            seen.add(c)
            unique_configs.append(c)
    configs_to_try = unique_configs
    
    # Try each config until one succeeds
    last_error = None
    for attempt_idx, config_to_try in enumerate(configs_to_try):
        config_display = config_to_try if config_to_try else "None (defaults)"
        is_first_attempt = (attempt_idx == 0)
        is_retry = (attempt_idx > 0)
        
        if is_first_attempt:
            print(f"\n{'='*70}")
            print(f"STARTING EXPORT JOB {job_idx + 1}/{total_jobs}")
            print(f"Model Path: {job_config['model_path']}")
            print(f"Source Path: {source_path_display}")
            print(f"Config: {config_display}")
            print(f"Iteration: {job_config.get('iteration', -1)} (latest)")
            print(f"Quiet: {job_config.get('quiet', False)}")
            print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            print(f"{'='*70}\n")
        elif is_retry:
            print(f"\n[RETRY {attempt_idx}] Trying alternative config: {config_display}\n")
        
        # Build command with this config
        try:
            cmd = build_export_command(job_config, config_to_use=config_to_try)
        except Exception as e:
            print(f"[ERROR] Failed to build command: {e}")
            last_error = e
            continue
        
        print(f"Command: {' '.join(cmd)}\n")
        
        # Execute
        try:
            result = subprocess.run(cmd, check=True, capture_output=False)
            print(f"\n{'='*70}")
            print(f"COMPLETED EXPORT JOB {job_idx + 1}/{total_jobs}: {job_config['model_path']}")
            if is_retry:
                print(f"Successfully used config: {config_display}")
            print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            print(f"{'='*70}\n")
            return True
        except subprocess.CalledProcessError as e:
            last_error = e
            if is_retry:
                print(f"[RETRY {attempt_idx} FAILED] Config {config_display} failed with error code {e.returncode}")
            else:
                print(f"\n{'='*70}")
                print(f"ERROR: Export job {job_idx + 1}/{total_jobs} failed with config: {config_display}")
                print(f"Model Path: {job_config['model_path']}")
                print(f"Error Code: {e.returncode}")
                print(f"Will try alternative configs...")
                print(f"{'='*70}\n")
            # Continue to next config
            continue
        except KeyboardInterrupt:
            print(f"\n{'='*70}")
            print("INTERRUPTED: User cancelled the export queue")
            print(f"{'='*70}\n")
            raise
        except Exception as e:
            last_error = e
            if is_retry:
                print(f"[RETRY {attempt_idx} FAILED] Unexpected error with config {config_display}: {str(e)}")
            else:
                print(f"\n{'='*70}")
                print(f"UNEXPECTED ERROR in export job {job_idx + 1}/{total_jobs}")
                print(f"Model Path: {job_config['model_path']}")
                print(f"Config: {config_display}")
                print(f"Error: {str(e)}")
                print(f"Will try alternative configs...")
                print(f"{'='*70}\n")
            continue
    
    # All configs failed
    print(f"\n{'='*70}")
    print(f"ERROR: Export job {job_idx + 1}/{total_jobs} failed with all configs!")
    print(f"Model Path: {job_config['model_path']}")
    print(f"Tried {len(configs_to_try)} config(s)")
    if last_error:
        if isinstance(last_error, subprocess.CalledProcessError):
            print(f"Last Error Code: {last_error.returncode}")
        else:
            print(f"Last Error: {str(last_error)}")
    print(f"{'='*70}\n")
    return False

def main():
    """Main execution function."""
    # Build full queue
    hyper_jobs = expand_hyperparameter_queue()
    full_queue = hyper_jobs + ([] if SKIP_EXPLICIT_QUEUE else EXPORT_QUEUE)

    if not full_queue:
        print("ERROR: No jobs to run. Please configure EXPORT_QUEUE or ENABLE_HYPERPARAMETER_SEARCH.")
        sys.exit(1)
    
    total_jobs = len(full_queue)
    print(f"\n{'='*70}")
    print(f"EXPORT NUMPY QUEUE INITIALIZED")
    print(f"Total Jobs: {total_jobs}")
    if hyper_jobs:
        print(f"  (Hyperparameter search: {len(hyper_jobs)} jobs)")
    if EXPORT_QUEUE:
        print(f"  (Explicit queue: {len(EXPORT_QUEUE)} jobs)")
    print(f"Auto-Continue on Error: {AUTO_CONTINUE_ON_ERROR}")
    print(f"Default Configs to Try: {len(DEFAULT_CONFIGS_TO_TRY)} config(s)")
    if GLOBAL_DEFAULTS:
        print(f"Global Defaults: {GLOBAL_DEFAULTS}")
    print(f"Start Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*70}\n")
    
    # Track results
    successful_jobs = []
    failed_jobs = []
    
    # Process each job
    for idx, job_config in enumerate(full_queue):
        success = run_export_job(job_config, idx, total_jobs)
        
        if success:
            successful_jobs.append((idx + 1, job_config['model_path']))
        else:
            failed_jobs.append((idx + 1, job_config['model_path']))
            
            # Ask user if they want to continue after failure (unless auto-continue is enabled)
            if idx < total_jobs - 1:  # Not the last job
                if AUTO_CONTINUE_ON_ERROR:
                    print(f"\n[AUTO-CONTINUE] Job {idx + 1} failed. Automatically continuing to next job...\n")
                else:
                    print(f"\nJob {idx + 1} failed. Continue with remaining jobs? [Y/n]: ", end='')
                    try:
                        response = input().strip().lower()
                        if response == 'n' or response == 'no':
                            print("Stopping queue as requested.")
                            break
                    except KeyboardInterrupt:
                        print("\nStopping queue.")
                        break
                    print()  # Empty line for spacing
    
    # Final summary
    print(f"\n{'='*70}")
    print(f"EXPORT QUEUE COMPLETE")
    print(f"End Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*70}")
    print(f"\nSuccessful Jobs: {len(successful_jobs)}/{total_jobs}")
    for job_num, model_path in successful_jobs:
        print(f"  ✓ Job {job_num}: {model_path}")
    
    if failed_jobs:
        print(f"\nFailed Jobs: {len(failed_jobs)}/{total_jobs}")
        for job_num, model_path in failed_jobs:
            print(f"  ✗ Job {job_num}: {model_path}")
    
    print(f"\n{'='*70}\n")
    
    # Exit with appropriate code
    if failed_jobs:
        sys.exit(1)
    else:
        sys.exit(0)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nExport queue interrupted by user.")
        sys.exit(130)
