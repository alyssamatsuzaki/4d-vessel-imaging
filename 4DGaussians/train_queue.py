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
TRAIN QUEUE SCRIPT - 4D Gaussians
===================================================================================

This script allows you to queue multiple training jobs to run sequentially.
Configure your training jobs in the TRAIN_QUEUE list below, then run:

    python train_queue.py

Each job will complete before the next one starts, with progress tracking and
comprehensive error handling.

Job Configuration Options:
- Use "configs" for config-based training (recommended)
- Use "source_path" for source_path-based training
- "expname" will be auto-generated from config filename or source_path if not provided
- All other training arguments are optional and can be set per job or globally

===================================================================================
"""

import subprocess
import sys
import os
from datetime import datetime

# ===================================================================================
# CONFIGURATION: Define your training jobs here
# ===================================================================================

TRAIN_QUEUE = [
    {
        "source_path": "content/2_24_training_sample",
    },
    # {
    #     "source_path": "content/a1_downsampled_3x",
    # },
    # {
    #     "source_path": "content/a2_downsampled_2x",
    # },
    # {
    #     "source_path": "content/a3_downsampled_2x",
    # },
    # {
    #     "source_path": "content/a4_downsampled_2x",
    # },
    # {
    #     "source_path": "content/a5_downsampled_2x",
    # },
    # {
    #     "source_path": "content/a6_downsampled_3x",
    # },
    # {
    #     "source_path": "content/a7_downsampled_3x",
    # },
    # {
    #     "source_path": "content/a8_downsampled_3x",
    # },
    # {
    #     "source_path": "content/a9_downsampled_3x",
    # },
    # {
    #     "source_path": "content/a10_downsampled_2x",
    # },
    # {
    #     "source_path": "content/a11_downsampled_2x",
    # },
    # {
    #     "source_path": "content/a12_downsampled_3x",
    # },
    # {
    #     "source_path": "content/a13_downsampled_2x",
    # },
    # {
    #     "source_path": "content/a14_downsampled_2x",
    # },
    # {
    #     "source_path": "content/a15_downsampled_2x",
    # },
    # {
    #     "source_path": "content/a16_downsampled_2x",
    # },
    # {
    #     "source_path": "content/a17_downsampled_2x",
    # },
    # {
    #     "source_path": "content/a18_downsampled_2x",
    # },
]

# ===================================================================================
# Global defaults (applied to all jobs unless overridden)
# ===================================================================================

GLOBAL_DEFAULTS = {
    "iterations": 21000,  # Uncomment to set default iterations for all jobs
    "skip_test_iterations": True,  # Uncomment to skip tests by default
    "stop_at_save": True,  # Uncomment to stop at save by default
    "save_iterations": [ 20000],
}

# ===================================================================================
# Script Logic - No need to modify below this line
# ===================================================================================

def infer_expname(job_config):
    """
    Infer experiment name from config filename or source_path if not provided.
    """
    if "expname" in job_config and job_config["expname"]:
        return job_config["expname"]
    
    if "configs" in job_config and job_config["configs"]:
        # Extract name from config file (without extension)
        config_path = job_config["configs"]
        expname = os.path.splitext(os.path.basename(config_path))[0]
        return expname
    
    if "source_path" in job_config and job_config["source_path"]:
        # Extract name from source_path
        source_path = job_config["source_path"].replace("\\", "/")
        if "/" in source_path:
            expname = os.path.basename(source_path)
        else:
            expname = source_path
        return expname
    
    return None

def build_train_command(job_config):
    """Build the command line arguments for train.py based on job configuration."""
    cmd = [sys.executable, "train.py"]
    
    # Config-based training
    if "configs" in job_config and job_config["configs"]:
        cmd.extend(["--configs", job_config["configs"]])
    
    # Source path-based training
    if "source_path" in job_config and job_config.get("source_path"):
        cmd.extend(["--source_path", job_config["source_path"]])
    
    # Experiment name (auto-generated if not provided)
    expname = infer_expname(job_config)
    if expname:
        cmd.extend(["--expname", expname])
    
    # Iterations
    iterations = job_config.get("iterations") or GLOBAL_DEFAULTS.get("iterations")
    if iterations:
        cmd.extend(["--iterations", str(iterations)])
    
    # Test iterations
    if "test_iterations" in job_config:
        test_iters = job_config["test_iterations"]
        if isinstance(test_iters, list):
            cmd.extend(["--test_iterations"] + [str(t) for t in test_iters])
        else:
            cmd.extend(["--test_iterations", str(test_iters)])
    
    # Save iterations
    if "save_iterations" in job_config:
        save_iters = job_config["save_iterations"]
        if isinstance(save_iters, list):
            cmd.extend(["--save_iterations"] + [str(s) for s in save_iters])
        else:
            cmd.extend(["--save_iterations", str(save_iters)])
    
    # Checkpoint iterations
    if "checkpoint_iterations" in job_config:
        chkpt_iters = job_config["checkpoint_iterations"]
        if isinstance(chkpt_iters, list):
            cmd.extend(["--checkpoint_iterations"] + [str(c) for c in chkpt_iters])
        else:
            cmd.extend(["--checkpoint_iterations", str(chkpt_iters)])
    
    # Start checkpoint
    if "start_checkpoint" in job_config and job_config["start_checkpoint"]:
        cmd.extend(["--start_checkpoint", job_config["start_checkpoint"]])
    
    # Boolean flags
    if job_config.get("skip_test_iterations") or GLOBAL_DEFAULTS.get("skip_test_iterations", False):
        cmd.append("--skip_test_iterations")
    
    if job_config.get("stop_at_save") or GLOBAL_DEFAULTS.get("stop_at_save", False):
        cmd.append("--stop_at_save")
    
    if job_config.get("quiet") or GLOBAL_DEFAULTS.get("quiet", False):
        cmd.append("--quiet")
    
    if job_config.get("detect_anomaly", False):
        cmd.append("--detect_anomaly")
    
    # IP and port (for network GUI)
    if "ip" in job_config:
        cmd.extend(["--ip", job_config["ip"]])
    
    if "port" in job_config:
        cmd.extend(["--port", str(job_config["port"])])
    
    return cmd

def run_train_job(job_config, job_idx, total_jobs):
    """Execute a single training job."""
    expname = infer_expname(job_config)
    expname_display = expname if expname else "AUTO-GENERATED"
    
    print(f"\n{'='*70}")
    print(f"STARTING TRAINING JOB {job_idx + 1}/{total_jobs}")
    
    if "configs" in job_config and job_config["configs"]:
        print(f"Config: {job_config['configs']}")
    if "source_path" in job_config and job_config.get("source_path"):
        print(f"Source Path: {job_config['source_path']}")
    
    print(f"Experiment Name: {expname_display}")
    print(f"Iterations: {job_config.get('iterations') or GLOBAL_DEFAULTS.get('iterations', 'config default')}")
    print(f"Skip Test Iterations: {job_config.get('skip_test_iterations') or GLOBAL_DEFAULTS.get('skip_test_iterations', False)}")
    print(f"Stop at Save: {job_config.get('stop_at_save') or GLOBAL_DEFAULTS.get('stop_at_save', False)}")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*70}\n")
    
    # Build command
    cmd = build_train_command(job_config)
    print(f"Command: {' '.join(cmd)}\n")
    
    # Execute
    try:
        result = subprocess.run(cmd, check=True)
        print(f"\n{'='*70}")
        print(f"COMPLETED TRAINING JOB {job_idx + 1}/{total_jobs}: {expname_display}")
        print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"{'='*70}\n")
        return True
    except subprocess.CalledProcessError as e:
        print(f"\n{'='*70}")
        print(f"ERROR: Training job {job_idx + 1}/{total_jobs} failed!")
        print(f"Experiment: {expname_display}")
        print(f"Error Code: {e.returncode}")
        print(f"{'='*70}\n")
        return False
    except KeyboardInterrupt:
        print(f"\n{'='*70}")
        print("INTERRUPTED: User cancelled the training queue")
        print(f"{'='*70}\n")
        raise
    except Exception as e:
        print(f"\n{'='*70}")
        print(f"UNEXPECTED ERROR in training job {job_idx + 1}/{total_jobs}")
        print(f"Experiment: {expname_display}")
        print(f"Error: {str(e)}")
        print(f"{'='*70}\n")
        return False

def main():
    """Main execution function."""
    if not TRAIN_QUEUE:
        print("ERROR: TRAIN_QUEUE is empty. Please configure your training jobs in train_queue.py")
        sys.exit(1)
    
    total_jobs = len(TRAIN_QUEUE)
    print(f"\n{'='*70}")
    print(f"TRAINING QUEUE INITIALIZED")
    print(f"Total Jobs: {total_jobs}")
    print(f"Start Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    if GLOBAL_DEFAULTS:
        print(f"Global Defaults: {GLOBAL_DEFAULTS}")
    print(f"{'='*70}\n")
    
    # Track results
    successful_jobs = []
    failed_jobs = []
    
    # Process each job
    for idx, job_config in enumerate(TRAIN_QUEUE):
        success = run_train_job(job_config, idx, total_jobs)
        
        expname = infer_expname(job_config) or f"Job {idx + 1}"
        
        if success:
            successful_jobs.append((idx + 1, expname))
        else:
            failed_jobs.append((idx + 1, expname))
            
            # Ask user if they want to continue after failure
            if idx < total_jobs - 1:  # Not the last job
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
    print(f"TRAINING QUEUE COMPLETE")
    print(f"End Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*70}")
    print(f"\nSuccessful Jobs: {len(successful_jobs)}/{total_jobs}")
    for job_num, expname in successful_jobs:
        print(f"  ✓ Job {job_num}: {expname}")
    
    if failed_jobs:
        print(f"\nFailed Jobs: {len(failed_jobs)}/{total_jobs}")
        for job_num, expname in failed_jobs:
            print(f"  ✗ Job {job_num}: {expname}")
    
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
        print("\n\nTraining queue interrupted by user.")
        sys.exit(130)
